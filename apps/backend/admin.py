from pathlib import Path
import hashlib
from html import escape

from fastapi import APIRouter, Depends, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from .auth import require_admin
from .services import Problem

router = APIRouter(prefix="/admin", include_in_schema=False)
ROOT = Path(__file__).resolve().parent
views = Jinja2Templates(directory=str(ROOT / "admin_views"))
CSS = (ROOT / "admin_assets/admin.css").read_text(encoding="utf-8")
EDITOR_REVISION = '2026-10-28-preview-3'
ASSET_REVISION = hashlib.sha256((ROOT / 'admin_assets/admin.js').read_bytes()).hexdigest()[:16]
REACT_INDEX = ROOT / 'admin_assets/react/index.html'


def render(request, view, *, admin=None, csrf="", error="", status=200, document_id=""):
    return views.TemplateResponse(request=request, name="panel.html", context={"view": view, "admin": admin, "csrf": csrf, "error": error, "document_id": document_id, "css": (ROOT / 'admin_assets/admin.css').read_text(encoding='utf-8'), "editor_revision": EDITOR_REVISION, "asset_revision": ASSET_REVISION}, status_code=status)


def spa_response(admin):
    if not REACT_INDEX.is_file():
        raise Problem(503, "ADMIN_UI_NOT_BUILT", "El panel React no está compilado. Ejecuta npm run build en apps/admin-cms/.")
    page = REACT_INDEX.read_text(encoding="utf-8")
    csrf_meta = f'<meta name="csrf-token" content="{escape(admin["csrf"], quote=True)}">'
    page = page.replace("</head>", f"  {csrf_meta}\n</head>", 1)
    return HTMLResponse(page)


@router.get('/editor-status')
def editor_status(admin=Depends(require_admin)):
    current = hashlib.sha256((ROOT / 'admin_assets/admin.js').read_bytes()).hexdigest()[:16]
    return {'revision': EDITOR_REVISION, 'assets_current': current == ASSET_REVISION}


def login_page(request, error="", status=200):
    auth = request.app.state.auth
    auth.invalidate(request.cookies.get("cms_login"))
    token, csrf = auth.issue()
    response = render(request, "login", csrf=csrf, error=error, status=status)
    auth.cookie(response, token, login=True)
    return response


@router.get("/login")
def login_get(request: Request):
    return login_page(request)


@router.post("/login")
async def login_post(request: Request):
    form = await request.form()
    auth = request.app.state.auth
    session = auth.session(request.cookies.get("cms_login"))
    try:
        auth.csrf(request, session, str(form.get("csrf", "")))
        username, password = str(form.get("username", "")).strip(), str(form.get("password", ""))
        if not username or len(username) > 100 or not 1 <= len(password) <= 256:
            raise Problem(401, "INVALID_CREDENTIALS", "Usuario o contraseña incorrectos.")
        token, _ = await run_in_threadpool(auth.login, username, password, request.client.host if request.client else "unknown")
    except Problem as error:
        return login_page(request, error.message, error.status)
    auth.invalidate(request.cookies.get("cms_login"))
    auth.invalidate(request.cookies.get("cms_session"))
    response = RedirectResponse("/admin/", status_code=303)
    response.delete_cookie("cms_login", path="/admin")
    auth.cookie(response, token)
    return response


@router.post("/logout")
async def logout(request: Request, admin=Depends(require_admin)):
    form = await request.form()
    auth = request.app.state.auth
    auth.csrf(request, admin, request.headers.get("x-csrf-token") or str(form.get("csrf", "")))
    auth.invalidate(request.cookies.get("cms_session"))
    response = RedirectResponse("/admin/login", status_code=303)
    response.delete_cookie("cms_session", path="/")
    return response


@router.get("/csrf")
def csrf(request: Request, admin=Depends(require_admin)):
    return {"csrf_token": admin["csrf"]}


@router.get("/")
def dashboard(request: Request, admin=Depends(require_admin)):
    return spa_response(admin)


@router.get("/documents")
def documents(request: Request, admin=Depends(require_admin)):
    return spa_response(admin)


@router.get("/documents/new")
def new_document(request: Request, admin=Depends(require_admin)):
    return spa_response(admin)


@router.get("/documents/{document_id}/edit")
def edit_document(document_id: str, request: Request, admin=Depends(require_admin)):
    return spa_response(admin)


@router.get("/templates")
def templates(request: Request, admin=Depends(require_admin)):
    return spa_response(admin)


@router.get("/builds")
def builds(request: Request, admin=Depends(require_admin)):
    return spa_response(admin)


@router.get("/assets/admin.js")
def script(admin=Depends(require_admin)):
    return FileResponse(ROOT / "admin_assets/admin.js", media_type="application/javascript")


@router.get("/openapi.json")
def openapi(request: Request, admin=Depends(require_admin)):
    return JSONResponse(request.app.openapi())


@router.get("/docs")
def api_docs(admin=Depends(require_admin)):
    return get_swagger_ui_html(openapi_url="/admin/openapi.json", title="CMS Core · API privada")


@router.get("/assets/vendor/{asset:path}")
def vendor(asset: str, admin=Depends(require_admin)):
    folder = (ROOT / "admin_assets/vendor").resolve()
    path = (folder / asset).resolve()
    if not path.is_relative_to(folder) or not path.is_file():
        raise Problem(404, "NOT_FOUND", "Recurso no disponible.")
    return FileResponse(path)


@router.get("/{path:path}")
def spa_subroute(path: str, admin=Depends(require_admin)):
    return spa_response(admin)
