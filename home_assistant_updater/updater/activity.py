"""Display the actual operation without inventing a percentage."""

from .policy import Mode, next_window, window


def live_activity(engine, session, system, settings, now):
    message = engine.db.get("action_status")
    current = session and session["state"] not in {"done", "failed"}
    queue = session["queue"] if current else []
    position = session["position"] if current else 0
    pending = (session.get("pending") or {}) if current else {}
    backup = (session.get("backup_intent") or {}) if current else {}
    restart = (session.get("restart_intent") or {}) if current else {}
    waited_for = None
    stage = "idle"
    at = None
    progress = None

    if message == "outside_window" and not backup and not restart and not pending.get("reboot_sent") and (
        not pending or system.get("os_pending")
    ):
        stage = "window_resume" if current else "window_start"
        if current and (session.get("restart_needed") or system.get("os_pending")):
            stage = "window_restart"
        if system.get("timezone"):
            waited_for = next_window(now, engine.zone(system), settings).isoformat()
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

    if pending or backup or restart:
        at = (backup or restart or pending).get("since")
    elif current:
        at = session.get("started")
    if stage in {"creating_backup", "installing"}:
        progress = engine.job_progress

    current_window = window(now, engine.zone(system), settings) if current and system.get("timezone") else None
    return {
        "stage": stage,
        "window_end": current_window[1].isoformat() if current_window else None,
        "queue": [{"name": item["name"], "target": item.get("target")} for item in queue],
        "position": position,
        "progress": progress,
        "started": at,
        "resume_at": waited_for,
        "automatic": settings.mode in {Mode.AUTOMATIC, Mode.SAFE} and not engine.db.get("paused"),
        "active": bool(current),
    }
