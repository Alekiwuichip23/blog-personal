import time

import pytest

from apps.backend.config import Settings
from apps.backend.db import identifier
from apps.backend.main import create_app
from fastapi.testclient import TestClient
from conftest import login


@pytest.mark.parametrize("path", ["/admin/", "/admin/documents", "/admin/documents/new", "/admin/templates", "/admin/docs", "/admin/openapi.json", "/admin/assets/admin.js"])
def test_private_pages_redirect_without_session(setup, path):
    _, client, _, _ = setup
    response = client.get(path, follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/admin/login"


@pytest.mark.parametrize("method,path", [("GET", "/api/v1/templates"), ("POST", "/api/v1/templates"), ("GET", "/api/v1/documents"), ("POST", "/api/v1/documents"), ("DELETE", f"/api/v1/documents/{identifier()}")])
def test_api_unauthenticated(setup, method, path):
    _, client, _, _ = setup
    assert client.request(method, path, json={}).status_code == 401


def test_login_invalid_and_valid(setup):
    app, client, _, password = setup
    invalid = login(client, "admin-test", "incorrecta")
    assert invalid.status_code == 401
    assert password not in invalid.text
    assert client.get("/api/v1/templates").status_code == 401
    good = login(client, "admin-test", password)
    assert good.status_code == 303
    cookie = good.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie
    assert client.get("/admin/").status_code == 200
    with app.state.database.transaction() as db:
        stored = db.execute("SELECT password_hash FROM users").fetchone()[0]
        assert stored.startswith("$argon2id$") and password not in stored
        bearer = client.cookies.get("cms_session")
        assert not db.execute("SELECT 1 FROM sessions WHERE token_hash=?", (bearer,)).fetchone()


def test_login_csrf(setup):
    _, client, _, password = setup
    assert client.post("/admin/login", data={"username": "admin-test", "password": password}).status_code == 403


def test_api_csrf_and_origin(authenticated):
    _, client, headers, _ = authenticated
    for bad in [{}, {"X-CSRF-Token": "incorrecto"}, {**headers, "Origin": "https://otro.example"}]:
        assert client.post("/api/v1/templates", json={}, headers=bad).status_code == 403


def test_logout_invalidates_server_session(authenticated):
    _, client, headers, _ = authenticated
    bearer = client.cookies.get("cms_session")
    assert client.post("/admin/logout").status_code == 403
    result = client.post("/admin/logout", headers=headers, follow_redirects=False)
    assert result.status_code == 303
    assert client.get("/api/v1/templates", headers={"Cookie": f"cms_session={bearer}"}).status_code == 401


def test_expiry_and_rotation(authenticated):
    app, client, _, _ = authenticated
    with app.state.database.transaction() as db:
        db.execute("UPDATE sessions SET expires=?", (time.time() - 1,))
    assert client.get("/api/v1/templates").status_code == 401


def test_role_is_enforced(authenticated, monkeypatch):
    app, client, _, _ = authenticated
    monkeypatch.setattr(app.state.auth, "session", lambda _: {"user_id": "test", "role": "visitor", "username": "x", "csrf": "x"})
    assert client.get("/api/v1/templates").status_code == 403


def test_no_registration_and_private_schema(authenticated):
    _, client, _, _ = authenticated
    assert client.post("/admin/register", json={}).status_code == 404
    assert client.get("/docs").status_code == 404
    schema = client.get("/admin/openapi.json").json()
    assert "/api/v1/articulos" not in schema["paths"]
    assert schema["components"]["securitySchemes"]["APIKeyCookie"]["name"] == "cms_session"
    for path, operations in schema["paths"].items():
        if path.startswith("/api/v1/"):
            assert all(op.get("security") for op in operations.values())


def test_production_requires_secure_settings(tmp_path):
    with pytest.raises(ValueError):
        Settings(database=tmp_path / "db.sqlite3", environment="production")
    settings = Settings(database=tmp_path / "db.sqlite3", origin="https://testserver", environment="production", cookie_secure=True)
    with TestClient(create_app(settings), base_url="https://testserver") as client:
        response = client.get("/admin/login")
        assert "Secure" in response.headers["set-cookie"]
        assert response.headers["strict-transport-security"]


def test_body_and_host_limits(authenticated):
    _, client, headers, _ = authenticated
    assert client.post("/api/v1/templates", content="x" * 262145, headers=headers).status_code == 413
    assert client.get("/admin/login", headers={"Host": "other.example"}).status_code == 400
