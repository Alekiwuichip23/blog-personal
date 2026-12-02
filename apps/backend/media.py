"""Medios privados; extensión local, sin escrituras en assets/ o docs/."""
import io
import re
import uuid
import warnings
from pathlib import Path
from fastapi import APIRouter, Depends, Request, UploadFile, File
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from .auth import protect_api, require_admin
from .config import ROOT
from .services import Problem

LIMIT = 8 * 1024 * 1024
router = APIRouter()

def directory(database):
    return database.path.parent / 'uploads'

def media_file(folder, name):
    if not re.fullmatch(r'[a-f0-9]{32}\.(png|jpg|webp)', name):
        raise Problem(404, 'NOT_FOUND', 'Imagen no disponible.')
    path = folder / name
    if not path.is_file() or path.is_symlink():
        raise Problem(404, 'NOT_FOUND', 'Imagen no disponible.')
    return path

@router.post('/api/v1/media', dependencies=[Depends(protect_api)], tags=['Extensiones locales'])
async def upload(request: Request, file: UploadFile = File(...)):
    data = await file.read(LIMIT + 1)
    if len(data) > LIMIT: raise Problem(413, 'IMAGE_TOO_LARGE', 'La imagen debe pesar como máximo 8 MiB.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as image:
                fmt = image.format
                if fmt not in {'JPEG', 'PNG', 'WEBP'} or image.width * image.height > 25_000_000:
                    raise ValueError()
                image.verify()
            with Image.open(io.BytesIO(data)) as image:
                image.load()
                output = io.BytesIO()
                image.save(output, format=fmt)  # Elimina metadatos y contenido anexo.
    except (UnidentifiedImageError, ValueError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise Problem(422, 'INVALID_IMAGE', 'Selecciona una imagen JPEG, PNG o WebP válida, de hasta 25 megapíxeles.')
    folder = directory(request.app.state.database); folder.mkdir(parents=True, exist_ok=True)
    name = uuid.uuid4().hex + {'JPEG': '.jpg', 'PNG': '.png', 'WEBP': '.webp'}[fmt]
    with (folder / name).open('xb') as target: target.write(output.getvalue())
    return {'path': '/media/' + name, 'url': '/admin/media/' + name}

@router.get('/admin/media/{name}', dependencies=[Depends(require_admin)], include_in_schema=False)
def read(name: str, request: Request):
    return FileResponse(media_file(directory(request.app.state.database), name))

@router.get('/media/{name}', dependencies=[Depends(require_admin)], include_in_schema=False)
def preview(name: str, request: Request):
    return FileResponse(media_file(directory(request.app.state.database), name))

@router.get('/published-media/{name}', include_in_schema=False)
def published_media(name: str, request: Request):
    from .services import Problem
    expected = "/media/" + name
    with request.app.state.database.transaction() as db:
        referenced = False
        rows = db.execute("SELECT d.data,p.data AS presentation FROM documents d LEFT JOIN presentations p ON p.document_id=d.id WHERE d.status='PUBLICADO'").fetchall()
        for row in rows:
            if expected in row["data"] or (row["presentation"] and expected in row["presentation"]):
                referenced = True
                break
    if not referenced:
        raise Problem(404, 'NOT_FOUND', 'Imagen no disponible.')
    return FileResponse(media_file(directory(request.app.state.database), name))

@router.get('/admin/image/{name}', dependencies=[Depends(require_admin)], include_in_schema=False)
def existing(name: str):
    if Path(name).name != name or name.startswith('.') or Path(name).suffix.lower() not in {'.png','.jpg','.jpeg','.webp','.svg'}:
        raise Problem(404, 'NOT_FOUND', 'Imagen no disponible.')
    path = ROOT / 'content/recursos/images' / name
    if not path.is_file() or path.is_symlink(): raise Problem(404, 'NOT_FOUND', 'Imagen no disponible.')
    return FileResponse(path)
