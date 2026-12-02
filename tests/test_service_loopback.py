"""Integración HTTP/WS real en loopback con el agente explícitamente DE PRUEBA."""
from contextlib import contextmanager
import json
import re
import secrets
import socket
import threading
import time

import httpx
import uvicorn
import websocket

from apps.backend.config import Settings
from apps.backend.main import create_app
from apps.backend.integration_worker import run_once
from apps.backend.preview_service import app as preview_service
from apps.backend.test_agent import app as agent_service


def port():
    with socket.socket() as sock:sock.bind(("127.0.0.1",0));return sock.getsockname()[1]


@contextmanager
def running(app,number):
    server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=number,log_level="error",access_log=False))
    thread=threading.Thread(target=server.run,daemon=True);thread.start()
    try:
        for _ in range(100):
            if server.started:break
            time.sleep(.03)
        assert server.started
        yield
    finally:server.should_exit=True;thread.join(timeout=10)


def test_real_loopback_agent_callback_and_separate_preview(tmp_path,monkeypatch):
    api_port,preview_port,agent_port=port(),port(),port()
    origin=f"http://127.0.0.1:{api_port}"
    token,callback,preview=[secrets.token_urlsafe(24) for _ in range(3)]
    for key,value in {"CMS_ORIGIN":origin,"CMS_AGENT_TOKEN":token,"CMS_AGENT_CALLBACK_TOKEN":callback,"CMS_PREVIEW_TOKEN":preview}.items():monkeypatch.setenv(key,value)
    settings=Settings(database=tmp_path/"cms.sqlite3",origin=origin,agent_url=f"http://127.0.0.1:{agent_port}/review",agent_token=token,callback_token=callback,preview_url=f"http://127.0.0.1:{preview_port}/render",preview_token=preview)
    app=create_app(settings)
    with running(app,api_port),running(preview_service,preview_port),running(agent_service,agent_port),httpx.Client(base_url=origin,trust_env=False) as client:
        password=secrets.token_urlsafe(24);app.state.auth.create_admin("loopback-check",password)
        login=client.get("/admin/login");csrf=re.search(r'name="csrf" value="([^"]+)"',login.text)[1]
        assert client.post("/admin/login",data={"username":"loopback-check","password":password,"csrf":csrf}).status_code==303
        csrf=client.get("/admin/csrf").json()["csrf_token"]
        template=client.get("/api/v1/templates").json()["items"][0]["template_id"]
        headers={"X-CSRF-Token":csrf,"Idempotency-Key":"loopback-create"}
        doc=client.post("/api/v1/documents",headers=headers,json={"title":"Documento de prueba local","slug":"prueba-loopback","content_type":"DEV_BLOG","template_id":template,"metadata_values":{},"canvas_blocks":[{"block_type":"PARAGRAPH","order_index":1,"content_payload":{"text":"Contenido de prueba.\n\n<script>no ejecutar</script>"}}]}).json()
        key=doc["document_id"]
        assert client.post(f"/api/v1/documents/{key}/submit-review",json={},headers={**headers,"Idempotency-Key":"loopback-review"}).status_code==202
        assert run_once(app.state.database,settings)
        for _ in range(100):
            result=client.get(f"/api/v1/documents/{key}").json()
            if result["latest_review"]:break
            time.sleep(.03)
        assert "SERVICIO DE PRUEBA" in result["latest_review"]["findings"][0]["issue"]
        assert result["status"]=="EN_REVISION"
        ws=websocket.create_connection(f"ws://127.0.0.1:{api_port}/api/v1/documents/{key}/live-preview",cookie="cms_session="+client.cookies.get("cms_session"),origin=origin,timeout=10)
        try:
            session=json.loads(ws.recv())["session_id"]
            ws.send(json.dumps({"session_id":session,"csrf_token":csrf,"sequence":1,"delta_canvas_blocks":result["canvas_blocks"]}))
            frame=json.loads(ws.recv());assert frame["scope"]=="BLOCKS_NOT_QUARTO"
            assert "&lt;script&gt;" in frame["rendered_preview_payload"] and "<script>" not in frame["rendered_preview_payload"]
        finally:ws.close()
        assert httpx.post(settings.preview_url,json={"canvas_blocks":[]},trust_env=False).status_code==401
