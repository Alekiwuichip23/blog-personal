"""Servicio local separado de vista de bloques. NO es renderizado de Quarto."""
import secrets
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from .config import Settings
from .schemas import BlockEdit
from .export_quarto import render_blocks

app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)


class Canvas(BaseModel):
    canvas_blocks:list[BlockEdit]


@app.post("/render")
def render(values:Canvas,authorization:str=Header("")):
    token=Settings.from_environment().preview_token
    if not token or not secrets.compare_digest(authorization,"Bearer "+token):raise HTTPException(401)
    return {"html":render_blocks([b.model_dump(mode="json") for b in values.canvas_blocks]),"scope":"BLOCKS_NOT_QUARTO"}
