"""Coordinación transaccional. Nunca ejecuta Quarto ni despliega."""
from datetime import date
import hashlib
import json
from pathlib import Path, PurePosixPath

from .config import ROOT
from .db import identifier, now
from .services import Problem, load


def image_path(value, media_root=None):
    if not value:
        return ""
    if value.startswith("/media/"):
        from .media import media_file
        media_file(media_root or ROOT / "var/uploads", value.removeprefix("/media/"))
        return value
    path = PurePosixPath(value.lstrip("/"))
    if "\\" in value or ".." in path.parts or not str(path).startswith("assets/images/"):
        raise Problem(422, "INVALID_IMAGE", "Selecciona una imagen local de assets/images/.")
    resolved = (ROOT / "content/recursos/images" / path.name).resolve()
    if not resolved.is_relative_to((ROOT / "content/recursos/images").resolve()) or not resolved.is_file() or resolved.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".svg"}:
        raise Problem(422, "INVALID_IMAGE", "La imagen local no existe o no está permitida.")
    return "/" + str(path)


def presentation(db, doc):
    row = db.execute("SELECT path,data FROM presentations WHERE document_id=?", (doc["document_id"],)).fetchone()
    if row:
        return {**json.loads(row["data"]), "path": row["path"]}
    folder = "posts" if doc["content_type"] == "DEV_BLOG" else "paginas"
    return {"author": "Alessandra Beltrán", "description": "", "date": date.today().isoformat(), "categories": [], "image": "", "image_alt": "", "path": f"{folder}/{doc['slug']}/index.qmd"}


def store_presentation(db, doc, values):
    current = presentation(db, doc)
    source_path = ROOT / "content" / current["path"]
    if not db.execute("SELECT 1 FROM presentations WHERE document_id=?", (doc["document_id"],)).fetchone() and source_path.exists():
        raise Problem(409, "PUBLIC_ROUTE_CONFLICT", "La ruta pertenece a una fuente existente; utiliza la importación o elige otro slug.")
    data = {**current, **values}
    from .categories import normalize
    data['categories'] = normalize(data.get('categories', []))
    data["image"] = image_path(data.get("image", ""), Path(db.execute("PRAGMA database_list").fetchone()[2]).parent / "uploads")
    db.execute("INSERT INTO presentations VALUES(?,?,?) ON CONFLICT(document_id) DO UPDATE SET data=excluded.data", (doc["document_id"], current["path"], json.dumps(data)))
    return data


def validate_binding(db, doc):
    binding = presentation(db, doc).get("binding")
    if binding and (len(doc["canvas_blocks"]) != 1 or doc["canvas_blocks"][0]["block_type"] != "PARAGRAPH"):
        raise Problem(422, "BOUND_TEXT_ONLY", "Esta sección del inicio requiere exactamente un bloque de párrafo. Su diseño permanece en Quarto.")


def enqueue(db):
    documents = [json.loads(row[0]) for row in db.execute("SELECT data FROM documents WHERE status='PUBLICADO' ORDER BY id")]
    entries = []
    for doc in documents:
        profile = store_presentation(db, doc, {})
        original = db.execute("SELECT original,digest FROM imports WHERE document_id=?", (doc["document_id"],)).fetchone()
        entries.append({"document": doc, "presentation": profile, "original": dict(original) if original else None})
    snapshot = {"version": 1, "entries": entries, "managed_paths": [row[0] for row in db.execute("SELECT path FROM presentations ORDER BY path")], "deployment": "NOT_REQUESTED"}
    encoded = json.dumps(snapshot, ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256(encoded.encode()).hexdigest()
    existing = db.execute("SELECT id FROM builds WHERE digest=?", (digest,)).fetchone()
    if existing:
        return existing[0]
    key = identifier()
    db.execute("INSERT INTO builds(id,digest,snapshot,status,created_at) VALUES(?,?,?,'QUEUED',?)", (key, digest, encoded, now()))
    return key


def jobs(database):
    with database.transaction() as db:
        return [dict(r) for r in db.execute("SELECT id,digest,status,attempts,error,artifact,created_at,finished_at FROM builds ORDER BY id DESC LIMIT 100")]


def retry(db, key):
    row = db.execute("SELECT status,attempts FROM builds WHERE id=?", (key,)).fetchone()
    if not row:
        raise Problem(404, "NOT_FOUND", "Trabajo inexistente.")
    if row["status"] != "FAILED" or row["attempts"] >= 3:
        raise Problem(409, "RETRY_DENIED", "Solo se reintentan fallos, con un máximo de tres intentos.")
    db.execute("UPDATE builds SET status='QUEUED',error=NULL WHERE id=?", (key,))
    return 202, {"job_id": key, "compilation": "QUEUED", "deployment": "NOT_REQUESTED"}
