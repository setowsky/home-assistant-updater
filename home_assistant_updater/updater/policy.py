"""Pure scheduling and eligibility rules."""

import re
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from packaging.version import InvalidVersion, Version
from pydantic import BaseModel, ConfigDict, Field, field_validator


class Category(StrEnum):
    CORE = "core"
    OS = "os"
    SUPERVISOR = "supervisor"
    ADDONS = "addons"
    COMMUNITY = "community"
    FIRMWARE = "firmware"
    SELF = "self"
    UNKNOWN = "unknown"


class Mode(StrEnum):
    AUTOMATIC = "automatic"
    SAFE = "safe"
    NOTIFY = "notify"
    DRY = "dry"
    MANUAL = "manual"


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Mode = Mode.AUTOMATIC
    language: str = Field(default="en", pattern=r"^(en|pl)$")
    theme: str = Field(default="auto", pattern=r"^(auto|light|dark)$")
    start: str = Field(default="03:00", pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    weekdays: set[int] = Field(default_factory=lambda: set(range(7)), min_length=1)
    window_minutes: int = Field(default=120, ge=15, le=720)
    check_minutes: int = Field(default=60, ge=10, le=1440)
    delay_days: int = Field(default=0, ge=0, le=90)
    core_month_delay: int = Field(default=3, ge=0, le=90)
    retries: int = Field(default=1, ge=0, le=5)
    minimum_gib: float = Field(default=5, ge=1, le=10000)
    retention: int = Field(default=5, ge=1, le=100)
    extra_critical_backups: bool = False
    backup_location: str | None = Field(default=None, max_length=80)
    restart: bool = True
    block_breaking: bool = False
    prereleases: bool = False
    home_assistant_states: bool = False
    automation_commands: bool = False
    categories: dict[Category, bool] = Field(default_factory=dict)
    components: dict[str, bool] = Field(default_factory=dict)
    skipped: dict[str, str] = Field(default_factory=dict)
    notifications: list[str] = Field(default_factory=lambda: ["persistent_notification.create"], max_length=20)

    @field_validator("weekdays")
    @classmethod
    def validate_days(cls, value):
        if not value <= set(range(7)):
            raise ValueError("Invalid weekdays")
        return value

    def enabled(self, category, key):
        default = category not in {Category.FIRMWARE, Category.UNKNOWN}
        return self.categories.get(category, default) and self.components.get(key, True)


class Candidate(BaseModel):
    key: str
    name: str
    category: Category
    installed: str | None = None
    target: str | None = None
    available: bool = False
    busy: bool = False
    installable: bool = True
    source: str = ""
    entity: str | None = None
    explicit_version: bool = False
    link: str | None = None
    published: datetime | None = None
    first_seen: datetime | None = None
    min_core: str | None = None
    compatibility: str = "unknown"
    restart: bool | None = None
    channel: str | None = None
    native: bool = False
    health: str | None = None


def version(value):
    try:
        # Home Assistant uses numeric version components with leading zeroes.
        return Version(value or "")
    except InvalidVersion:
        return None


def _local_start(day: date, tz: ZoneInfo, clock: str) -> datetime:
    return datetime.combine(day, time.fromisoformat(clock), tzinfo=tz).astimezone(UTC)


def window(now, tz, settings):
    """Use one UTC interval per local calendar day, including DST folds and gaps."""
    today = now.astimezone(tz).date()
    for day in (today, today - timedelta(days=1)):
        start = _local_start(day, tz, settings.start)
        end = start + timedelta(minutes=settings.window_minutes)
        if day.weekday() in settings.weekdays and start <= now < end:
            return start, end
    return None


def next_window(now, tz, settings):
    today = now.astimezone(tz).date()
    for delta in range(8):
        day = today + timedelta(days=delta)
        start = _local_start(day, tz, settings.start)
        if day.weekday() in settings.weekdays and start > now:
            return start
    raise AssertionError("at least one active weekday required")


def reason(item, settings, now, *, manual=False):
    if not item.installable:
        return "manual_required"
    if item.native:
        return "native_supervisor"
    if item.busy:
        return "external_job"
    if not item.available or not item.target or not item.installed:
        return "unavailable"
    if item.category == Category.FIRMWARE and not settings.categories.get(Category.FIRMWARE):
        return "firmware_disabled"
    if not manual and not settings.enabled(item.category, item.key):
        return "excluded"
    if settings.skipped.get(item.key) == item.target:
        return "skipped"
    if item.compatibility == "withdrawn":
        return "withdrawn"
    if item.restart and not settings.restart:
        return "restart_disabled"
    target, installed = version(item.target), version(item.installed)
    if not settings.prereleases:
        if item.channel in {"beta", "alpha", "dev", "nightly", "edge", "experimental"}:
            return "prerelease"
        if target and (target.is_prerelease or target.is_devrelease):
            return "prerelease"
        if not target:
            if re.search(r"(?:alpha|beta|nightly|development|dev|\brc\d*)", item.target, re.I):
                return "prerelease"
            native_stable_app = item.category in {Category.ADDONS, Category.SELF} and item.channel == "stable"
            if item.channel != "verified_stable" and not native_stable_app:
                return "stability_unknown"
    if target and installed and target <= installed:
        return "unavailable"
    safe = settings.mode == Mode.SAFE
    if item.compatibility == "breaking" and (settings.block_breaking or safe):
        return "breaking"
    if safe and item.compatibility == "unknown":
        return "compatibility_unknown"
    delay = settings.delay_days
    if item.category == Category.CORE and target and installed and target.release[:2] != installed.release[:2]:
        delay = max(delay, settings.core_month_delay)
    if safe:
        delay = max(delay, 7)
    if not manual and delay:
        origin = item.published or item.first_seen
        if origin is None or now < origin + timedelta(days=delay):
            return "waiting"
    return None


def plan(items, settings, now, *, manual=False, selected=None):
    """Build dependencies from the current Core and the metadata on offered packages."""
    by_key = {item.key: item for item in items}
    blocked = {}
    ready = {}
    core = by_key.get("core")
    current_core = version(core.installed) if core else None
    for item in items:
        if not item.available or (selected and selected != item.key):
            continue
        if blocked_by := reason(item, settings, now, manual=manual):
            blocked[item.key] = blocked_by
        else:
            ready[item.key] = item

    dependencies = {key: set() for key in ready}
    for key, item in list(ready.items()):
        minimum = version(item.min_core)
        if not item.min_core or (minimum and current_core and current_core >= minimum):
            continue
        future = version(core.target) if "core" in ready and core else None
        if minimum and future and future >= minimum:
            dependencies[key].add("core")
        else:
            blocked[key] = "requires_core"
            del ready[key]

    # Supervisor and OS may interrupt all other operations. Self-update is always last.
    for key, item in ready.items():
        if item.category == Category.SELF:
            dependencies[key].update(ready.keys() - {key})
        if item.category in {Category.CORE, Category.OS, Category.ADDONS, Category.SELF}:
            if "supervisor" in ready and key != "supervisor":
                dependencies[key].add("supervisor")

    order = []
    while ready:
        choices = [item for key, item in ready.items() if not (dependencies[key] & ready.keys())]
        if not choices:
            blocked.update({key: "dependency_cycle" for key in ready})
            break
        # Prefer changes with no restart. Independent OS updates come after software.
        item = min(choices, key=lambda row: (row.category == Category.OS, row.category == Category.CORE, bool(row.restart), row.key))
        order.append(item)
        del ready[item.key]
    return order, blocked
