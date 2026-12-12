from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from updater.policy import Candidate, Category, Settings, plan, window


def item(key, category=Category.ADDONS, **overrides):
    values = {"installed":"1.0", "target":"1.1", "available":True} | overrides
    return Candidate(key=key, name=key, category=category, **values)


def test_dependency_uses_core_requirement():
    now = datetime.now(UTC)
    settings = Settings(core_month_delay=0)
    core = item("core", Category.CORE, installed="2026.11.3", target="2026.12.2")
    addon = item("a-early-sort", min_core="2026.12.0")
    queue, _ = plan([addon, core], settings, now)
    assert [i.key for i in queue] == ["core", "a-early-sort"]
    assert plan([addon], settings, now)[1] == {"a-early-sort":"requires_core"}


def test_skip_exclude_and_firmware_default():
    items = [item("addon"), item("plugin", Category.COMMUNITY), item("device", Category.FIRMWARE)]
    queue, blocked = plan(items, Settings(components={"addon":False}, skipped={"plugin":"1.1"}), datetime.now(UTC))
    assert not queue
    assert blocked == {"addon":"excluded", "plugin":"skipped", "device":"firmware_disabled"}


def test_release_delay_first_seen_fallback_and_prerelease():
    now = datetime.now(UTC)
    core = item("core", Category.CORE, installed="2026.11.2", target="2026.12.0", first_seen=now)
    beta = item("addon", target="2.0rc1")
    assert plan([core, beta], Settings(), now)[1] == {"core":"waiting", "addon":"prerelease"}
    assert plan([core], Settings(), now+timedelta(days=3))[0] == [core]
    core.target = "2026.11.3"
    assert plan([core], Settings(), now)[0] == [core]


def test_warsaw_dst_interval_is_unique_and_has_real_duration():
    location = ZoneInfo("Europe/Warsaw")
    settings = Settings(start="02:30",window_minutes=120)
    spring = datetime(2026,3,29,1,39,tzinfo=UTC)
    autumn_a = datetime(2026,10,25,0,45,tzinfo=UTC)
    autumn_b = datetime(2026,10,25,1,45,tzinfo=UTC)
    assert window(spring,location,settings)[0] == datetime(2026,3,29,1,30,tzinfo=UTC)
    assert window(autumn_a,location,settings) == window(autumn_b,location,settings)
    low, high = window(autumn_b,location,settings)
    assert high-low == timedelta(hours=2)
