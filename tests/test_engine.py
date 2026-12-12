from datetime import UTC, datetime, timedelta

import pytest
from updater.engine import Engine
from updater.ha import APIError
from updater.policy import Candidate, Category, Mode, Settings
from updater.store import Store


class MockHA:
    def __init__(self):
        self.items = []
        self.backup_rows = {}
        self.installs = []
        self.notifications = []
        self.fail_backup = False
        self.fail_install = False
        self.unreachable = False
        self.reboots = 0
        self.restarts = 0
        self.validations = 0
        self.refreshes = 0
        self.health = {
            "healthy": True, "supported": True, "core_state": "RUNNING", "disk_free": 22.4,
            "timezone": "Europe/Warsaw", "internet": True, "busy": False,
        }

    async def catalogs(self):
        if self.unreachable:
            raise APIError("api_unavailable")
        return [i.model_copy(deep=True) for i in self.items], self.health.copy()

    async def enrich(self, items, now):
        pass

    async def refresh(self):
        self.refreshes += 1

    async def validate(self):
        self.validations += 1

    async def notify(self, target, title, message):
        self.notifications.append(message)

    async def backup_start(self, name, marker, location):
        if self.fail_backup:
            raise APIError("api_rejected")
        slug = f"test{len(self.backup_rows)}"
        self.backup_rows[slug] = {
            "name": name, "slug": slug, "type": "full", "extra": {"home_assistant_updater": marker},
            "location_attributes": {location or ".local": {"protected": True, "size_bytes": 100}},
        }
        return "backup-job"

    async def backups(self):
        return list(self.backup_rows.values())

    async def backup_info(self, slug):
        return self.backup_rows[slug]

    async def remove_backup(self, slug):
        del self.backup_rows[slug]

    async def job(self, job):
        return {"done": True, "errors": []}

    async def install(self, item):
        self.installs.append(item.key)
        if self.fail_install:
            raise APIError("api_rejected")
        if item.category == Category.OS:
            self.health["os_pending"] = item.target
        else:
            self.complete(item.key)
        return None

    def complete(self, key):
        current = next(i for i in self.items if i.key == key)
        current.installed = current.target
        current.available = False

    async def reboot_host(self):
        self.reboots += 1
        self.complete("os")
        self.health.pop("os_pending")

    async def restart_status(self):
        return f"boot-{self.restarts}"

    async def restart(self):
        self.restarts += 1


@pytest.fixture
def env(tmp_path):
    db = Store(tmp_path / "updater.sqlite")
    ha = MockHA()
    clock = [datetime(2026, 12, 12, 2, 1, tzinfo=UTC)]
    db.put(settings=Settings(notifications=[]).model_dump(mode="json"))
    engine = Engine(db, ha, lambda: clock[0])
    yield db, ha, clock, engine
    db.close()


def package(key, category=Category.ADDONS, **overrides):
    options = dict(installed="1.0", target="1.1", available=True)
    return Candidate(key=key, name=key, category=category, **(options | overrides))


async def steps(engine, count=10):
    for _ in range(count):
        await engine.tick()


async def test_empty(env):
    db, ha, _, engine = env
    await steps(engine)
    assert db.get("action_status") == "nothing_to_update"
    assert not ha.installs and not ha.backup_rows


async def test_marketplace_consent_notice_does_not_block_other_updates(env):
    db, ha, _, engine = env
    db.put(settings=Settings(notifications=["persistent_notification.create"]).model_dump(mode="json"))
    ha.health["marketplace_warning_accepted"] = False
    ha.items = [package("marketplace", Category.COMMUNITY, source="marketplace", marketplace_consent_required=True),
                package("addon"), package("hacs", Category.COMMUNITY, source="hacs")]
    await steps(engine, 14)
    assert ha.installs == ["addon", "hacs"]
    assert db.get("session")["state"] == "done" and not db.get("paused")
    assert sum("Marketplace requires administrator consent" in text for text in ha.notifications) == 1
    assert len([row for row in db.logs() if row["code"] == "marketplace_consent_required"]) == 1
    ha.health["marketplace_warning_accepted"] = True
    ha.items[0].marketplace_consent_required = False
    await engine.scan()
    assert not db.get("marketplace_consent_notified")


async def test_pending_marketplace_item_recovers_from_known_refusal(env):
    db, ha, _, engine = env
    ha.items = [package("marketplace", Category.COMMUNITY, source="marketplace"), package("other", Category.COMMUNITY)]
    await steps(engine, 3)
    session = db.get("session")
    assert session["queue"][0]["key"] == "marketplace"
    session["pending"] = {"since": engine.clock().isoformat(), "job": None, "rejected": False}
    db.put(session=session)
    ha.health["marketplace_warning_accepted"] = False
    ha.items[0].marketplace_consent_required = True
    await steps(engine, 8)
    assert ha.installs == ["other"]
    assert any(row["result"] == "deferred" and row["error"] == "marketplace_consent_required" for row in db.history())
    assert db.get("session")["state"] == "done" and not db.get("paused")


async def test_software_update_matrix(env):
    db, ha, _, engine = env
    ha.items = [
        package("addon", health="started"), package("self", Category.SELF),
        package("plugin", Category.COMMUNITY, restart=True), package("card", Category.COMMUNITY, restart=True),
        package("core", Category.CORE, installed="2026.12.1", target="2026.12.2", restart=True),
        package("os", Category.OS, restart=True), package("supervisor", Category.SUPERVISOR, native=True),
    ]
    await steps(engine, 27)
    assert set(ha.installs) == {"addon", "self", "plugin", "card", "core", "os"}
    assert ha.installs[-1] == "self"
    assert ha.restarts == 0 and ha.reboots == 1
    assert len(db.history()) == 6 and all(row["result"] == "updated" for row in db.history())
    assert ha.backup_rows and db.get("session")["state"] == "done"


async def test_resume_after_restart_without_duplicate(tmp_path, env):
    db, ha, clock, engine = env
    ha.items = [package("addon")]
    await steps(engine, 4)
    assert ha.installs == ["addon"] and db.get("session")["pending"]
    persisted = Store(tmp_path / "updater.sqlite")
    try:
        await steps(Engine(persisted, ha, lambda: clock[0]), 5)
    finally:
        persisted.close()
    assert ha.installs == ["addon"]
    assert db.history()[0]["result"] == "updated"


async def test_change_window_while_operation_running(env):
    db, ha, clock, engine = env
    ha.items = [package("addon-a"), package("addon-b")]
    await steps(engine, 4)
    clock[0] += timedelta(hours=4)
    await steps(engine, 4)
    assert ha.installs == ["addon-a"] and db.history()[0]["result"] == "updated"
    assert db.get("action_status") == "outside_window"
    clock[0] += timedelta(hours=20)
    await steps(engine, 4)
    assert ha.installs == ["addon-a", "addon-b"]


@pytest.mark.parametrize(("flag", "value", "code"), [
    ("disk_free", 0.1, "low_disk"), ("internet", False, "internet_unavailable"),
    ("busy", True, "external_job"), ("healthy", False, "unhealthy"),
])
async def test_preflight_holds(env, flag, value, code):
    db, ha, _, engine = env
    ha.health[flag] = value
    ha.items = [package("addon")]
    await steps(engine, 3)
    assert db.get("action_status") == code
    assert not ha.backup_rows and not ha.installs


async def test_backup_failure_pauses_updates(env):
    db, ha, _, engine = env
    ha.items = [package("addon")]
    ha.fail_backup = True
    await steps(engine, 4)
    assert db.get("paused") is True
    assert db.get("session")["error"] == "backup_failed"
    assert not ha.installs


async def test_failed_install_keeps_backup(env):
    db, ha, clock, engine = env
    ha.items = [package("addon")]
    ha.fail_install = True
    await steps(engine, 4)
    clock[0] += timedelta(seconds=20)
    await steps(engine, 2)
    clock[0] += timedelta(seconds=20)
    await steps(engine, 2)
    assert ha.installs == ["addon","addon"]
    assert db.get("paused") is True
    assert db.get("protected_backups") == ["test0"]
    assert db.history()[0]["error"] == "install_failed"


async def test_lost_api_while_verifying_keeps_intent(env):
    db, ha, _, engine = env
    ha.items = [package("addon")]
    await steps(engine, 4)
    ha.unreachable = True
    with pytest.raises(APIError):
        await engine.tick()
    assert db.get("session")["pending"]
    ha.unreachable = False
    await steps(engine, 4)
    assert ha.installs == ["addon"]
    assert db.history()[0]["result"] == "updated"


async def test_read_only_preview(env):
    db, ha, _, engine = env
    ha.items = [package("addon")]
    decision = await engine.preview()
    assert [row["key"] for row in decision["queue"]] == ["addon"]
    assert not ha.installs and not ha.backup_rows and not ha.validations and not db.get("scan")


async def test_paused_queue_resumes_in_window(env):
    db, ha, _, engine = env
    ha.items = [package("addon")]
    await steps(engine, 3)
    db.put(paused=True)
    await steps(engine, 3)
    assert not ha.installs
    db.put(paused=False)
    await steps(engine, 4)
    assert ha.installs == ["addon"]


@pytest.mark.parametrize("mode", [Mode.DRY, Mode.NOTIFY, Mode.MANUAL])
async def test_nonautomatic_modes(env, mode):
    db, ha, _, engine = env
    db.put(settings=Settings(mode=mode, notifications=[]).model_dump(mode="json"))
    ha.items = [package("addon")]
    await steps(engine, 5)
    assert not ha.installs


async def test_retention_never_deletes_external_backup(env):
    db, ha, clock, engine = env
    db.put(settings=Settings(retention=1, notifications=[]).model_dump(mode="json"))
    ha.backup_rows["outside"] = {"name":"Manually created", "slug":"outside"}
    for _ in range(3):
        assert engine.request("backup")
        await steps(engine, 5)
        clock[0] += timedelta(minutes=5)
    assert "outside" in ha.backup_rows
    assert len([b for b in db.backups() if b["status"] == "verified"]) == 1

async def test_grouped_community_restart(env):
    db, ha, _, engine = env
    ha.items = [package("integration", Category.COMMUNITY, restart=True),
                package("theme", Category.COMMUNITY, restart=True)]
    await steps(engine, 15)
    assert ha.restarts == 1
    assert db.get("session")["state"] == "done"

async def test_dry_mode_reads_without_refreshing_or_notifying(env):
    db, ha, _, engine = env
    db.put(settings=Settings(mode=Mode.DRY).model_dump(mode="json"))
    ha.items = [package("addon")]
    await engine.tick()
    assert db.get("scan")
    assert not ha.refreshes
    assert not ha.notifications
