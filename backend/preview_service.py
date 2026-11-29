"""Servicio local separado de vista de bloques. NO es renderizado de Quarto."""
import secrets
import html
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from .config import Settings
from .schemas import BlockEdit
from .export_quarto import render_blocks
from .rich_content import sanitize, Images

app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)


class PreviewPresentation(BaseModel):
    # Las vinculaciones LANDING_CV pueden no tener autor/fecha/portada.
    description: str = ""
    image: str = ""
    image_alt: str = ""


class Canvas(BaseModel):
    canvas_blocks:list[BlockEdit]
    title: str = ""
    presentation: PreviewPresentation | None = None


@app.post("/render")
def render(values:Canvas,authorization:str=Header("")):
    token=Settings.from_environment().preview_token
    if not token or not secrets.compare_digest(authorization,"Bearer "+token):raise HTTPException(401)
    body = render_blocks([b.model_dump(mode="json") for b in values.canvas_blocks])
    header = '<h2>' + html.escape(values.title) + '</h2>' if values.title else ''
    if values.presentation:
        profile = values.presentation
        if profile.description: header += '<p>' + html.escape(profile.description) + '</p>'
        if profile.image and profile.image not in Images(body).paths:
            header += '<img src="' + html.escape(profile.image, quote=True) + '" alt="' + html.escape(profile.image_alt, quote=True) + '">'
    return {"html":sanitize(header + body),"scope":"BLOCKS_NOT_QUARTO", "protocol_version":2}
