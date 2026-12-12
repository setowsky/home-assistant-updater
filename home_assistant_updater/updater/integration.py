"""Opt-in Home Assistant state publishing and Supervisor automation commands."""

import asyncio
import json
import sys

from .ha import APIError
from .policy import Mode, next_window


async def command_loop(engine):
    reader = asyncio.StreamReader(limit=4096)
    try:
        transport, _ = await asyncio.get_running_loop().connect_read_pipe(
            lambda: asyncio.StreamReaderProtocol(reader), sys.stdin.buffer,
        )
    except (OSError, ValueError):
        return
    try:
        while not reader.at_eof():
            try:
                line = await reader.readline()
                value = json.loads(line)
            except (ValueError, UnicodeError):
                continue
            if isinstance(value, dict) and engine.db.settings().automation_commands:
                command = value.get("command")
                if command in ("pause", "resume"):
                    await engine.set_pause(command == "pause")
                elif command in ("scan", "apply", "backup"):
                    engine.request(command)
    finally:
        transport.close()


def state_values(engine):
    settings = engine.db.settings()
    items, health = engine.snapshot()
    session = engine.db.get("session") or {}
    _, errors = engine.db.counts()
    backup = next(iter(engine.db.backups()), {})
    auto = not engine.db.get("paused") and settings.mode in {Mode.AUTOMATIC, Mode.SAFE}
    upcoming = next_window(engine.clock(), engine.zone(health), settings).isoformat() if auto and health.get("timezone") else None
    size = len(session.get("queue", []))
    fraction = round(session.get("position", 0) * 100 / size) if size else 0
    return {
        "status": ("connected" if health.get("healthy") else "unavailable", {}),
        "updates": (sum(item.available for item in items), {}),
        "last_check": (engine.db.get("scan"), {"device_class": "timestamp"}),
        "last_session": (engine.db.get("last_session"), {"device_class": "timestamp"}),
        "next_session": (upcoming, {"device_class": "timestamp"}),
        "session": (session.get("state", "idle"), {}),
        "progress": (fraction, {"unit_of_measurement": "%"}),
        "errors": (errors, {}),
        "backup": (backup.get("status", "unknown"), {}),
        "automatic": ("on" if auto else "off", {}),
    }


async def state_loop(engine):
    while True:
        settings = engine.db.settings()
        if settings.home_assistant_states and settings.mode != Mode.DRY:
            for name, (value, attributes) in state_values(engine).items():
                try:
                    await engine.ha.core(f"states/sensor.home_assistant_updater_{name}", {
                        "state": "unknown" if value is None else str(value),
                        "attributes": {"friendly_name": f"Home Assistant Updater {name.replace('_', ' ')}", **attributes},
                    })
                except APIError as exc:
                    engine.log("warning", exc.code)
                    break
        await asyncio.sleep(60)
