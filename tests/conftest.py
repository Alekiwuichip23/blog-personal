from pathlib import Path
import re
import secrets

import pytest
from fastapi.testclient import TestClient

from apps.backend.config import Settings
from apps.backend.main import create_app


def login(client, username, password):
    response = client.get("/admin/login")
    token = re.search(r'name="csrf" value="([^"]+)"', response.text).group(1)
    return client.post("/admin/login", data={"username": username, "password": password, "csrf": token}, follow_redirects=False)


@pytest.fixture
def setup(tmp_path):
    settings = Settings(database=tmp_path / "cms.sqlite3", origin="http://testserver")
    app = create_app(settings)
    password = secrets.token_urlsafe(24)
    with TestClient(app) as client:
        app.state.auth.create_admin("admin-test", password)
        yield app, client, settings, password


@pytest.fixture
def authenticated(setup):
    app, client, settings, password = setup
    assert login(client, "admin-test", password).status_code == 303
    csrf = client.get("/admin/csrf").json()["csrf_token"]
    return app, client, {"X-CSRF-Token": csrf}, settings


def mutation(client, method, path, data=None, headers=None, key=None):
    headers = {**(headers or {}), "Idempotency-Key": key or secrets.token_urlsafe(18)}
    return client.request(method, path, json=data, headers=headers)


def template_data(**changes):
    return {"name": "Plantilla de prueba", "target_type": "DEV_BLOG", "is_default": False,
            "allow_published_edit": False, "metadata_contract": [{"field_key": "reading_time", "expected_type": "INT", "is_required": True}],
            "layout_structure": {"regions": ["main_canvas"]}, **changes}


def draft_data(template, **changes):
    return {"title": "Borrador de prueba", "slug": "borrador-prueba", "content_type": "DEV_BLOG", "template_id": template,
            "metadata_values": {}, "canvas_blocks": [{"block_type": "HEADING", "order_index": 1, "content_payload": {"text": "Contenido de prueba"}}], **changes}


def default_id(client):
    return next(t["template_id"] for t in client.get("/api/v1/templates").json()["items"] if t["is_default"])
