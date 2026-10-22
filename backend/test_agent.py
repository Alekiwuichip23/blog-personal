"""DOBLE DE PRUEBA, nunca una auditoría real. Ejecutar solo si se desea probar el adaptador."""
import secrets
from urllib.parse import urlsplit
import httpx
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException
from pydantic import BaseModel

from .config import Settings
from .db import identifier, now

app=FastAPI(title="Agente de prueba · NO es revisión real")


class RequestReview(BaseModel):
    review_request_id:str
    document:dict
    callback_url:str


@app.post("/review",status_code=202)
def review(values:RequestReview,tasks:BackgroundTasks,authorization:str=Header("")):
    settings=Settings.from_environment()
    if not settings.agent_token or not secrets.compare_digest(authorization,"Bearer "+settings.agent_token):raise HTTPException(401)
    expected=settings.origin+f"/api/v1/documents/{values.document.get('document_id')}/review-report"
    if values.callback_url!=expected:raise HTTPException(422,"Callback fuera del origen configurado")
    def send():
        report={"report_id":identifier(),"findings":[{"issue":"SERVICIO DE PRUEBA: comprobar manualmente el contenido. Este dictamen no procede de un agente real."}],"audited_at":now()}
        try:
            response=httpx.post(values.callback_url,headers={"Authorization":"Bearer "+settings.callback_token,"X-Review-Request":values.review_request_id,"Idempotency-Key":values.review_request_id},json=report,timeout=10,trust_env=False)
            response.raise_for_status()
        except httpx.HTTPError:print("Callback de prueba fallido; revisa API y configuración técnica.",flush=True)
    tasks.add_task(send)
    return {"accepted":True,"test_service":True}
