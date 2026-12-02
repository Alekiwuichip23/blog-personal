import os

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import UUID7

from . import schemas as s
from .auth import protect_api

router = APIRouter(prefix="/api/v1", dependencies=[Depends(protect_api)])
errors = {400: {"description": "Idempotency-Key ausente o inválida"}, 401: {"description": "Sesión requerida"}, 403: {"description": "CSRF o permisos inválidos"}, 404: {"description": "Recurso inexistente"}, 409: {"description": "Conflicto, invariante o política pendiente"}, 422: {"description": "Validación"}}


def mutation(request, key, payload, operation, output=None, ttl=86400):
    status, result = request.app.state.cms.mutate(request.state.admin, request.method, request.url.path, key, payload, operation, ttl)
    if status == 204:
        return Response(status_code=204)
    if output:
        result = output.model_validate(result).model_dump(mode="json")
    return JSONResponse(result, status_code=status)


def sync_landing_if_local(request, site_id):
    if site_id not in {"site-portafolio", "site-producto"} or os.getenv("VERCEL") == "1":
        return
    from .export_quarto import sync_landing_files
    sync_landing_files(request.app.state.database, site_id)


@router.get("/sites", responses=errors, tags=["Sitios"])
def list_sites(request: Request):
    return {"items": request.app.state.cms.sites()}


@router.post("/sites", response_model=s.SiteView, status_code=201, responses=errors, tags=["Sitios"])
def create_site(values: s.SiteCreate, request: Request, idempotency_key: str | None = Header(default=None)):
    data = values.model_dump(mode="json")
    return mutation(request, idempotency_key, data, lambda db: request.app.state.cms.create_site(db, data), s.SiteView)


@router.get("/dashboard/summary", response_model=s.DashboardSummaryView, responses=errors, tags=["Dashboard"])
def dashboard_summary(request: Request, site_id: str | None = None, period: s.Literal["7d", "30d", "90d"] = "7d"):
    if site_id and not any(site["id"] == site_id for site in request.app.state.cms.sites()):
        from .services import Problem
        raise Problem(404, "SITE_NOT_FOUND", "El sitio no existe.")
    return request.app.state.cms.dashboard_summary(site_id, period)


@router.get("/metrics", responses=errors, tags=["Dashboard"])
def metrics_summary(request: Request, days: int = Query(7, ge=1, le=90), site_id: str | None = None):
    from datetime import date, timedelta
    start = (date.today() - timedelta(days=days - 1)).isoformat()
    with request.app.state.database.transaction() as db:
        sites = db.execute("SELECT id,name FROM sites WHERE is_active=1" + (" AND id=?" if site_id else "") + " ORDER BY created_at,id", ([site_id] if site_id else [])).fetchall()
        items = []
        total_views = total_unique = 0
        for site in sites:
            rows = db.execute("SELECT date,SUM(views) views,SUM(unique_visitors) unique_visitors,AVG(avg_dwell_time_sec) avg_dwell_time_sec FROM metric_snapshots WHERE site_id=? AND date>=? GROUP BY date ORDER BY date", (site["id"], start)).fetchall()
            site_views = sum(row["views"] for row in rows)
            site_unique = sum(row["unique_visitors"] for row in rows)
            total_views += site_views
            total_unique += site_unique
            items.append({"site_id": site["id"], "name": site["name"], "views": site_views, "unique_visitors": site_unique, "history": [dict(row) for row in rows]})
    return {
        "days": days,
        "total_views": total_views,
        "unique_visitors": total_unique,
        "items": items,
    }


@router.post("/templates", response_model=s.TemplateCreated, status_code=201, responses=errors, tags=["Plantillas"])
def create_template(values: s.TemplateCreate, request: Request, idempotency_key: str | None = Header(default=None)):
    data = values.model_dump(mode="json")
    return mutation(request, idempotency_key, data, lambda db: request.app.state.cms.create_template(db, data), s.TemplateCreated)


@router.get("/templates", response_model=s.TemplatePage, responses=errors, tags=["Plantillas"])
def list_templates(request: Request, target_type: s.ContentType | None = None, site_id: str | None = None, cursor: str | None = Query(None, max_length=200), limit: int = Query(20, ge=1, le=100)):
    return request.app.state.cms.listing("templates", cursor, limit, {"target_type": target_type, "site_id": site_id})


@router.put("/templates/{template_id}", response_model=s.TemplateUpdated, responses=errors, tags=["Plantillas"])
def update_template(template_id: UUID7, values: s.TemplateUpdate, request: Request, idempotency_key: str | None = Header(default=None)):
    data = values.model_dump(mode="json", exclude_unset=True)
    return mutation(request, idempotency_key, data, lambda db: request.app.state.cms.update_template(db, str(template_id), data), s.TemplateUpdated)


@router.delete("/templates/{template_id}", response_model=s.TemplateDeleted, responses=errors, tags=["Plantillas"])
def delete_template(template_id: UUID7, request: Request, fallback_template_id: UUID7 | None = None, idempotency_key: str | None = Header(default=None)):
    data = {"fallback_template_id": str(fallback_template_id) if fallback_template_id else None}
    return mutation(request, idempotency_key, data, lambda db: request.app.state.cms.delete_template(db, str(template_id), data["fallback_template_id"]), s.TemplateDeleted)


@router.post("/documents", response_model=s.DocumentCreated, status_code=201, responses=errors, tags=["Documentos"])
def create_document(values: s.DocumentCreate, request: Request, idempotency_key: str | None = Header(default=None)):
    data = values.model_dump(mode="json")
    return mutation(request, idempotency_key, data, lambda db: request.app.state.cms.create_document(db, data), s.DocumentCreated)


@router.get("/documents", response_model=s.DocumentPage, responses=errors, tags=["Documentos"], summary="Listar documentos (extensión local para el panel)")
def list_documents(request: Request, status: s.Status | None = None, content_type: s.ContentType | None = None, site_id: str | None = None, cursor: str | None = Query(None, max_length=200), limit: int = Query(20, ge=1, le=100)):
    return request.app.state.cms.listing("documents", cursor, limit, {"status": status, "content_type": content_type, "site_id": site_id})


@router.get("/documents/{document_id}", response_model=s.DocumentView, responses=errors, tags=["Documentos"])
def get_document(document_id: UUID7, request: Request):
    return request.app.state.cms.document(str(document_id))


@router.put("/documents/{document_id}", response_model=s.DocumentEdited, responses=errors | {503: {"description": "Compilador pendiente para publicaciones editables"}}, tags=["Documentos"])
def update_document(document_id: UUID7, values: s.DocumentUpdate, request: Request, idempotency_key: str | None = Header(default=None)):
    data = values.model_dump(mode="json", exclude_unset=True)
    current = request.app.state.cms.document(str(document_id))
    response = mutation(request, idempotency_key, data, lambda db: request.app.state.cms.update_document(db, str(document_id), data), s.DocumentEdited)
    if response.status_code < 300:
        sync_landing_if_local(request, current.get("site_id"))
    return response


@router.delete("/documents/{document_id}", status_code=204, responses=errors, tags=["Documentos"])
def delete_document(document_id: UUID7, request: Request, idempotency_key: str | None = Header(default=None)):
    return mutation(request, idempotency_key, {}, lambda db: request.app.state.cms.delete_document(db, str(document_id)))


@router.post("/documents/{document_id}/archive", response_model=s.Archived, responses=errors, tags=["Documentos"])
def archive_document(document_id: UUID7, request: Request, idempotency_key: str | None = Header(default=None)):
    current = request.app.state.cms.document(str(document_id))
    response = mutation(request, idempotency_key, {}, lambda db: request.app.state.cms.archive_document(db, str(document_id)), s.Archived)
    if response.status_code < 300:
        sync_landing_if_local(request, current.get("site_id"))
    return response


@router.post("/documents/{document_id}/publish", status_code=202, response_model=s.Published, responses=errors, tags=["Publicación"])
def publish(document_id: UUID7, values: s.Publish, request: Request, idempotency_key: str | None = Header(None)):
    current = request.app.state.cms.document(str(document_id))
    response = mutation(request, idempotency_key, values.model_dump(), lambda db: request.app.state.cms.publish_document(db, str(document_id), values.override_review_warnings), s.Published)
    if response.status_code < 300:
        sync_landing_if_local(request, current.get("site_id"))
    return response


@router.post("/documents/{document_id}/submit-review", status_code=202, response_model=s.ReviewSubmitted, responses=errors | {503: {"description": "Agente no configurado"}}, tags=["Revisión"])
def submit_review(document_id: UUID7, request: Request, idempotency_key: str | None = Header(None)):
    return mutation(request, idempotency_key, {}, lambda db: request.app.state.cms.submit_review(db, str(document_id)), s.ReviewSubmitted, ttl=3600)


@router.get("/documents/{document_id}/metrics", responses=errors | {503: {"description": "Servicio analítico no integrado"}}, tags=["Integraciones pendientes"])
def metrics(document_id: UUID7, request: Request, date_from: str | None = None, date_to: str | None = None):
    from .integrations import fetch_metrics
    return fetch_metrics(request.app.state.cms.document(str(document_id)), request.app.state.settings, date_from, date_to)


@router.get("/documents/{document_id}/presentation", tags=["Extensiones locales"])
def get_presentation(document_id: UUID7, request: Request):
    from .publishing import presentation
    with request.app.state.database.transaction() as db:
        from .services import load
        return presentation(db, load(db, "documents", str(document_id)))


@router.put("/documents/{document_id}/presentation", tags=["Extensiones locales"], responses=errors)
def put_presentation(document_id: UUID7, values: s.Presentation, request: Request, idempotency_key: str | None = Header(None)):
    from .publishing import store_presentation, enqueue
    from .services import load, Problem
    def operation(db):
        doc = load(db, "documents", str(document_id))
        is_editable_landing = doc.get("site_id") in {"site-portafolio", "site-producto"} and (doc.get("frozen_template") or {}).get("allow_published_edit")
        if doc["status"] == "ARCHIVADO" or (doc["status"] == "PUBLICADO" and not is_editable_landing):
            raise Problem(409, "PRESENTATION_LOCKED", "Los datos de presentación se fijan al publicar.")
        result = store_presentation(db, doc, values.model_dump())
        return 200, result
    doc = request.app.state.cms.document(str(document_id))
    response = mutation(request, idempotency_key, values.model_dump(), operation)
    if response.status_code < 300 and doc.get("status") == "PUBLICADO":
        sync_landing_if_local(request, doc.get("site_id"))
    return response


@router.get("/builds", tags=["Compilación local"])
def list_builds(request: Request):
    from .publishing import jobs
    return {"items": jobs(request.app.state.database), "deployment": "NOT_REQUESTED"}


@router.post("/builds/{job_id}/retry", status_code=202, tags=["Compilación local"], responses=errors)
def retry_build(job_id: UUID7, request: Request, idempotency_key: str | None = Header(None)):
    from .publishing import retry
    return mutation(request, idempotency_key, {}, lambda db: retry(db, str(job_id)))


@router.get("/services", tags=["Extensiones locales"])
def services(request: Request):
    settings = request.app.state.settings
    return {"review": "CONFIGURED" if all([settings.agent_url,settings.agent_token,settings.callback_token]) else "NOT_CONFIGURED", "preview": "CONFIGURED" if settings.preview_url and settings.preview_token else "NOT_CONFIGURED", "metrics": "CONFIGURED" if settings.metrics_url and settings.metrics_token else "NOT_CONFIGURED", "deployment": "NOT_REQUESTED"}


@router.get("/images", tags=["Extensiones locales"])
def images(request: Request):
    from .config import ROOT
    from .media import directory
    uploaded = ["/media/" + p.name for p in directory(request.app.state.database).glob("*") if p.is_file() and not p.is_symlink()]
    return {"items": uploaded + ["/assets/" + p.relative_to(ROOT / "content/recursos").as_posix() for p in (ROOT / "content/recursos/images").glob("*") if p.is_file() and not p.is_symlink() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".svg"}]}


@router.get('/categories', tags=['Extensiones locales'])
def categories():
    from .categories import catalog
    return {'items': catalog()}


@router.get("/documents/{document_id}/review-status", tags=["Revisión"])
def review_status(document_id: UUID7, request: Request):
    request.app.state.cms.document(str(document_id))
    with request.app.state.database.transaction() as db:
        row = db.execute("SELECT id,status,attempts,error FROM review_tasks WHERE document_id=? ORDER BY id DESC LIMIT 1", (str(document_id),)).fetchone()
        return dict(row) if row else {"status": "NOT_REQUESTED"}


@router.post("/documents/{document_id}/retry-review", status_code=202, tags=["Extensiones locales"])
def retry_review(document_id: UUID7, request: Request, idempotency_key: str | None = Header(None)):
    from .services import load, Problem
    def operation(db):
        doc = load(db,"documents",str(document_id))
        task = db.execute("SELECT * FROM review_tasks WHERE document_id=? ORDER BY id DESC LIMIT 1",(str(document_id),)).fetchone()
        if doc["status"]!="EN_REVISION" or not task or task["status"]!="FAILED" or task["attempts"]>=3 or task["revision"]!=doc["updated_at"]:
            raise Problem(409,"RETRY_DENIED","No existe un envío fallido vigente que pueda reintentarse.")
        db.execute("UPDATE review_tasks SET status='QUEUED',error=NULL WHERE id=?",(task["id"],))
        return 202,{"review_request_id":task["id"],"status":"QUEUED"}
    return mutation(request,idempotency_key,{},operation)


@router.get("/documents/{document_id}/original", tags=["Extensiones locales"])
def original(document_id: UUID7, request: Request):
    request.app.state.cms.document(str(document_id))
    with request.app.state.database.transaction() as db:
        row = db.execute("SELECT original,source AS path FROM imports WHERE document_id=?", (str(document_id),)).fetchone()
        return dict(row) if row else {"original": None}
