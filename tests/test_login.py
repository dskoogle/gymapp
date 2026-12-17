import importlib
import os
import tempfile

from fastapi.testclient import TestClient


def test_password_login_flow(monkeypatch):
    monkeypatch.setenv("TRAINING_HUB_PASSWORD", "squat225")
    monkeypatch.setenv("TRAINING_HUB_DATA", tempfile.mkdtemp())
    import app.main as m
    importlib.reload(m)
    with TestClient(m.app) as c:
        assert c.get("/api/areas").status_code == 401
        assert c.get("/", follow_redirects=False).headers["location"] == "/login"
        assert c.get("/login").status_code == 200
        assert c.post("/login", data={"password": "nope"}).status_code == 401
        r = c.post("/login", data={"password": "squat225"}, follow_redirects=False)
        assert r.status_code == 303
        assert c.get("/api/areas").status_code == 200


def test_hosted_without_password_refuses(monkeypatch):
    monkeypatch.delenv("TRAINING_HUB_PASSWORD", raising=False)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "production")
    import app.main as m
    importlib.reload(m)
    with TestClient(m.app) as c:
        assert c.get("/api/areas").status_code == 503
    monkeypatch.delenv("RAILWAY_ENVIRONMENT")
    importlib.reload(m)
