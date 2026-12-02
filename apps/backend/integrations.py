"""Adaptadores HTTP externos y callback con identidad técnica, nunca cookie de panel."""
from datetime import date
import json
import secrets

import httpx
from fastapi import APIRouter, Depends, Header, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError, UUID7
from typing import Annotated

from .schemas import ReviewReport
from .services import Problem

router = APIRouter()
technical_bearer = HTTPBearer(auto_error=False)


def technical(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(technical_bearer)):
    expected = request.app.state.settings.callback_token
    if not expected or not credentials or not secrets.compare_digest(credentials.credentials, expected):
        raise Problem(401, "TECHNICAL_AUTH_REQUIRED", "Se requiere la identidad técnica del agente.")


@router.post("/api/v1/documents/{document_id}/review-report", dependencies=[Depends(technical)], tags=["Revisión"], responses={401: {"description": "Identidad técnica requerida"}, 409: {"description": "Revisión obsoleta"}})
def callback(document_id: UUID7, values: ReviewReport, request: Request, idempotency_key: str | None = Header(None), x_review_request: str | None = Header(None)):
    data = values.model_dump(mode="json")
    status, result = request.app.state.cms.mutate({"id": "external-review-agent"}, "POST", request.url.path, idempotency_key, {"request": x_review_request, **data}, lambda db: request.app.state.cms.review_report(db, str(document_id), x_review_request, data))
    return JSONResponse(result, status_code=status)


Count = Annotated[StrictInt, Field(ge=0)]


class MetricSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: UUID7
    metric_reference_id: str
    views_total: Count
    unique_visitors: Count
    avg_dwell_time_sec: Count
    bounce_rate_bp: Count
    conversion_rate_bp: Count
    ad_impressions: Count
    post_lifecycle_stage: str  # Enum exacto truncado; no se inventa su catálogo.


def external_json(method, url, token, *, timeout, transport=None, **kwargs):
    try:
        with httpx.Client(timeout=timeout, transport=transport, follow_redirects=False, trust_env=False) as client:
            with client.stream(method, url, headers={"Authorization": f"Bearer {token}"}, **kwargs) as response:
                if response.status_code not in {200, 201, 202}:
                    raise Problem(502, "UPSTREAM_ERROR", "El servicio externo rechazó la solicitud.")
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > 1048576:
                        raise Problem(502, "UPSTREAM_INVALID", "Respuesta externa demasiado grande.")
                return json.loads(body) if body else {}
    except httpx.TimeoutException:
        raise Problem(504, "UPSTREAM_TIMEOUT", "El servicio externo no respondió dentro del tiempo permitido.")
    except (httpx.HTTPError, ValueError):
        raise Problem(502, "UPSTREAM_UNAVAILABLE", "No fue posible obtener una respuesta externa válida.")


def fetch_metrics(doc, settings, start=None, end=None, transport=None):
    if doc["status"] not in {"PUBLICADO", "ARCHIVADO"}:
        raise Problem(409, "INVALID_STATE", "Las métricas requieren un documento publicado o archivado.")
    try:
        if start: date.fromisoformat(start)
        if end: date.fromisoformat(end)
        if start and end and start > end: raise ValueError()
    except ValueError:
        raise Problem(422, "INVALID_DATES", "Usa fechas YYYY-MM-DD y un intervalo ordenado.")
    if not settings.metrics_url or not settings.metrics_token:
        raise Problem(503, "METRICS_UNAVAILABLE", "Servicio de métricas no configurado.")
    params = {k: v for k, v in {"date_from": start, "date_to": end}.items() if v}
    data = external_json("GET", settings.metrics_url.rstrip("/") + "/" + doc["document_id"], settings.metrics_token, timeout=15, params=params, transport=transport)
    try:
        result = MetricSnapshot.model_validate(data).model_dump(mode="json")
        if result["document_id"] != doc["document_id"] or not result["metric_reference_id"] or not result["post_lifecycle_stage"]:
            raise ValueError()
        return result
    except (ValidationError, ValueError):
        raise Problem(502, "METRICS_INVALID", "El servicio devolvió métricas incompatibles con el contrato.")
