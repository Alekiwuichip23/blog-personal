from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import admin, api
from .auth import Auth
from .config import Settings
from .db import Database
from .services import CMS, Problem


def create_app(settings=None):
    settings = settings or Settings.from_environment()
    database = Database(settings.database)

    @asynccontextmanager
    async def lifespan(app):
        database.initialize()
        yield

    app = FastAPI(title="CMS Core · Alessandra", version="0.2.0", docs_url=None,
                  redoc_url=None, openapi_url=None, lifespan=lifespan,
                  description="CMS local: publicación con instantáneas, compilación externa y adaptadores autenticados. PARAGRAPH es una extensión provisional autorizada. Consulte internal/integracion-cms.md.")
    app.state.settings, app.state.database = settings, database
    app.state.auth, app.state.cms = Auth(database, settings), CMS(database, settings)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[urlsplit(settings.origin).hostname])

    @app.middleware("http")
    async def private_headers(request: Request, call_next):
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            total = bytearray()
            async for chunk in request.stream():
                total.extend(chunk)
                if len(total) > 262144:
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

    app.include_router(api.router)
    app.include_router(admin.router)
    from .integrations import router as integration_router
    app.include_router(integration_router)
    from .live_preview import router as preview_router
    app.include_router(preview_router)
    return app


app = create_app()
