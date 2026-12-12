from contextlib import closing
from datetime import UTC, datetime, timedelta

from test_engine import MockHA, package
from updater.activity import live_activity
from updater.engine import Engine
from updater.ha import APIError
from updater.policy import Category, Mode, Settings
from updater.store import Store


async def test_legacy_request_still_waits_for_its_window_after_upgrade(tmp_path):
    db = Store(tmp_path / "data.sqlite")
    settings = Settings(mode=Mode.MANUAL)
    db.put(settings=settings.model_dump(mode="json"))
    now = datetime(2026, 12, 12, 12, tzinfo=UTC)
    ha = MockHA()
    ha.items = [package("addon")]
    worker = Engine(db, ha, lambda: now)
    db.put(manual_request={"id": "legacy", "selected": None, "requested_at": now.isoformat()})
    await worker.tick()
    worker.phase = None
    status = live_activity(worker, db.get("session"), ha.health, settings, now)
    assert status["stage"] == "window_queued"
    assert status["queued_request"]
    assert status["queue"] == [{"name": "addon", "target": "1.1"}]
    assert status["resume_at"] == "2026-12-13T02:00:00+00:00"
    assert not status["active"] and not status["automatic"]
    assert not ha.installs
    db.close()

    reopened = Store(tmp_path / "data.sqlite")
    later = now + timedelta(hours=14, minutes=1)
    worker = Engine(reopened, ha, lambda: later)
    await worker.tick()
    assert reopened.get("session")["state"] == "starting"
    assert reopened.get("manual_request") is None
    assert not ha.installs
    reopened.close()


async def test_manual_request_starts_now_and_survives_restart(tmp_path):
    path = tmp_path / "data.sqlite"
    db = Store(path)
    db.put(settings=Settings(notifications=[]).model_dump(mode="json"))
    now = datetime(2026, 12, 12, 12, tzinfo=UTC)
    ha = MockHA()
    ha.items = [package("os", Category.OS, restart=True), package("addon")]
    worker = Engine(db, ha, lambda: now)
    db.put(manual_request={"id": "legacy", "selected": None, "requested_at": now.isoformat()})
    assert worker.request("apply", run_now=True)
    assert not worker.request("apply", run_now=True)
    db.close()

    with closing(Store(path)) as reopened:
        worker = Engine(reopened, ha, lambda: now)
        await worker.tick()
        assert ha.validations == 1
        assert reopened.get("manual_request") is None
        assert reopened.get("slot") is None
        assert not ha.installs
    with closing(Store(path)) as reopened:
        worker = Engine(reopened, ha, lambda: now)
        for _ in range(10):
            await worker.tick()
        assert ha.backup_rows and ha.installs == ["addon", "os"] and ha.reboots == 1
        assert reopened.get("session")["state"] == "done"
        assert reopened.get("slot") is None


async def test_automatic_schedule_remains_separate(tmp_path):
    with closing(Store(tmp_path / "data.sqlite")) as db:
        db.put(settings=Settings(notifications=[]).model_dump(mode="json"))
        clock = [datetime(2026, 12, 12, 12, tzinfo=UTC)]
        ha = MockHA()
        ha.items = [package("addon")]
        worker = Engine(db, ha, lambda: clock[0])
        await worker.tick()
        assert db.get("session") is None
        clock[0] += timedelta(hours=14, minutes=1)
        await worker.tick()
        assert db.get("session")["state"] == "starting"
        assert db.get("slot") == "2026-12-13T02:00:00+00:00"


async def test_cancelling_a_pending_request_prevents_installation(tmp_path):
    db = Store(tmp_path / "data.sqlite")
    db.put(settings=Settings(mode=Mode.MANUAL).model_dump(mode="json"))
    now = datetime(2026, 12, 12, 12, tzinfo=UTC)
    ha = MockHA()
    ha.items = [package("addon")]
    worker = Engine(db, ha, lambda: now)
    assert worker.request("apply", run_now=True)
    assert worker.cancel_queued_request()
    assert not worker.cancel_queued_request()
    assert [row["code"] for row in db.logs()] == ["manual_cancelled", "manual_queued"]
    assert db.get("manual_result") == {"code": "manual_cancelled", "date": now.isoformat()}
    now += timedelta(hours=14, minutes=1)
    await worker.tick()
    assert not ha.installs and db.get("session") is None
    db.close()


def test_job_progress_and_restart_delay_are_distinct(tmp_path):
    db = Store(tmp_path / "data.sqlite")
    settings = Settings()
    now = datetime(2026, 12, 12, 2, tzinfo=UTC)
    worker = Engine(db, MockHA(), lambda: now)
    session = {"queue": [{"name": "Example", "target": "1.1"}], "position": 0, "state": "starting",
               "backup_intent": {"since": now.isoformat()}}
    worker.track_job({"progress": 36})
    first = live_activity(worker, session, worker.ha.health, settings, now)
    assert first["stage"] == "creating_backup"
    assert first["progress"] == 36
    assert first["window_end"] == "2026-12-12T04:00:00+00:00"
    worker.track_job({"done": True, "progress": 100})
    assert live_activity(worker, session, worker.ha.health, settings, now)["stage"] == "verifying_backup"
    session.update(backup_intent=None, restart_needed=True, position=1)
    db.put(action_status="outside_window")
    after = now + timedelta(hours=4)
    finish = live_activity(worker, session, worker.ha.health, settings, after)
    assert finish["stage"] == "window_restart"
    assert finish["progress"] is None and finish["position"] == 1
    db.close()


async def test_updater_release_gets_one_notice_and_release_link(tmp_path):
    db = Store(tmp_path / "data.sqlite")
    ha = MockHA()
    ha.items = [
        package("addon", Category.SELF, link="https://example.com/releases/1.1"),
        package("community", Category.COMMUNITY),
    ]
    worker = Engine(db, ha)
    await worker.scan()
    await worker.scan()
    ha.items[0].available = False
    await worker.scan()
    ha.items[0].available = True
    await worker.scan()
    assert len(ha.notifications) == 2
    assert "https://example.com/releases/1.1" in ha.notifications[1]
    assert "1.0 → 1.1" in ha.notifications[1]
    db.close()

async def test_cancel_during_configuration_check_does_not_dispatch(tmp_path):
    db = Store(tmp_path / "data.sqlite")
    db.put(settings=Settings(mode=Mode.MANUAL).model_dump(mode="json"))
    now = datetime(2026, 12, 12, 2, 1, tzinfo=UTC)
    ha = MockHA()
    ha.items = [package("addon")]
    worker = Engine(db, ha, lambda: now)

    async def cancel_during_check():
        status = live_activity(worker, None, ha.health, db.settings(), now)
        assert status["stage"] == "checking_configuration" and status["manual"]
        assert worker.cancel_queued_request()

    ha.validate = cancel_during_check
    assert worker.request("apply", run_now=True)
    await worker.tick()
    assert db.get("session") is None
    assert not ha.installs
    await worker.set_pause(True)
    await worker.set_pause(False)
    assert live_activity(worker, None, ha.health, db.settings(), now)["manual_result"]["code"] == "manual_cancelled"
    db.close()


async def test_pausing_configuration_check_keeps_manual_request(tmp_path):
    db = Store(tmp_path / "data.sqlite")
    db.put(settings=Settings(notifications=[]).model_dump(mode="json"))
    now = datetime(2026, 12, 12, 12, tzinfo=UTC)
    ha = MockHA()
    ha.items = [package("addon")]
    worker = Engine(db, ha, lambda: now)
    validate = ha.validate

    async def pause_during_check():
        await worker.set_pause(True)

    ha.validate = pause_during_check
    assert worker.request("apply", run_now=True)
    await worker.tick()
    assert db.get("manual_request")["run_now"]
    assert db.get("session") is None
    ha.validate = validate
    await worker.set_pause(False)
    await worker.tick()
    assert db.get("session")["state"] == "starting"
    assert not db.get("manual_request") and not ha.installs
    db.close()


async def test_failed_configuration_check_leaves_a_manual_result(tmp_path):
    with closing(Store(tmp_path / "data.sqlite")) as db:
        db.put(settings=Settings(notifications=[]).model_dump(mode="json"))
        now = datetime(2026, 12, 12, 12, tzinfo=UTC)
        ha = MockHA()
        ha.items = [package("addon")]
        worker = Engine(db, ha, lambda: now)

        async def reject_config():
            raise APIError("api_rejected")

        ha.validate = reject_config
        assert worker.request("apply", run_now=True)
        await worker.tick()
        assert db.get("manual_result") == {"code": "config_invalid", "date": now.isoformat()}
        assert not db.get("manual_request") and not ha.backup_rows and not ha.installs
        assert db.logs()[0]["code"] == "config_invalid"
