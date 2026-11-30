from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit
import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import admin, api
from .auth import Auth
from .config import Settings
from .db import Database
from .services import CMS, Problem

BACKEND_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_ROOT.parent


def create_app(settings=None):
    settings = settings or Settings.from_environment()
    database = Database(settings.database, settings.admin_username, settings.admin_password)

    @asynccontextmanager
    async def lifespan(app):
        database.initialize()
        if settings.admin_password:
            with database.transaction() as db:
                has_admin = db.execute("SELECT 1 FROM users WHERE username=?", (settings.admin_username,)).fetchone()
            if not has_admin:
                try:
                    app.state.auth.create_admin(settings.admin_username, settings.admin_password)
                except ValueError:
                    with database.transaction() as db:
                        if not db.execute("SELECT 1 FROM users WHERE username=?", (settings.admin_username,)).fetchone():
                            raise
        elif os.getenv("VERCEL") == "1":
            with database.transaction() as db:
                has_admin = db.execute("SELECT 1 FROM users LIMIT 1").fetchone()
            if not has_admin:
                raise RuntimeError("Configura CMS_ADMIN_PASSWORD (mínimo 12 caracteres) para crear el administrador inicial en Vercel.")
        yield

    app = FastAPI(title="CMS Core · Alessandra", version="0.2.0", docs_url=None,
                  redoc_url=None, openapi_url=None, lifespan=lifespan,
                  description="CMS local: publicación con instantáneas, compilación externa y adaptadores autenticados. PARAGRAPH es una extensión provisional autorizada. Consulte internal/integracion-cms.md.")
    app.state.settings, app.state.database = settings, database
    app.state.auth, app.state.cms = Auth(database, settings), CMS(database, settings)
    allowed_hosts = {urlsplit(settings.origin).hostname}
    for host in (os.getenv("VERCEL_URL"), os.getenv("VERCEL_PROJECT_PRODUCTION_URL")):
        if host:
            allowed_hosts.add(urlsplit("//" + host).hostname)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=sorted(allowed_hosts))

    @app.middleware("http")
    async def private_headers(request: Request, call_next):
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            total = bytearray()
            async for chunk in request.stream():
                total.extend(chunk)
                if len(total) > (8 * 1024 * 1024 + 65536 if request.url.path == "/api/v1/media" else 262144):
                    return JSONResponse({"detail": {"code": "BODY_TOO_LARGE", "message": "Límite local: 256 KiB por solicitud."}}, status_code=413)
            request._body = bytes(total)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        if settings.cookie_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @app.exception_handler(Problem)
    async def problem(request: Request, error: Problem):
        if error.status == 401 and request.url.path.startswith("/admin/"):
            return RedirectResponse("/admin/login", status_code=303)
        return JSONResponse({"detail": {"code": error.code, "message": error.message}}, status_code=error.status)

    @app.exception_handler(RequestValidationError)
    async def validation(request: Request, error: RequestValidationError):
        return JSONResponse({"detail": [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in error.errors()]}, status_code=422)

    from .media import router as media_router
    app.include_router(media_router)
    app.include_router(api.router)

    def landing_response(site_id: str, folder: str):
        from .export_quarto import render_landing_page
        base_path = PROJECT_ROOT / "docs" / folder / "index.html"
        source = base_path.read_text(encoding="utf-8")
        marker = f'<div data-cms-managed-content="{site_id}"></div>'
        start = f'<!--CMS-MANAGED-START:{site_id}-->'
        # Older exported copies consumed the marker. Recover the checked-in base
        # page so the current CMS content can still be rendered deterministically.
        if marker not in source and start not in source:
            source = (PROJECT_ROOT / folder / "index.html").read_text(encoding="utf-8")
        rendered = render_landing_page(
            database,
            site_id,
            source,
            media_root=database.path.parent / "uploads",
            root=PROJECT_ROOT,
        )
        return HTMLResponse(rendered)

    @app.get("/portafolio", include_in_schema=False)
    def portfolio_no_slash():
        return RedirectResponse("/portafolio/", status_code=307)

    @app.get("/portafolio/", response_class=HTMLResponse, include_in_schema=False)
    def portfolio_page():
        return landing_response("site-portafolio", "portafolio")

    @app.get("/producto", include_in_schema=False)
    def product_no_slash():
        return RedirectResponse("/producto/", status_code=307)

    @app.get("/producto/", response_class=HTMLResponse, include_in_schema=False)
    def product_page():
        return landing_response("site-producto", "producto")

    app.mount("/portafolio", StaticFiles(directory=str(PROJECT_ROOT / "portafolio"), html=True, check_dir=False), name="public-portfolio")
    app.mount("/producto", StaticFiles(directory=str(PROJECT_ROOT / "producto"), html=True, check_dir=False), name="public-product")
    app.mount("/admin/assets/react", StaticFiles(directory=str(BACKEND_ROOT / "admin_assets/react"), check_dir=False), name="admin-react-assets")
    app.include_router(admin.router)
    from .integrations import router as integration_router
    app.include_router(integration_router)
    from .live_preview import router as preview_router
    app.include_router(preview_router)
    app.mount("/", StaticFiles(directory=str(PROJECT_ROOT / "docs"), html=True, check_dir=False), name="public-quarto")
    return app


app = create_app()
