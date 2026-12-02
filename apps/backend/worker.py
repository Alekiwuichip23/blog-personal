"""Proceso separado: cola SQLite -> exportación aislada -> Quarto -> artefacto inmutable."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from .config import ROOT, Settings
from .db import Database, now
from .export_quarto import export


def run_once(database, *, build_root=None, renderer=None):
    build_root=(build_root or database.path.parent/"builds").resolve()
    with database.transaction() as db:
        db.execute("UPDATE builds SET status='FAILED',error='Trabajador interrumpido: reintento manual disponible' WHERE status='RUNNING' AND lease<?",(time.time(),))
        row=db.execute("SELECT * FROM builds WHERE status='QUEUED' AND attempts<3 ORDER BY id LIMIT 1").fetchone()
        if not row:return None
        job=dict(row);attempt=job["attempts"]+1
        db.execute("UPDATE builds SET status='RUNNING',attempts=?,lease=? WHERE id=?",(attempt,time.time()+240,job["id"]))
    folder=build_root/job["id"]/str(attempt)
    try:
        if hashlib.sha256(job["snapshot"].encode()).hexdigest()!=job["digest"]:raise ValueError("Huella de instantánea incorrecta")
        snapshot=json.loads(job["snapshot"])
        source=export(snapshot,folder/"source", media_root=database.path.parent/"media")
        if renderer:renderer(source)
        else:
            quarto=shutil.which("quarto")
            if not quarto:raise RuntimeError("Quarto no está disponible en el entorno del trabajador")
            env={k:v for k,v in os.environ.items() if not k.startswith("CMS_")}
            result=subprocess.run([quarto,"render","--no-execute"],cwd=source,env=env,capture_output=True,timeout=180)
            (folder/"render.log").write_bytes(result.stdout+result.stderr)
            if result.returncode:raise RuntimeError("Quarto devolvió un error; consulta el registro privado del intento")
        artifact=source/"_site"
        if not (artifact/"index.html").is_file():raise RuntimeError("Quarto no produjo index.html")
        # Public landing pages are carried through the isolated build and Pages output.
        for landing in ("portafolio", "producto"):
            source_landing = source / "sites" / landing
            artifact_landing = artifact / "sites" / landing
            if not (source_landing / "index.html").is_file():
                raise RuntimeError(f"La exportaci?n no produjo {landing}/index.html")
            if artifact_landing.exists():
                shutil.rmtree(artifact_landing)
            shutil.copytree(source_landing, artifact_landing)
        for file in artifact.rglob("*"):
            if file.is_file() and (file.suffix.lower() in {".py",".pdf",".sqlite3",".db"} or file.name.startswith(".env")):raise RuntimeError("Salida con recurso privado")
        for landing in ("portafolio", "producto"):
            pages_landing = ROOT / "docs" / "sites" / landing
            if pages_landing.exists():
                shutil.rmtree(pages_landing)
            shutil.copytree(artifact / landing, pages_landing)
        manifest={"job_id":job["id"],"snapshot_sha256":job["digest"],"attempt":attempt,"artifact_sha256":{p.relative_to(artifact).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in artifact.rglob("*") if p.is_file()},"deployment":"NOT_REQUESTED"}
        (folder/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
        with database.transaction() as db:db.execute("UPDATE builds SET status='SUCCEEDED',artifact=?,finished_at=?,error=NULL WHERE id=? AND status='RUNNING'",(str(artifact),now(),job["id"]))
    except Exception as error:
        folder.mkdir(parents=True,exist_ok=True)
        message="Compilación excedió 180 segundos" if isinstance(error,subprocess.TimeoutExpired) else str(error)
        (folder/"error.txt").write_text(message,encoding="utf-8")
        with database.transaction() as db:db.execute("UPDATE builds SET status='FAILED',error=?,finished_at=? WHERE id=?",(message[:1000],now(),job["id"]))
    return job["id"]


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--once",action="store_true");args=parser.parse_args()
    settings=Settings.from_environment();database=Database(settings.database,settings.admin_username,settings.admin_password,settings.database_url);database.initialize()
    while True:
        job=run_once(database)
        if job:print("Trabajo procesado:",job,flush=True)
        if args.once:break
        if not job:time.sleep(2)


if __name__=="__main__":main()
