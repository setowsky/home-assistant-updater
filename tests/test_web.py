from httpx import ASGITransport, AsyncClient
from test_engine import MockHA
from updater.engine import Engine
from updater.store import Store
from updater.web import create_app


async def test_ingress_rejects_other_peers_and_forged_forwarded_header():
    app = create_app(engine=object())
    async with AsyncClient(transport=ASGITransport(app=app),base_url="http://test") as client:
        assert (await client.get("/", headers={"X-Forwarded-For":"172.30.32.2"})).status_code == 403


async def test_ingress_endpoints_use_relative_paths_and_guard_writes(tmp_path):
    db = Store(tmp_path/"data.sqlite")
    app = create_app(Engine(db,MockHA()), ingress="172.30.32.2")
    transport = ASGITransport(app=app,client=("172.30.32.2",49888))
    async with app.router.lifespan_context(app), AsyncClient(transport=transport,base_url="http://test") as client:
        assert (await client.get("/")).status_code == 200
        assert 'src="static/panel.js"' in (await client.get("/")).text
        assert (await client.get("/static/panel.js")).status_code == 200
        assert (await client.post("/api/action/pause", json={})).status_code == 403
        assert (await client.post("/api/action/pause", json={}, headers={"X-Updater-Request":"1"})).status_code == 200
        assert (await client.get("/api/status")).json()["paused"] is True
        assert (await client.post("/api/action/apply", json={}, headers={"X-Updater-Request":"1"})).status_code == 409
        assert db.get("manual_request") is None
        assert (await client.get("/api/history.csv")).headers["content-disposition"].endswith('.csv"')
    db.close()
