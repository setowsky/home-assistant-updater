"""Display the actual operation without inventing a percentage."""

from .policy import Mode, next_window, plan, window


def live_activity(engine, session, system, settings, now, items=None):
    message = engine.db.get("action_status")
    current = session and session["state"] not in {"done", "failed"}
    request = engine.db.get("manual_request")
    manual = bool((session if current else request or {}).get("run_now"))
    can_install = not engine.db.get("paused") and settings.mode not in {Mode.NOTIFY, Mode.DRY}
    scheduled = can_install and settings.mode in {Mode.AUTOMATIC, Mode.SAFE}
    service_window = window(now, engine.zone(system), settings) if system.get("timezone") else None
    queue = session["queue"] if current else []
    position = session["position"] if current else 0
    pending = (session.get("pending") or {}) if current else {}
    backup = (session.get("backup_intent") or {}) if current else {}
    restart = (session.get("restart_intent") or {}) if current else {}
    waited_for = None
    stage = "idle"
    at = None
    progress = None

    if engine.phase == "checking_catalog":
        stage = engine.phase
    elif request and not current:
        if not can_install:
            stage = "paused"
        elif not manual and not service_window:
            stage = "window_queued"
        else:
            stage = engine.phase or message or "request_queued"
    elif message == "outside_window" and not backup and not restart and not pending.get("reboot_sent") and (
        not pending or system.get("os_pending")
    ):
        stage = "window_resume" if current else "window_start"
        if current and (session.get("restart_needed") or system.get("os_pending")):
            stage = "window_restart"
    elif engine.phase:
        stage = engine.phase
    elif backup:
        stage = "verifying_backup" if engine.job_done else "creating_backup"
    elif restart or pending.get("reboot_sent"):
        stage = "restarting"
    elif pending:
        stage = "verifying_update" if engine.job_done else "installing"
    elif current:
        stage = message or "preparing_queue"
    elif engine.command:
        stage = "request_queued"
    elif engine.db.get("paused"):
        stage = "paused"
    elif system.get("busy"):
        stage = "external_job"

    if not current and (request or scheduled) and stage != "external_job":
        items = items if items is not None else engine.snapshot()[0]
        selected = request["selected"] if request else None
        planned, _ = plan(items, settings, now, manual=selected is not None, selected=selected)
        queue = [item.model_dump() for item in planned]
    if stage.startswith("window_") and system.get("timezone"):
        waited_for = next_window(now, engine.zone(system), settings).isoformat()

    if pending or backup or restart:
        at = (backup or restart or pending).get("since")
    elif current:
        at = session.get("started")
    if stage in {"creating_backup", "installing"}:
        progress = engine.job_progress

    return {
        "stage": stage,
        "queued_request": request,
        "manual_result": engine.db.get("manual_result"),
        "window_end": service_window[1].isoformat() if current and service_window and not manual else None,
        "queue": [{"name": item["name"], "target": item.get("target")} for item in queue],
        "position": position,
        "progress": progress,
        "started": at,
        "resume_at": waited_for,
        "automatic": scheduled,
        "manual": manual,
        "active": bool(current),
    }
