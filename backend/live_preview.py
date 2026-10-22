import asyncio
import json
import secrets

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pydantic import ValidationError, UUID7
from starlette.concurrency import run_in_threadpool

from .db import identifier, now
from .schemas import BlockEdit
from .services import Problem
from .integrations import external_json

router=APIRouter()


@router.websocket("/api/v1/documents/{document_id}/live-preview")
async def preview(ws:WebSocket,document_id:UUID7):
    auth=ws.app.state.auth;settings=ws.app.state.settings
    session=await run_in_threadpool(auth.session,ws.cookies.get("cms_session"))
    status=401
    if session and session.get("user_id") and session.get("role")=="admin":
        status=403 if ws.headers.get("origin")!=settings.origin else 0
    if status:
        await ws.send_denial_response(JSONResponse({"detail":"Acceso de previsualización no autorizado"},status_code=status));return
    def permitted():
        doc=ws.app.state.cms.document(str(document_id))
        if doc["status"]=="ARCHIVADO" or (doc["status"]=="PUBLICADO" and not (doc.get("frozen_template") or {}).get("allow_published_edit")):
            raise Problem(409,"PREVIEW_LOCKED","El documento no permite previsualización editable.")
    try:await run_in_threadpool(permitted)
    except Problem as error:
        await ws.send_denial_response(JSONResponse({"detail":error.message},status_code=error.status));return
    await ws.accept();session_id=identifier();last_sequence=0
    await ws.send_json({"type":"ready","session_id":session_id,"scope":"Vista de bloques; no es Quarto"})
    try:
        while True:
            try:text=await asyncio.wait_for(ws.receive_text(),timeout=30)
            except asyncio.TimeoutError:
                await ws.send_json({"type":"heartbeat","session_id":session_id});continue
            current=await run_in_threadpool(auth.session,ws.cookies.get("cms_session"))
            if not current or not current.get("user_id") or current.get("role")!="admin":await ws.close(1008);return
            try:
                await run_in_threadpool(permitted)
                if len(text.encode())>262144:raise Problem(413,"TOO_LARGE","Lienzo demasiado grande.")
                event=json.loads(text)
                if not isinstance(event,dict) or event.get("session_id")!=session_id or not isinstance(event.get("csrf_token"),str) or not secrets.compare_digest(event["csrf_token"],current["csrf"]):
                    raise Problem(403,"PREVIEW_CSRF","Sesión o CSRF incorrectos.")
                if event.get("type")=="heartbeat":
                    await ws.send_json({"type":"heartbeat","session_id":session_id});continue
                sequence=event.get("sequence")
                if type(sequence)is not int or sequence<=last_sequence:raise Problem(409,"OUT_OF_ORDER","Evento fuera de orden.")
                last_sequence=sequence
                blocks=[BlockEdit.model_validate(b).model_dump(mode="json") for b in event["delta_canvas_blocks"]]
                if not blocks or [b["order_index"] for b in blocks]!=list(range(1,len(blocks)+1)):raise ValueError()
                if "delta_metadata_values" in event and not isinstance(event["delta_metadata_values"],dict):raise ValueError()
                if not settings.preview_url or not settings.preview_token:raise Problem(503,"PREVIEW_UNAVAILABLE","Servicio de previsualización no configurado.")
                result=await run_in_threadpool(external_json,"POST",settings.preview_url,settings.preview_token,timeout=10,json={"canvas_blocks":blocks,"metadata_values":event.get("delta_metadata_values",{})})
                if not isinstance(result,dict) or not isinstance(result.get("html"),str):raise Problem(502,"PREVIEW_INVALID","Respuesta de previsualización inválida.")
                await ws.send_json({"session_id":session_id,"sequence":sequence,"rendered_preview_payload":result["html"],"sync_timestamp":now(),"scope":"BLOCKS_NOT_QUARTO"})
            except (ValueError,KeyError,TypeError,ValidationError):await ws.send_json({"type":"error","message":"El lienzo no cumple el esquema de previsualización."})
            except Problem as error:await ws.send_json({"type":"error","code":error.code,"message":error.message})
    except WebSocketDisconnect:pass
