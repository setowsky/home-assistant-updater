"""Adapters for the Supervisor and Core APIs. Never expose upstream error bodies."""

import asyncio
import re
from datetime import datetime
from urllib.parse import quote, urlsplit

import aiohttp

from .policy import Candidate, Category

INSTALL, SPECIFIC_VERSION = 1, 2
CRITICAL = {Category.CORE, Category.OS, Category.SUPERVISOR, Category.SELF}
UPDATE_JOB = re.compile(r"(update|upgrade|reboot|restart|restore|backup_full|full_backup)", re.I)
VALID_ID = re.compile(r"^[a-zA-Z0-9_.-]+$")
GITHUB_REPO = re.compile(r"^/([\w.-]+/[\w.-]+)(?:/|$)")


class APIError(Exception):
    def __init__(self, code, *, uncertain=False, status=None):
        super().__init__(code)
        self.code = code
        self.uncertain = uncertain
        self.status = status


def safe_link(value):
    if not isinstance(value, str):
        return None
    try:
        parts = urlsplit(value)
        if parts.scheme in {"http", "https"} and parts.hostname and not parts.username:
            return value
    except ValueError:
        pass
    return None


def software_key(platform, entity, link):
    if platform not in {"hacs", "marketplace"} or not link:
        return entity
    url = urlsplit(link)
    repo = GITHUB_REPO.match(url.path) if url.hostname == "github.com" else None
    return f"community:{repo[1].lower()}" if repo else entity


def preferred_entities(items):
    deduplicated = {}
    for item in items:
        previous = deduplicated.get(item.key)
        if previous is None or item.source == "marketplace" and previous.source == "hacs":
            deduplicated[item.key] = item
    return list(deduplicated.values())


def active_jobs(jobs):
    return any(
        job.get("done") is not True
        and (UPDATE_JOB.search(job.get("name", "")) or active_jobs(job.get("child_jobs", [])))
        for job in jobs
    )


class HomeAssistant:
    def __init__(self, token, *, base="http://supervisor"):
        self.token = token
        self.base = base
        self.http = aiohttp.ClientSession(trust_env=False)
        self.release_cache = {}

    async def close(self):
        await self.http.close()

    async def request(self, method, path, body=None, *, timeout=15):
        count = 2 if method == "GET" else 1
        for attempt in range(count):
            try:
                async with self.http.request(
                    method, f"{self.base}{path}", json=body,
                    headers={"Authorization": f"Bearer {self.token}"},
                    timeout=aiohttp.ClientTimeout(total=timeout), allow_redirects=False,
                ) as response:
                    if response.status >= 500 or response.status in {408, 429}:
                        raise APIError("api_unavailable", uncertain=method != "GET", status=response.status)
                    if not 200 <= response.status < 300:
                        raise APIError("api_rejected", status=response.status)
                    result = await response.json(content_type=None)
                    if path.startswith("/core/api/"):
                        return result
                    if result.get("result") != "ok":
                        raise APIError("api_rejected")
                    return result.get("data") or {}
            except (aiohttp.ClientError, TimeoutError, ValueError) as exc:
                error = APIError("api_unavailable", uncertain=method != "GET")
                if attempt + 1 == count:
                    raise error from exc
            except APIError as exc:
                if exc.code != "api_unavailable" or attempt + 1 == count:
                    raise
            await asyncio.sleep(0.5)

    def sup(self, path, body=None, *, method=None, timeout=15):
        return self.request(method or ("GET" if body is None else "POST"), path, body, timeout=timeout)

    def core(self, path, body=None, *, timeout=15):
        return self.request("GET" if body is None else "POST", "/core/api/" + path, body, timeout=timeout)

    async def ws(self, kind, **kwargs):
        try:
            async with asyncio.timeout(18), self.http.ws_connect(
                self.base + "/core/websocket", max_msg_size=16 * 1024 * 1024,
            ) as socket:
                greeting = await socket.receive_json()
                if greeting.get("type") == "auth_required":
                    await socket.send_json({"type": "auth", "access_token": self.token})
                    greeting = await socket.receive_json()
                if greeting.get("type") != "auth_ok":
                    raise APIError("core_ws_auth")
                await socket.send_json({"id": 1, "type": kind, **kwargs})
                result = await socket.receive_json()
                if not result.get("success") or result.get("id") != 1:
                    raise APIError("core_ws_rejected")
                return result["result"]
        except (aiohttp.ClientError, TimeoutError, ValueError) as exc:
            raise APIError("api_unavailable") from exc

    async def catalogs(self):
        # The v1 apps listing contains versions and minimum Core without exposing app options.
        core, operating, supervisor, addons, host, general, config, states, registry, network = await asyncio.gather(
            self.sup("/core/info"), self.sup("/os/info"), self.sup("/supervisor/info"),
            self.sup("/addons"), self.sup("/host/info"), self.sup("/info"),
            self.core("config"), self.ws("get_states"), self.ws("config/entity_registry/list"), self.sup("/network/info"),
        )
        self_addon = await self.sup("/addons/self/info")
        items = []
        entries = {row["entity_id"]: row for row in registry if row["entity_id"].startswith("update.")}
        states_by_id = {row["entity_id"]: row for row in states}
        for key, name, category, info, repository in (
            ("core", "Home Assistant Core", Category.CORE, core, "home-assistant/core"),
            ("os", "Home Assistant OS", Category.OS, operating, "home-assistant/operating-system"),
            ("supervisor", "Home Assistant Supervisor", Category.SUPERVISOR, supervisor, "home-assistant/supervisor"),
        ):
            target = info.get("version_latest")
            items.append(Candidate(
                key=key, name=name, category=category, installed=info.get("version"), target=target,
                available=bool(info.get("update_available")),
                link=f"https://github.com/{repository}/releases/tag/{quote(str(target), safe='')}" if target else None,
                channel=supervisor.get("channel"), native=key == "supervisor" and supervisor.get("auto_update", True),
                source="supervisor", restart=True,
            ))
        for addon in addons["addons"]:
            slug = addon["slug"]
            if not VALID_ID.fullmatch(slug):
                continue
            is_self = slug == self_addon["slug"]
            self_entity = next((
                entity for entity, entry in entries.items() if entry.get("platform") == "hassio"
                and entry.get("unique_id") == f"{slug}_update"
                and states_by_id.get(entity, {}).get("attributes", {}).get("supported_features", 0) & INSTALL
            ), None) if is_self else None
            items.append(Candidate(
                key=f"addon:{slug}", name=addon["name"],
                category=Category.SELF if is_self else Category.ADDONS, entity=self_entity,
                installed=addon.get("version"), target=addon.get("version_latest"),
                available=bool(addon.get("update_available")),
                installable=addon.get("available", True) is not False and not addon.get("detached") and (not is_self or self_entity is not None),
                min_core=addon.get("homeassistant"), channel=addon.get("stage"),
                link=(
                    f"https://github.com/setowsky/home-assistant-updater/releases/tag/v{quote(addon['version_latest'], safe='')}"
                    if is_self and addon.get("version_latest") else safe_link(addon.get("url"))
                ), source="supervisor", health=addon.get("state"),
            ))
        for state in states:
            entity = state["entity_id"]
            if not entity.startswith("update."):
                continue
            platform = entries.get(entity, {}).get("platform", "")
            attr = state.get("attributes", {})
            if platform == "hassio":
                # Supervisor versions from the verified API above. Use entities for progress only.
                continue
            category = Category.UNKNOWN
            if platform in {"hacs", "marketplace"}:
                category = Category.COMMUNITY
            elif attr.get("device_class") == "firmware":
                category = Category.FIRMWARE
            features = attr.get("supported_features", 0)
            progress = attr.get("in_progress")
            link = safe_link(attr.get("release_url"))
            items.append(Candidate(
                key=software_key(platform, entity, link), entity=entity, name=attr.get("friendly_name") or entity,
                category=category, source=platform, installed=attr.get("installed_version"),
                target=attr.get("latest_version"), available=state.get("state") == "on",
                busy=progress is True or (type(progress) is int and progress < 100),
                installable=bool(features & INSTALL) and category != Category.UNKNOWN,
                explicit_version=bool(features & SPECIFIC_VERSION),
                link=link,
                restart=True if category == Category.COMMUNITY else None,
            ))
        jobs = await self.sup("/jobs/info")
        health = {
            "healthy": supervisor.get("healthy") is True and general.get("state") == "running",
            "supported": supervisor.get("supported") is True, "core_state": config.get("state"),
            "internet": network.get("host_internet"), "disk_free": host.get("disk_free"),
            "os_pending": operating.get("version_pending"),
            "timezone": config.get("time_zone") or general.get("timezone"),
            "arch": general.get("arch"), "virtualization": host.get("virtualization"),
            "versions": {key: data.get("version") for key, data in
                         (("core", core), ("os", operating), ("supervisor", supervisor))},
            "native_supervisor": supervisor.get("auto_update", True),
            "busy": active_jobs(jobs.get("jobs", [])) or any(
                item.busy for item in items
            ) or any(
                row.get("attributes", {}).get("in_progress") is True
                or type(row.get("attributes", {}).get("in_progress")) is int
                and row["attributes"]["in_progress"] < 100
                for row in states if row["entity_id"].startswith("update.")
            ),
        }
        if any(item.available and item.installable and item.source == "marketplace" for item in items):
            try:
                info = await self.ws("marketplace/info")
            except APIError:
                pass  # Keep the catalogue usable if the Marketplace status is unavailable.
            else:
                if isinstance(info, dict) and isinstance(info.get("warning_accepted"), bool):
                    accepted = info["warning_accepted"]
                    health["marketplace_warning_accepted"] = accepted
                    for item in items:
                        if item.source == "marketplace":
                            item.marketplace_consent_required = not accepted
        return preferred_entities(items), health

    async def refresh(self):
        # The Supervisor v1 ACL authorizes /refresh_updates for manager apps.
        # Newer API contracts grant /reload_updates and expose a separate store reload.
        try:
            await self.sup("/refresh_updates", {}, timeout=120)
        except APIError as exc:
            if exc.status not in {403, 404, 405}:
                raise
            await self.sup("/reload_updates", {}, timeout=40)
            await self.sup("/store/reload", {}, timeout=90)

    async def validate(self):
        await self.sup("/core/check", {}, timeout=180)

    async def install(self, item):
        if item.entity:
            body = {"entity_id": item.entity}
            if item.explicit_version:
                body["version"] = item.target
            await self.core("services/update/install", body, timeout=300)
            return None
        if item.category in {Category.ADDONS, Category.SELF}:
            slug = item.key.split(":", 1)[1]
            response = await self.sup(
                f"/store/addons/{slug}/update",
                {"background": True, "backup": False}, timeout=30,
            )
            return response.get("job_id")
        await self.sup(f"/{item.key}/update", {"version": item.target}, timeout=420)
        return None

    async def restart(self):
        await self.sup("/core/restart", {}, timeout=180)

    async def reboot_host(self):
        await self.sup("/host/reboot", {}, timeout=30)

    async def restart_status(self):
        # If no uptime entity is configured, a lost restart response stays uncertain.
        states = await self.ws("get_states")
        return next((row.get("state") for row in states if row["entity_id"] == "sensor.uptime"), None)

    async def backup_start(self, name, marker, location):
        # The native configured password stays in memory and travels only to Supervisor.
        config = await self.ws("backup/config/info")
        password = config.get("config", {}).get("create_backup", {}).get("password")
        if not password or not config.get("config", {}).get("create_backup", {}).get("agent_ids"):
            raise APIError("backup_setup")
        response = await self.sup("/backups/new/full", {
            "name": name, "background": True, "location": location or ".local",
            "password": password, "extra": {"home_assistant_updater": marker},
        }, timeout=30)
        return response.get("job_id")

    async def backups(self):
        return (await self.sup("/backups/info")).get("backups", [])

    def backup_info(self, slug):
        return self.sup(f"/backups/{slug}/info")

    def remove_backup(self, slug):
        return self.sup(f"/backups/{slug}", method="DELETE")

    def job(self, job):
        return self.sup(f"/jobs/{job}")

    async def locations(self):
        result = await self.sup("/mounts")
        return [row["name"] for row in result.get("mounts", []) if row.get("usage") == "backup"]

    async def notify_services(self):
        domains, states = await asyncio.gather(self.core("services"), self.ws("get_states"))
        services = ["notify." + name for group in domains if group["domain"] == "notify"
                    for name in group["services"] if name != "send_message"]
        entities = ["entity:" + item["entity_id"] for item in states if item["entity_id"].startswith("notify.")]
        return ["persistent_notification.create", *sorted(services + entities)]

    async def notify(self, target, title, message):
        if re.fullmatch(r"entity:notify\.[a-z0-9_]+", target):
            await self.core("services/notify/send_message", {
                "entity_id": target.removeprefix("entity:"), "message": f"{title}\n{message}",
            })
            return
        if target != "persistent_notification.create" and not re.fullmatch(r"notify\.[a-z0-9_]+", target):
            return
        await self.core("services/" + target.replace(".", "/"), {"title": title, "message": message})

    async def enrich(self, items, now):
        gate = asyncio.Semaphore(3)
        async with asyncio.TaskGroup() as group:
            for item in items:
                if item.available and item.target and item.link:
                    group.create_task(self._release(item, now, gate))

    async def _release(self, item, now, gate):
        url = urlsplit(item.link)
        repo = GITHUB_REPO.match(url.path) if url.hostname == "github.com" else None
        if not repo:
            return
        key = (repo[1], item.target)
        cached = self.release_cache.get(key)
        if cached and (now - cached[0]).total_seconds() < 3600:
            release = cached[1]
        else:
            api = f"https://api.github.com/repos/{repo[1]}/releases/tags/{quote(item.target, safe='')}"
            async with gate:
                try:
                    async with self.http.get(api, allow_redirects=False, timeout=aiohttp.ClientTimeout(total=6)) as res:
                        release = await res.json() if res.status == 200 else {}
                except (aiohttp.ClientError, TimeoutError, ValueError):
                    release = {}
            self.release_cache[key] = (now, release)
            if len(self.release_cache) > 1024:
                self.release_cache.pop(next(iter(self.release_cache)))
        if not release or release.get("tag_name") != item.target:
            return
        if release.get("draft") or release.get("published_at") is None:
            item.compatibility = "withdrawn"
            return
        item.channel = "beta" if release.get("prerelease") else "verified_stable"
        try:
            item.published = datetime.fromisoformat(release["published_at"])
        except (KeyError, TypeError, ValueError):
            pass
        notes = (release.get("body") or "")[:60000]
        if re.search(r"\b(?:withdrawn|yanked|do not install this release)\b", notes, re.I):
            item.compatibility = "withdrawn"
        elif re.search(r"\b(?:breaking changes?|known issues?|backwards? incompatible)\b", notes, re.I):
            item.compatibility = "breaking"
        elif notes.strip():
            item.compatibility = "notes_reviewed"
        # Community repositories may indicate their integration type in hacs.json without
        # exposing it on the update entity. The adapter treats missing metadata conservatively.
