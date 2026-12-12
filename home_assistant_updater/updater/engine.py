"""Single-writer maintenance loop with durable intent before every mutation."""

import asyncio
from datetime import UTC, datetime
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .ha import CRITICAL, VALID_ID, APIError
from .policy import Candidate, Category, Mode, next_window, plan, window


def now_utc():
    return datetime.now(UTC)


def elapsed(start, now):
    return (now - datetime.fromisoformat(start)).total_seconds()


class Engine:
    def __init__(self, store, ha, clock=now_utc):
        self.db = store
        self.ha = ha
        self.clock = clock
        self.wake = asyncio.Event()
        self.command = None
        self.phase = None
        self.job_progress = None
        self.job_done = False

    def log(self, level, code):
        self.db.log(self.clock().isoformat(), level, code)

    def zone(self, info):
        try:
            return ZoneInfo(info.get("timezone") or "UTC")
        except ZoneInfoNotFoundError:
            return ZoneInfo("UTC")

    def snapshot(self):
        return [Candidate.model_validate(i) for i in self.db.get("items", [])], self.db.get("health", {})

    async def scan(self, *, refresh=False, persist=True):
        if refresh and self.db.settings().mode != Mode.DRY:
            try:
                await self.ha.refresh()
            except APIError as exc:
                self.log("warning", exc.code)
        items, health = await self.ha.catalogs()
        now = self.clock()
        prior = {(x.key, x.target): x for x in self.snapshot()[0]}
        for item in items:
            if item.available and item.target:
                stamp = (self.db.seen(item.key, item.target, now.isoformat()) if persist
                         else prior[(item.key, item.target)].first_seen if (item.key, item.target) in prior else now)
                item.first_seen = datetime.fromisoformat(stamp) if isinstance(stamp, str) else stamp
        await self.ha.enrich(items, now)
        if persist:
            self.db.put(items=[x.model_dump(mode="json") for x in items], health=health, scan=now.isoformat(),
                        api_error=None)
            available = [
                x for x in items if x.available and
                ((x.key, x.target) not in prior or not prior[(x.key, x.target)].available)
            ]
            settings = self.db.settings()
            if settings.mode != Mode.DRY and health.get("marketplace_warning_accepted") is not None:
                if health["marketplace_warning_accepted"]:
                    if self.db.get("marketplace_consent_notified"):
                        self.db.put(marketplace_consent_notified=False)
                elif not self.db.get("marketplace_consent_notified"):
                    _, blocked = plan(items, settings, now)
                    affected = [i.name for i in items if blocked.get(i.key) == "marketplace_consent_required"]
                    if affected:
                        self.log("warning", "marketplace_consent_required")
                        await self.notify("marketplace_consent_required", affected)
                        self.db.put(marketplace_consent_notified=True)
            if available and settings.mode != Mode.DRY:
                others = [f"{i.name} · {i.target}" for i in available if i.category != Category.SELF]
                if others:
                    await self.notify("updates_found", others)
                for item in available:
                    if item.category == Category.SELF and item.target != self.db.get("last_updater_notice"):
                        details = [f"{item.installed or '—'} → {item.target}"]
                        if item.link:
                            details.append(item.link)
                        await self.notify("updater_update_found", details)
                        self.db.put(last_updater_notice=item.target)
                problematic = [i.name for i in available if i.compatibility in {"breaking", "withdrawn"}]
                if problematic:
                    await self.notify("compatibility", problematic)
        return items, health

    def preflight(self, health, settings, *, installing=True):
        if not health.get("healthy") or not health.get("supported") or health.get("core_state") != "RUNNING":
            return "unhealthy"
        if health.get("disk_free") is None or health["disk_free"] < settings.minimum_gib:
            return "low_disk"
        if installing and health.get("internet") is not True:
            return "internet_unavailable"
        if health.get("busy") or health.get("os_pending"):
            return "external_job"
        if not health.get("timezone"):
            return "timezone_unavailable"
        return None

    async def preview(self):
        settings = self.db.settings()
        items, health = await self.scan(persist=False)
        now = self.clock()
        queue, blocked = plan(items, settings, now)
        checks = [self.preflight(health, settings)]
        # core/check is deliberately omitted: it starts a Supervisor validation job.
        return {
            "queue": [i.model_dump(mode="json") for i in queue], "blocked": blocked,
            "checks": [value for value in checks if value], "health": health,
            "next": next_window(now, self.zone(health), settings).isoformat(),
        }

    async def set_pause(self, paused):
        self.db.put(paused=paused, action_status=None)
        self.log("info", "paused" if paused else "resumed")
        self.wake.set()
        if paused:
            await self.notify("paused")

    def request(self, operation, selected=None, *, run_now=False):
        if self.command:
            return False
        session = self.db.get("session")
        if operation != "scan" and session and session["state"] not in {"done", "failed"}:
            return False
        if operation == "apply":
            queued = self.db.get("manual_request")
            if queued and (not run_now or queued.get("run_now") or selected is not None):
                return False
            self.db.put(manual_request={
                "id": uuid4().hex, "selected": selected, "requested_at": self.clock().isoformat(), "run_now": run_now,
            }, manual_result=None, action_status=None)
            self.log("info", "manual_queued")
        else:
            self.command = (operation, selected)
        self.wake.set()
        return True

    def cancel_queued_request(self):
        if not self.db.get("manual_request"):
            return False
        self.db.put(**self.finish_manual_request("manual_cancelled"), action_status=None)
        self.log("info", "manual_cancelled")
        self.wake.set()
        return True

    def finish_manual_request(self, code):
        return {"manual_request": None, "manual_result": {"code": code, "date": self.clock().isoformat()}}

    async def run(self):
        while True:
            self.wake.clear()
            try:
                await self.tick()
            except APIError as exc:
                self.log("warning", exc.code)
                self.db.put(api_error=exc.code)
            except Exception:
                # Third-party errors sometimes include headers and payloads.
                self.log("error", "unexpected_error")
                self.db.put(api_error="unexpected_error")
            finally:
                self.phase = None
            try:
                await asyncio.wait_for(self.wake.wait(), timeout=12)
            except TimeoutError:
                pass

    async def tick(self):
        settings = self.db.settings()
        session = self.db.get("session")
        active = session and session["state"] not in {"done", "failed"}
        command, _ = self.command or (None, None)
        self.command = None
        if active:
            if command == "scan":
                self.phase = "checking_catalog"
                await self.scan()
                self.phase = None
            await self.step(session, settings)
            return
        if command == "backup":
            await self.start(settings, backup_only=True)
            return
        last = self.db.get("scan")
        if command == "scan" or not last or elapsed(last, self.clock()) >= settings.check_minutes * 60:
            self.phase = "checking_catalog"
            await self.scan(refresh=True)
            self.phase = None
            self.db.put(api_error=None)
        if self.db.get("paused") or settings.mode in {Mode.NOTIFY, Mode.DRY}:
            return
        _, health = self.snapshot()
        current = window(self.clock(), self.zone(health), settings) if health.get("timezone") else None
        slot = current[0].isoformat() if current else None
        pending = self.db.get("manual_request")
        if pending and (pending.get("run_now") or slot):
            await self.start(settings, requested=pending, slot=slot if pending["selected"] is None else None)
        elif slot and settings.mode in {Mode.AUTOMATIC, Mode.SAFE} and self.db.get("slot") != slot:
            await self.start(settings, slot=slot)

    async def start(self, settings, *, requested=None, backup_only=False, slot=None):
        self.phase = "checking_system"
        self.job_progress = None
        self.job_done = False
        self.db.put(action_status=None, api_error=None)
        items, health = await self.scan()
        selected = requested["selected"] if requested else None
        run_now = bool(requested and requested.get("run_now"))
        clear_request = {"manual_request": None} if requested else {}
        if requested and self.db.get("manual_request") != requested:
            return
        if not backup_only:
            settings = self.db.settings()
            if self.db.get("paused") or settings.mode in {Mode.NOTIFY, Mode.DRY}:
                self.db.put(action_status="paused")
                return
            if not run_now and not window(self.clock(), self.zone(health), settings):
                self.db.put(action_status="outside_window")
                return
        queue, blocked = plan(items, settings, self.clock(), manual=selected is not None, selected=selected)
        if not queue and not backup_only:
            if slot:
                self.db.put(slot=slot)
            code = blocked.get(selected, "nothing_to_update")
            result = self.finish_manual_request(code) if requested else {}
            self.db.put(action_status=code, **result)
            if requested:
                self.log("info", code)
            return
        if issue := self.preflight(health, settings, installing=not backup_only):
            await self.diagnostic(issue)
            return
        if not backup_only:
            self.phase = "checking_configuration"
            try:
                await self.ha.validate()
            except APIError as exc:
                if exc.uncertain:
                    raise
                if requested and self.db.get("manual_request") != requested:
                    return
                result = self.finish_manual_request("config_invalid") if requested else {}
                self.db.put(slot=slot or self.db.get("slot"), **result)
                await self.diagnostic("config_invalid")
                return
            if requested and self.db.get("manual_request") != requested:
                return
            settings = self.db.settings()
            if self.db.get("paused") or settings.mode in {Mode.NOTIFY, Mode.DRY}:
                self.db.put(action_status="paused")
                return
            if not run_now and not window(self.clock(), self.zone(health), settings):
                self.db.put(action_status="outside_window")
                return
        session = {
            "id": uuid4().hex, "state": "starting", "started": self.clock().isoformat(),
            "queue": [i.model_dump(mode="json") for i in queue] if not backup_only else [],
            "position": 0, "backups": [], "pending": None, "backup_only": backup_only,
            "restart_needed": False, "failures": [], "completed": [], "attempts": 0,
            "selected": selected, "restart_intent": None, "run_now": run_now,
        }
        self.db.put(session=session, slot=slot or self.db.get("slot"), action_status=None,
                    last_diagnostic=None, **clear_request)
        if not backup_only:
            self.log("info", "session_started")
            await self.notify("session_started", [f"{i.name} · {i.target}" for i in queue])
            self.wake.set()

    async def diagnostic(self, issue):
        self.db.put(action_status=issue)
        previous = self.db.get("last_diagnostic", {})
        now = self.clock()
        if not previous or previous["code"] != issue or elapsed(previous["date"], now) >= 86400:
            self.db.put(last_diagnostic={"code": issue, "date": now.isoformat()})
            self.log("warning", issue)
            await self.notify(issue)

    async def step(self, session, settings):
        if session["failures"]:
            await self.end(session, "install_failed")
            return
        if session.get("backup_intent"):
            await self.finish_backup(session)
            return
        if session.get("pending"):
            await self.verify(session, settings)
            return
        if session.get("restart_intent"):
            await self.verify_restart(session)
            return
        if session["backup_only"] and session["backups"]:
            await self.end(session)
            return
        if session["position"] >= len(session["queue"]) and session["backups"] and not session["restart_needed"]:
            await self.end(session)
            return
        items, health = await self.scan()
        if issue := self.preflight(health, settings, installing=not session["backup_only"]):
            await self.diagnostic(issue)
            return
        if not self.may_dispatch(session, settings, health):
            return
        if not session["backups"]:
            await self.start_backup(session, settings, "session")
            return
        if session["position"] >= len(session["queue"]):
            await self.restart_core(session)
            return
        queued = Candidate.model_validate(session["queue"][session["position"]])
        if session["restart_needed"] and queued.category not in {Category.COMMUNITY, Category.CORE, Category.OS}:
            await self.restart_core(session)
            return
        current = next((i for i in items if i.key == queued.key), None)
        if current and current.installed == queued.target:
            self.result(session, queued, "already_installed")
            return
        if not current or current.target != queued.target:
            self.result(session, queued, "deferred", "version_changed")
            return
        ready, blocked = plan(items, settings, self.clock(), manual=session["selected"] is not None,
                              selected=queued.key)
        if not ready:
            self.result(session, queued, "deferred", blocked.get(queued.key, "unavailable"))
            return
        if (settings.extra_critical_backups or settings.mode == Mode.SAFE) and queued.category in CRITICAL and queued.key not in session.get("extra", {}):
            await self.start_backup(session, settings, queued.key)
            return
        if session["restart_needed"] and queued.category in {Category.CORE, Category.OS}:
            try:
                await self.ha.validate()
            except APIError as exc:
                if exc.uncertain or exc.code == "api_unavailable":
                    raise
                await self.end(session, "config_invalid")
                return
        if not self.may_dispatch(session, self.db.settings(), health):
            return
        self.log("info", "install_started")
        self.job_progress = None
        self.job_done = False
        session["pending"] = {"since": self.clock().isoformat(), "job": None, "rejected": False}
        session["attempts"] += 1
        self.db.put(session=session)
        try:
            session["pending"]["job"] = await self.ha.install(current)
        except APIError as exc:
            self.log("warning", exc.code)
            session["pending"]["rejected"] = not exc.uncertain
        self.db.put(session=session)

    def may_dispatch(self, session, settings, health):
        if session["backup_only"]:
            return True
        if self.db.get("paused") or settings.mode in {Mode.DRY, Mode.NOTIFY}:
            self.db.put(action_status="paused")
            return False
        if not session.get("run_now") and not window(self.clock(), self.zone(health), settings):
            self.db.put(action_status="outside_window")
            return False
        self.db.put(action_status=None)
        return True

    async def start_backup(self, session, settings, purpose):
        self.job_progress = None
        self.job_done = False
        marker = uuid4().hex
        name = f"Home Assistant Updater {marker}"
        session["backup_intent"] = {
            "marker": marker, "name": name, "purpose": purpose, "job": None,
            "since": self.clock().isoformat(), "location": settings.backup_location or ".local",
        }
        self.db.put(session=session)
        try:
            session["backup_intent"]["job"] = await self.ha.backup_start(name, marker, settings.backup_location)
        except APIError as exc:
            if not exc.uncertain:
                await self.end(session, exc.code if exc.code == "backup_setup" else "backup_failed")
                return
        self.db.put(session=session)

    async def read_job(self, job):
        if not job or not VALID_ID.fullmatch(job):
            return {}
        try:
            return await self.ha.job(job)
        except APIError as exc:
            if exc.status != 404:
                raise
            return {}

    def track_job(self, job):
        self.job_done = job.get("done") is True
        value = job.get("progress")
        self.job_progress = value if type(value) in {int, float} and 0 <= value <= 100 else None

    async def finish_backup(self, session):
        intent = session["backup_intent"]
        job = await self.read_job(intent["job"])
        self.track_job(job)
        if job.get("done") is False:
            return
        self.phase = "verifying_backup"
        if job.get("errors"):
            await self.end(session, "backup_failed")
            return
        backups = await self.ha.backups()
        for row in backups:
            slug = row.get("slug", "")
            if row.get("name") != intent["name"] or not VALID_ID.fullmatch(slug):
                continue
            info = await self.ha.backup_info(slug)
            location = info.get("location_attributes", {}).get(intent["location"], {})
            if (
                info.get("type") == "full" and info.get("extra", {}).get("home_assistant_updater") == intent["marker"]
                and location.get("protected") is True and location.get("size_bytes", 0) > 0
            ):
                self.db.save_backup({
                    "slug": slug, "date": self.clock().isoformat(), "session": session["id"], "name": intent["name"],
                    "type": "full", "size_bytes": location["size_bytes"], "location": intent["location"],
                    "status": "verified", "marker": intent["marker"],
                })
                session["backups"].append(slug)
                if intent["purpose"] != "session":
                    session.setdefault("extra", {})[intent["purpose"]] = slug
                session.pop("backup_intent")
                session["state"] = "installing"
                self.db.put(session=session)
                self.log("info", "backup_verified")
                return
            await self.end(session, "backup_unverified")
            return
        if elapsed(intent["since"], self.clock()) > 3600:
            await self.end(session, "backup_unverified")

    async def verify(self, session, settings):
        pending = session["pending"]
        target = Candidate.model_validate(session["queue"][session["position"]])
        items, health = await self.scan()
        current = next((i for i in items if i.key == target.key), None)
        job = await self.read_job(pending["job"])
        self.track_job(job)
        age = elapsed(pending["since"], self.clock())
        if job.get("done") is False:
            return
        if target.category == Category.OS and health.get("os_pending") == target.target:
            if pending.get("reboot_sent"):
                if age > 3600:
                    await self.fail_item(session, target, "verification_timeout")
                return
            if not settings.restart or not self.may_dispatch(session, settings, health) or health["busy"]:
                return
            pending["reboot_sent"] = True
            self.db.put(session=session)
            try:
                await self.ha.reboot_host()
            except APIError as exc:
                if not exc.uncertain:
                    await self.fail_item(session, target, "restart_failed")
            return
        if health["busy"]:
            return
        self.phase = "verifying_update"
        if current and current.installed == target.target and health.get("core_state") == "RUNNING" and health["healthy"]:
            if target.health == "started" and current.health != "started":
                if age > 600:
                    await self.fail_item(session, target, "app_not_running")
                return
            if target.category == Category.COMMUNITY and target.restart:
                session["restart_needed"] = True
            if target.category in {Category.CORE, Category.OS}:
                session["restart_needed"] = False
            self.result(session, target, "updated")
            return
        if current and current.marketplace_consent_required:
            self.result(session, target, "deferred", "marketplace_consent_required")
            return
        rejected = pending["rejected"] or (job.get("done") and bool(job.get("errors")))
        if rejected and age >= 15:
            if session["attempts"] <= settings.retries:
                session["pending"] = None
                self.db.put(session=session)
                return
            await self.fail_item(session, target, "install_failed")
        elif age > 3600:
            await self.fail_item(session, target, "verification_timeout")

    async def restart_core(self, session):
        self.phase = "checking_restart"
        settings = self.db.settings()
        try:
            await self.ha.validate()
            info = await self.ha.restart_status()
        except APIError as exc:
            if exc.uncertain or exc.code == "api_unavailable":
                raise
            await self.end(session, "config_invalid")
            return
        if not settings.restart or not self.may_dispatch(session, settings, self.snapshot()[1]):
            return
        session["restart_intent"] = {"since": self.clock().isoformat(), "before": info, "confirmed": False}
        self.db.put(session=session)
        try:
            await self.ha.restart()
        except APIError as exc:
            if not exc.uncertain:
                await self.end(session, "restart_failed")
            return
        session["restart_intent"]["confirmed"] = True
        self.db.put(session=session)

    async def verify_restart(self, session):
        intent = session["restart_intent"]
        after = await self.ha.restart_status()
        _, health = await self.scan()
        if health["healthy"] and health.get("core_state") == "RUNNING" and (
            intent["confirmed"] or (after and intent["before"] and after != intent["before"])
        ):
            session["restart_needed"] = False
            session["restart_intent"] = None
            self.db.put(session=session)
            self.log("info", "restart_verified")
        elif elapsed(intent["since"], self.clock()) > 3600:
            await self.end(session, "restart_unverified")

    def result(self, session, item, outcome, error=None):
        pending = session.get("pending")
        now = self.clock()
        row = {
            "date": now.isoformat(), "component": item.name, "key": item.key,
            "installed": item.installed, "target": item.target, "result": outcome, "error": error,
            "seconds": round(elapsed(pending["since"], now)) if pending else 0,
            "backup": session["backups"][-1] if session["backups"] else None,
            "restart": item.restart, "session": session["id"], "attempts": session["attempts"],
        }
        session["position"] += 1
        session["pending"] = None
        session["attempts"] = 0
        self.job_progress = None
        self.job_done = False
        if outcome == "updated":
            session["completed"].append(f"{item.name} · {item.target}")
        elif outcome == "failed":
            session["failures"].append(f"{item.name} · {error}")
        self.db.record(session, item.model_dump(), row)

    async def fail_item(self, session, item, error):
        self.result(session, item, "failed", error)
        await self.end(session, error)

    async def end(self, session, error=None):
        session["state"] = "failed" if error else "done"
        updates = {"session": session, "last_session": self.clock().isoformat(), "action_status": error}
        if error:
            updates["paused"] = True
            session["error"] = error
        self.db.put(**updates)
        self.log("error" if error else "info", error or "session_done")
        if error:
            await self.notify(error, session["completed"] + session["failures"], recovery=True)
        elif not session["backup_only"]:
            await self.notify("session_done", session["completed"])
        try:
            await self.prune()
        except APIError:
            self.log("warning", "retention_unavailable")

    async def prune(self):
        current = self.db.get("session") or {}
        protected = set(current.get("backups", []))
        # Pin backups of failed sessions, including failure before an update had a result.
        protected.update(self.db.get("protected_backups", []))
        if current.get("state") == "failed":
            self.db.put(protected_backups=sorted(protected))
        existing = [i for i in self.db.backups() if i["status"] == "verified"]
        for backup in existing[self.db.settings().retention:]:
            slug = backup["slug"]
            if slug in protected:
                continue
            try:
                info = await self.ha.backup_info(slug)
            except APIError as exc:
                if exc.status != 404:
                    raise
                backup["status"] = "missing"
            else:
                if info.get("extra", {}).get("home_assistant_updater") != backup["marker"]:
                    continue
                await self.ha.remove_backup(slug)
                backup["status"] = "expired"
            self.db.save_backup(backup)

    async def notify(self, code, details=(), *, recovery=False):
        from .messages import message

        settings = self.db.settings()
        title = message(code, settings.language)
        suffix = message("recovery", settings.language) if recovery else ""
        text = "\n".join([title, *details, suffix]).strip()
        for target in settings.notifications:
            try:
                await self.ha.notify(target, "Home Assistant Updater", text)
            except APIError:
                self.log("warning", "notification_failed")
