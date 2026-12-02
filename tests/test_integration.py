from dataclasses import replace
import hashlib
import json
from pathlib import Path
import secrets

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketDenialResponse

from apps.backend.config import ROOT
from apps.backend.db import Database, identifier, now
from apps.backend.import_content import plan, apply_plan, import_home, backup_database
from apps.backend.export_quarto import export, article_source, safe_relative
from apps.backend.integrations import fetch_metrics
from apps.backend.integration_worker import run_once as send_review
from apps.backend.publishing import enqueue, retry
from apps.backend.services import load, Problem
from apps.backend.worker import run_once
from apps.backend.artifacts import latest
from conftest import default_id, draft_data, mutation


def make(client, headers, **changes):
    result=mutation(client,"POST","/api/v1/documents",draft_data(default_id(client),**changes),headers)
    assert result.status_code==201,result.text
    return result.json()["document_id"]


@pytest.mark.parametrize("payload",[{}, {"text":12}, {"text":"bien","other":1}, {"text":None}])
def test_paragraph_rejects_ambiguous_payload(authenticated,payload):
    _,client,headers,_=authenticated
    response=mutation(client,"POST","/api/v1/documents",draft_data(default_id(client),canvas_blocks=[{"block_type":"PARAGRAPH","order_index":1,"content_payload":payload}]),headers)
    assert response.status_code==422


def test_paragraph_roundtrip_and_safe_export(authenticated):
    _,client,headers,_=authenticated
    text='Primero\r\n\r\n<script>alert(1)</script>\n{{< include /secret >}}\n```\n---\ntitle: ataque'
    key=make(client,headers,canvas_blocks=[{"block_type":"PARAGRAPH","order_index":1,"content_payload":{"text":text}}])
    doc=client.get(f"/api/v1/documents/{key}").json()
    assert doc["canvas_blocks"][0]["content_payload"]["text"]==text.replace("\r\n","\n")
    source=article_source(doc,{"author":"Alessandra","date":"2026-10-04","description":"---\nexecute: true","categories":["<script>"],"image":""})
    assert "<script>" not in source and "&lt;script&gt;" in source
    assert "{{< include" not in source and '\\nexecute: true' in source
    for path in ["../secrets.qmd","posts/../../secret/index.qmd","/etc/index.qmd","apps/backend/index.qmd"]:
        with pytest.raises(ValueError):safe_relative(path)


def test_publish_freeze_idempotency_archive_and_separate_states(authenticated):
    app,client,headers,_=authenticated;key=make(client,headers)
    operation=secrets.token_urlsafe(20)
    published=mutation(client,"POST",f"/api/v1/documents/{key}/publish",{},headers,operation)
    assert published.status_code==202,published.text
    assert published.json()["compilation"]=="QUEUED" and published.json()["deployment"]=="NOT_REQUESTED"
    assert mutation(client,"POST",f"/api/v1/documents/{key}/publish",{},headers,operation).json()==published.json()
    doc=client.get(f"/api/v1/documents/{key}").json()
    assert doc["frozen_template"]["allow_published_edit"] is False and doc["published_at"]
    assert len(client.get("/api/v1/builds").json()["items"])==1
    update={k:doc[k] for k in ["title","slug","canvas_blocks","metadata_values"]}
    assert mutation(client,"PUT",f"/api/v1/documents/{key}",update,headers).status_code==409
    assert mutation(client,"POST",f"/api/v1/documents/{key}/archive",{},headers).status_code==200
    assert mutation(client,"POST",f"/api/v1/documents/{key}/publish",{},headers).status_code==409
    assert mutation(client,"DELETE",f"/api/v1/documents/{key}",headers=headers).status_code==409
    with app.state.database.transaction() as db:
        snapshot=json.loads(db.execute("SELECT snapshot FROM builds ORDER BY id DESC LIMIT 1").fetchone()[0])
        assert all(e["document"]["document_id"]!=key for e in snapshot["entries"])


def test_import_all_repeat_preserves_sources_and_dates(tmp_path):
    db=Database(tmp_path/"cms.sqlite3");db.initialize();backup=backup_database(db)
    before={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/"posts").glob("*/index.qmd")}
    report=plan(db);assert not report["conflicts"] and len(report["records"])==8
    apply_plan(db,report)
    assert all(r["action"]=="UNCHANGED" for r in plan(db)["records"])
    apply_plan(db,plan(db))
    with db.transaction() as connection:
        assert connection.execute("SELECT count(*) FROM documents").fetchone()[0]==8
        for row in connection.execute("SELECT source,original,document_id FROM imports"):
            assert row["original"].encode()==(ROOT/row["source"]).read_bytes()
            doc=load(connection,"documents",row["document_id"])
            assert doc["status"]=="PUBLICADO" and doc["latest_review"] is None
            profile=json.loads(connection.execute("SELECT data FROM presentations WHERE document_id=?",(doc["document_id"],)).fetchone()[0])
            assert doc["published_at"].startswith(profile["date"])
            assert profile["author"]=="Alessandra Beltrán"
        snapshot=json.loads(connection.execute("SELECT snapshot FROM builds ORDER BY id DESC LIMIT 1").fetchone()[0])
    destination=tmp_path/"exported";export(snapshot,destination)
    for path,digest in before.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest()==digest
        assert (destination/path.relative_to(ROOT)).read_bytes()==path.read_bytes()
    assert backup.is_file() and not (destination/"backend").exists()
    assert not (destination/"materiales-profesor").exists()


def test_import_conflict_is_not_partially_applied(tmp_path):
    db=Database(tmp_path/"cms.sqlite3");db.initialize()
    report=plan(db);report["conflicts"].append({"source":"x","error":"Conflicto de prueba"})
    with pytest.raises(ValueError):apply_plan(db,report)
    with db.transaction() as connection:assert connection.execute("SELECT count(*) FROM documents").fetchone()[0]==0


def test_home_binding_and_no_project_type_invented(tmp_path):
    db=Database(tmp_path/"cms.sqlite3");db.initialize();import_home(db,True);import_home(db,True)
    with db.transaction() as connection:
        docs=[json.loads(r[0]) for r in connection.execute("SELECT data FROM documents")]
        assert len(docs)==2 and all(d["content_type"]=="LANDING_CV" for d in docs)
        assert all(d["frozen_template"]["allow_published_edit"] for d in docs)


def test_failed_build_retry_and_last_good_artifact(authenticated,tmp_path):
    app,client,headers,_=authenticated;key=make(client,headers)
    first=mutation(client,"POST",f"/api/v1/documents/{key}/publish",{},headers).json()["job_id"]
    def good(source):
        (source/"_site").mkdir();(source/"_site/index.html").write_text("Salida de prueba")
    assert run_once(app.state.database,build_root=tmp_path/"builds",renderer=good)==first
    previous=latest(app.state.database);assert previous.is_dir()
    mutation(client,"POST",f"/api/v1/documents/{key}/archive",{},headers)
    def bad(source):raise RuntimeError("Fallo de compilador de prueba")
    second=run_once(app.state.database,build_root=tmp_path/"builds",renderer=bad)
    assert latest(app.state.database)==previous
    response=mutation(client,"POST",f"/api/v1/builds/{second}/retry",{},headers,"retry-key")
    assert response.status_code==202
    assert mutation(client,"POST",f"/api/v1/builds/{second}/retry",{},headers,"retry-key").json()==response.json()
    run_once(app.state.database,build_root=tmp_path/"builds",renderer=good)
    assert latest(app.state.database)!=previous and previous.is_dir()
    assert run_once(app.state.database,renderer=good) is None
    assert mutation(client,"POST",f"/api/v1/builds/{second}/retry",{},headers).status_code==409


def configured(app):
    settings=replace(app.state.settings,agent_url="http://agent.test/review",agent_token=secrets.token_urlsafe(24),callback_token=secrets.token_urlsafe(24),preview_url="http://preview.test/render",preview_token=secrets.token_urlsafe(24))
    app.state.settings=settings;app.state.cms.settings=settings
    return settings


def test_agent_callback_auth_idempotency_warnings_and_stale_review(authenticated):
    app,client,headers,_=authenticated;settings=configured(app);key=make(client,headers)
    review=mutation(client,"POST",f"/api/v1/documents/{key}/submit-review",{},headers)
    assert review.status_code==202
    task=review.json()["review_request_id"]
    report={"report_id":identifier(),"findings":[{"issue":"Observación de prueba"}],"audited_at":now()}
    url=f"/api/v1/documents/{key}/review-report"
    assert client.post(url,json=report,headers=headers).status_code==401
    technical={"Authorization":"Bearer "+settings.callback_token,"X-Review-Request":task,"Idempotency-Key":"callback-key"}
    assert client.post(url,json=report,headers=technical).status_code==200
    assert client.post(url,json=report,headers=technical).status_code==200
    assert mutation(client,"POST",f"/api/v1/documents/{key}/publish",{},headers).status_code==409
    assert mutation(client,"POST",f"/api/v1/documents/{key}/publish",{"override_review_warnings":True},headers).status_code==202
    other=make(client,headers,slug="otro-articulo")
    task2=mutation(client,"POST",f"/api/v1/documents/{other}/submit-review",{},headers).json()["review_request_id"]
    update={k:v for k,v in draft_data(default_id(client),slug="otro-articulo").items() if k!="content_type"}
    assert mutation(client,"PUT",f"/api/v1/documents/{other}",update,headers).json()["status"]=="BORRADOR"
    assert client.post(f"/api/v1/documents/{other}/review-report",json=report,headers={**technical,"X-Review-Request":task2,"Idempotency-Key":"stale-key"}).status_code==409


def test_agent_failure_and_retry(authenticated):
    app,client,headers,_=authenticated;settings=configured(app);key=make(client,headers)
    mutation(client,"POST",f"/api/v1/documents/{key}/submit-review",{},headers)
    def failing(request):raise httpx.ReadTimeout("prueba")
    assert send_review(app.state.database,settings,httpx.MockTransport(failing))
    assert client.get(f"/api/v1/documents/{key}/review-status").json()["status"]=="FAILED"
    assert mutation(client,"POST",f"/api/v1/documents/{key}/retry-review",{},headers).status_code==202
    assert send_review(app.state.database,settings,httpx.MockTransport(lambda req:httpx.Response(202,json={"test":True})))
    assert client.get(f"/api/v1/documents/{key}/review-status").json()["status"]=="SENT"


def test_metrics_external_validation_filters_and_timeout(authenticated):
    app,client,headers,_=authenticated;key=make(client,headers);mutation(client,"POST",f"/api/v1/documents/{key}/publish",{},headers)
    doc=app.state.cms.document(key);settings=replace(app.state.settings,metrics_url="http://metrics.test",metrics_token=secrets.token_urlsafe(24))
    data={"document_id":key,"metric_reference_id":"fixture-only","views_total":10,"unique_visitors":8,"avg_dwell_time_sec":42,"bounce_rate_bp":100,"conversion_rate_bp":0,"ad_impressions":0,"post_lifecycle_stage":"CRECIMIENTO"}
    def provider(request):
        assert request.headers["authorization"]=="Bearer "+settings.metrics_token
        assert request.url.params["date_from"]=="2026-09-01"
        return httpx.Response(200,json=data)
    assert fetch_metrics(doc,settings,"2026-09-01","2026-10-31",httpx.MockTransport(provider))==data
    with pytest.raises(Problem) as invalid:fetch_metrics(doc,settings,"incorrecta")
    assert invalid.value.status==422
    with pytest.raises(Problem) as invalid:fetch_metrics(doc,settings,transport=httpx.MockTransport(lambda r:httpx.Response(200,json={"views_total":0})))
    assert invalid.value.status==502
    def timeout(request):raise httpx.ReadTimeout("test")
    with pytest.raises(Problem) as failed:fetch_metrics(doc,settings,transport=httpx.MockTransport(timeout))
    assert failed.value.status==504
    assert client.get(f"/api/v1/documents/{key}/metrics").status_code==503


def test_websocket_auth_order_csrf_and_preview(authenticated,monkeypatch):
    app,client,headers,_=authenticated;configured(app);key=make(client,headers)
    url=f"/api/v1/documents/{key}/live-preview"
    with pytest.raises(WebSocketDenialResponse) as rejected:
        with client.websocket_connect(url,headers={"Origin":"http://other.test"}):pass
    assert rejected.value.status_code==403
    monkeypatch.setattr("apps.backend.live_preview.external_json",lambda *a,**k:{"html":"<p>Vista de prueba</p>","protocol_version":2})
    with client.websocket_connect(url,headers={"Origin":"http://testserver"}) as ws:
        session=ws.receive_json()["session_id"]
        event={"session_id":session,"csrf_token":headers["X-CSRF-Token"],"sequence":1,"delta_canvas_blocks":[{"block_type":"PARAGRAPH","order_index":1,"content_payload":{"text":"Prueba\n\nDos párrafos"}}]}
        ws.send_json(event);result=ws.receive_json();assert result["sequence"]==1 and result["scope"]=="BLOCKS_NOT_QUARTO"
        ws.send_json(event);assert ws.receive_json()["code"]=="OUT_OF_ORDER"
        ws.send_json({**event,"sequence":2,"csrf_token":"incorrecto"});assert ws.receive_json()["code"]=="PREVIEW_CSRF"
        ws.send_json({"type":"heartbeat","session_id":session,"csrf_token":headers["X-CSRF-Token"]});assert ws.receive_json()["type"]=="heartbeat"
    mutation(client,"POST",f"/api/v1/documents/{key}/publish",{},headers)
    with pytest.raises(WebSocketDenialResponse) as locked:
        with client.websocket_connect(url,headers={"Origin":"http://testserver"}):pass
    assert locked.value.status_code==409
