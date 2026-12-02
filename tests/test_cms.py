import json
import secrets

import pytest
from fastapi.testclient import TestClient

from apps.backend.db import identifier
from apps.backend.main import create_app
from apps.backend.services import load, save_document
from conftest import default_id, draft_data, login, mutation, template_data


def test_initial_default_and_last_deletion(authenticated):
    _, client, headers, _ = authenticated
    items = client.get("/api/v1/templates").json()["items"]
    assert len(items) == 1 and items[0]["is_default"]
    assert mutation(client, "DELETE", f"/api/v1/templates/{items[0]['template_id']}", headers=headers).status_code == 409


def test_template_create_default_switch_and_update(authenticated):
    _, client, headers, _ = authenticated
    old = default_id(client)
    response = mutation(client, "POST", "/api/v1/templates", template_data(is_default=True), headers)
    assert response.status_code == 201, response.text
    new = response.json()["template_id"]
    items = client.get("/api/v1/templates").json()["items"]
    assert sum(t["is_default"] for t in items) == 1 and default_id(client) == new
    assert next(t for t in items if t["template_id"] == old)["is_default"] is False
    data = template_data()
    for field in ["target_type", "allow_published_edit"]:
        data.pop(field)
    assert mutation(client, "PUT", f"/api/v1/templates/{new}", data, headers).status_code == 422
    data["is_default"] = True
    data["target_type"] = "LANDING_CV"
    assert mutation(client, "PUT", f"/api/v1/templates/{new}", data, headers).status_code == 409
    data.pop("target_type")
    data["name"] = "Plantilla renombrada"
    assert mutation(client, "PUT", f"/api/v1/templates/{new}", data, headers).status_code == 200


def test_create_validation_and_name_conflict(authenticated):
    _, client, headers, _ = authenticated
    assert mutation(client, "POST", "/api/v1/templates", template_data(metadata_contract=[]), headers).status_code == 422
    assert mutation(client, "POST", "/api/v1/templates", template_data(), headers).status_code == 201
    assert mutation(client, "POST", "/api/v1/templates", template_data(), headers).status_code == 409
    repeated = [{"field_key": "a", "expected_type": "INT", "is_required": False}] * 2
    assert mutation(client, "POST", "/api/v1/templates", template_data(metadata_contract=repeated), headers).status_code == 422
    assert client.post("/api/v1/templates", json=template_data(), headers=headers).status_code == 400


def test_idempotency_replay_conflict_and_expiry(authenticated):
    app, client, headers, _ = authenticated
    key = secrets.token_urlsafe(18)
    first = mutation(client, "POST", "/api/v1/templates", template_data(), headers, key)
    again = mutation(client, "POST", "/api/v1/templates", template_data(), headers, key)
    assert first.status_code == again.status_code == 201 and first.json() == again.json()
    assert mutation(client, "POST", "/api/v1/templates", template_data(name="Otro nombre"), headers, key).status_code == 409
    with app.state.database.transaction() as db:
        db.execute("UPDATE idempotency SET expires=0")
    assert mutation(client, "POST", "/api/v1/templates", template_data(name="Otro nombre"), headers, key).status_code == 201


def test_template_delete_no_reassignment_and_default_invariant(authenticated):
    _, client, headers, _ = authenticated
    old = default_id(client)
    new = mutation(client, "POST", "/api/v1/templates", template_data(), headers).json()["template_id"]
    assert mutation(client, "DELETE", f"/api/v1/templates/{old}?fallback_template_id={identifier()}", headers=headers).status_code == 422
    response = mutation(client, "DELETE", f"/api/v1/templates/{old}", headers=headers)
    assert response.status_code == 200 and response.json()["reassigned_drafts_count"] == 0
    assert default_id(client) == new


def test_ambiguous_reassignment_does_not_modify_documents(authenticated):
    _, client, headers, _ = authenticated
    old = default_id(client)
    created = mutation(client, "POST", "/api/v1/documents", draft_data(old), headers).json()
    mutation(client, "POST", "/api/v1/templates", template_data(), headers)
    before = client.get(f"/api/v1/documents/{created['document_id']}").json()
    response = mutation(client, "DELETE", f"/api/v1/templates/{old}", headers=headers)
    assert response.status_code == 409 and response.json()["detail"]["code"] == "REASSIGNMENT_PENDING"
    assert client.get(f"/api/v1/documents/{created['document_id']}").json() == before
    assert default_id(client) == old


def test_draft_edit_and_metadata_validation_moment(authenticated):
    _, client, headers, _ = authenticated
    template = mutation(client, "POST", "/api/v1/templates", template_data(), headers).json()["template_id"]
    result = mutation(client, "POST", "/api/v1/documents", draft_data(template), headers)
    assert result.status_code == 201 and result.json()["status"] == "BORRADOR"
    key = result.json()["document_id"]
    item = client.get(f"/api/v1/documents/{key}").json()
    assert item["canvas_blocks"][0]["block_id"][14] == "7"
    assert mutation(client, "POST", f"/api/v1/documents/{key}/publish", {}, headers).status_code == 422
    update = {field: item[field] for field in ["title", "slug", "template_id", "metadata_values", "canvas_blocks"]}
    update["title"] = "Título corregido"
    update["metadata_values"] = {"reading_time": 6}
    assert mutation(client, "PUT", f"/api/v1/documents/{key}", update, headers).status_code == 200
    saved = client.get(f"/api/v1/documents/{key}").json()
    assert saved["title"] == update["title"] and saved["canvas_blocks"][0]["block_id"] == item["canvas_blocks"][0]["block_id"]
    assert client.post(f"/api/v1/documents/{key}/publish", json={}, headers=headers).status_code == 400
    assert client.get(f"/api/v1/documents/{key}").json()["status"] == "BORRADOR"
    update["metadata_values"] = {"reading_time": True}
    assert mutation(client, "PUT", f"/api/v1/documents/{key}", update, headers).status_code == 200
    assert mutation(client, "POST", f"/api/v1/documents/{key}/publish", {}, headers).status_code == 422


@pytest.mark.parametrize("changes", [{"canvas_blocks": []}, {"status": "PUBLICADO"}, {"title": "abc"}, {"slug": "Ruta Incorrecta"}, {"template_id": identifier()}, {"content_type": "LANDING_CV"}, {"canvas_blocks": [{"block_type": "CODE", "order_index": 3, "content_payload": {}}]}, {"canvas_blocks": [{"block_id": identifier(), "block_type": "CODE", "order_index": 1, "content_payload": {}}]}])
def test_draft_invalid_inputs(authenticated, changes):
    _, client, headers, _ = authenticated
    assert mutation(client, "POST", "/api/v1/documents", draft_data(default_id(client), **changes), headers).status_code == 422


def test_unique_slug_and_readonly_fields(authenticated):
    _, client, headers, _ = authenticated
    data = draft_data(default_id(client))
    first = mutation(client, "POST", "/api/v1/documents", data, headers)
    assert first.status_code == 201
    assert mutation(client, "POST", "/api/v1/documents", data, headers).status_code == 409
    key = first.json()["document_id"]
    assert mutation(client, "PUT", f"/api/v1/documents/{key}", {"title": "Título correcto", "slug": "prueba", "canvas_blocks": data["canvas_blocks"], "status": "PUBLICADO"}, headers).status_code == 422


@pytest.mark.parametrize("status,editable,expected", [("ARCHIVADO", False, 409), ("PUBLICADO", False, 409), ("PUBLICADO", True, 409), ("EN_REVISION", False, 200)])
def test_edit_state_restrictions(authenticated, status, editable, expected):
    app, client, headers, _ = authenticated
    data = draft_data(default_id(client))
    key = mutation(client, "POST", "/api/v1/documents", data, headers).json()["document_id"]
    with app.state.database.transaction() as db:
        item = load(db, "documents", key)
        item.update(status=status, frozen_template={"allow_published_edit": editable,"metadata_contract":[],"layout_structure":{}})
        save_document(db, item)
    update = {k: v for k, v in data.items() if k != "content_type"}
    response = mutation(client, "PUT", f"/api/v1/documents/{key}", update, headers)
    assert response.status_code == expected,response.text
    if status=="EN_REVISION":assert response.json()["status"] == "BORRADOR"
    else:assert client.get(f"/api/v1/documents/{key}").json()["status"] == status


def test_delete_and_archive_guards(authenticated):
    app, client, headers, _ = authenticated
    data = draft_data(default_id(client))
    key = mutation(client, "POST", "/api/v1/documents", data, headers).json()["document_id"]
    assert mutation(client, "POST", f"/api/v1/documents/{key}/archive", {}, headers).status_code == 409
    with app.state.database.transaction() as db:
        item = load(db, "documents", key);item["status"] = "PUBLICADO";save_document(db,item)
    assert mutation(client, "DELETE", f"/api/v1/documents/{key}", headers=headers).status_code == 409
    assert mutation(client, "POST", f"/api/v1/documents/{key}/archive", {}, headers).json()["status"] == "ARCHIVADO"
    assert mutation(client, "DELETE", f"/api/v1/documents/{key}", headers=headers).status_code == 409
    other = mutation(client, "POST", "/api/v1/documents", draft_data(default_id(client), slug="otro-borrador"), headers).json()["document_id"]
    assert mutation(client, "DELETE", f"/api/v1/documents/{other}", headers=headers).status_code == 204
    assert client.get(f"/api/v1/documents/{other}").status_code == 404


def test_pending_integrations_never_fabricate_results(authenticated):
    _, client, headers, _ = authenticated
    data = draft_data(default_id(client))
    key = mutation(client, "POST", "/api/v1/documents", data, headers).json()["document_id"]
    assert mutation(client, "POST", f"/api/v1/documents/{key}/submit-review", {}, headers).status_code == 503
    assert client.get(f"/api/v1/documents/{key}/metrics").status_code == 409
    assert mutation(client, "POST", f"/api/v1/documents/{key}/review-report", {}, headers).status_code == 401
    assert client.get(f"/api/v1/documents/{key}/live-preview").status_code == 404
    assert client.get(f"/api/v1/documents/{key}").json()["status"] == "BORRADOR"


def test_pagination_and_persistence_after_restart(authenticated):
    app, client, headers, settings = authenticated
    key = mutation(client, "POST", "/api/v1/documents", draft_data(default_id(client)), headers).json()["document_id"]
    mutation(client, "POST", "/api/v1/templates", template_data(), headers)
    page = client.get("/api/v1/templates?limit=1").json()
    assert len(page["items"]) == 1 and page["next_cursor"]
    second = client.get("/api/v1/templates", params={"limit": 1, "cursor": page["next_cursor"]}).json()
    assert second["items"][0]["template_id"] != page["items"][0]["template_id"]
    assert client.get("/api/v1/templates?cursor=invalid").status_code == 422
    bearer = client.cookies.get("cms_session")
    with TestClient(create_app(settings)) as restarted:
        restarted.cookies.set("cms_session", bearer)
        assert restarted.get(f"/api/v1/documents/{key}").status_code == 200
        assert len(restarted.get("/api/v1/templates").json()["items"]) == 2


def test_block_ids_cannot_be_injected(authenticated):
    _, client, headers, _ = authenticated
    data = draft_data(default_id(client))
    key = mutation(client, "POST", "/api/v1/documents", data, headers).json()["document_id"]
    update = {k: v for k, v in data.items() if k != "content_type"}
    update["canvas_blocks"][0]["block_id"] = identifier()
    assert mutation(client, "PUT", f"/api/v1/documents/{key}", update, headers).status_code == 422
