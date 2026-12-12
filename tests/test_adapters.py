from updater.ha import APIError, HomeAssistant, active_jobs, preferred_entities, software_key
from updater.policy import Candidate, Category


def test_catalog_migration_preserves_repository_key_and_prefers_marketplace():
    hacs = software_key("hacs","update.hacs_example","https://github.com/Test/Example/releases/1.1")
    marketplace = software_key(
        "marketplace","update.marketplace_example","https://github.com/test/example/releases/tag/1.1")
    assert hacs == marketplace == "community:test/example"
    old = Candidate(key=hacs,name="Example",category=Category.COMMUNITY,source="hacs")
    new = Candidate(key=marketplace,name="Example",category=Category.COMMUNITY,source="marketplace")
    assert preferred_entities([old,new]) == preferred_entities([new,old]) == [new]


def test_tracks_supervisor_and_nested_external_jobs():
    assert active_jobs([{"name":"unrelated", "done":False, "child_jobs":[
        {"name":"supervisor_update","done":False}
    ]}])
    assert not active_jobs([{"name":"addon_manager_update","done":True}])

async def test_refresh_uses_manager_acl_for_supervisor_v1():
    api = HomeAssistant("fixture-only")
    calls = []

    async def sup(path, _body, **_kwargs):
        calls.append(path)

    api.sup = sup
    try:
        await api.refresh()
        assert calls == ["/refresh_updates"]
    finally:
        await api.close()


async def test_refresh_falls_back_to_new_supervisor_routes():
    api = HomeAssistant("fixture-only")
    calls = []

    async def sup(path, _body, **_kwargs):
        calls.append(path)
        if path == "/refresh_updates":
            raise APIError("api_rejected", status=404)

    api.sup = sup
    try:
        await api.refresh()
        assert calls == ["/refresh_updates", "/reload_updates", "/store/reload"]
    finally:
        await api.close()
