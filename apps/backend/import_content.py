"""Migración autorizada: fuentes originales recuperables y publicaciones históricas inmutables."""
import argparse
from datetime import date, datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import re
import sqlite3

import yaml

from .config import ROOT, Settings
from .db import Database, identifier, now
from .schemas import DocumentCreate
from .services import CMS, Problem, save_document
from .publishing import image_path, enqueue


def backup_database(database):
    if database.database_url:
        raise RuntimeError("DATABASE_URL usa PostgreSQL; genera un backup desde el proveedor antes de importar contenido.")
    folder = database.path.parent / "backups"; folder.mkdir(parents=True, exist_ok=True)
    target = folder / ("cms-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".sqlite3")
    with sqlite3.connect(target) as output:
        if database.path.exists():
            with sqlite3.connect(database.path.resolve().as_uri()+"?mode=ro", uri=True) as source: source.backup(output)
        else: output.execute("CREATE TABLE backup_info(note TEXT)"); output.execute("INSERT INTO backup_info VALUES('No existía base de datos antes de esta importación')")
    return target


def split_source(text):
    match = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not match: raise ValueError("Front matter YAML ausente")
    metadata = yaml.safe_load(match[1])
    if not isinstance(metadata, dict): raise ValueError("Front matter no es un mapa")
    return metadata, text[match.end():]


def source_blocks(body):
    """Índice de bloques para consulta. El original es autoridad para tablas/HTML/Markdown."""
    blocks=[]; pending=[]; lines=body.splitlines(); index=0
    def add(kind,payload): blocks.append({"block_type":kind,"order_index":len(blocks)+1,"content_payload":payload})
    def flush():
        if pending: add("PARAGRAPH",{"text":"\n".join(pending)});pending.clear()
    while index<len(lines):
        line=lines[index]
        fence=re.match(r"^```([\w+-]*)\s*$",line)
        if fence:
            flush(); code=[];index+=1
            while index<len(lines) and lines[index]!="```":code.append(lines[index]);index+=1
            if index==len(lines): raise ValueError("Bloque de código sin cierre")
            add("CODE",{"code":"\n".join(code),"language":fence[1]});index+=1;continue
        if line.startswith("```{=html}"):
            flush();index+=1
            while index<len(lines) and lines[index]!="```":index+=1
            if index==len(lines):raise ValueError("Bloque HTML sin cierre")
            index+=1;continue  # Preservado íntegro en original, no ejecutado como bloque editorial.
        heading=re.match(r"^#{1,6}\s+(.+)$",line)
        if heading: flush();add("HEADING",{"text":heading[1]})
        elif not line.strip():flush()
        else:pending.append(line)
        index+=1
    flush()
    if not blocks:raise ValueError("Artículo vacío")
    return blocks


def plan(database, root=ROOT):
    records=[];conflicts=[];existing={};slugs={}
    if database.database_url:
        database.initialize()
        with database.transaction() as db:
            existing={r[0]:r[1:] for r in db.execute("SELECT source,document_id,digest FROM imports")}
            slugs=dict(db.execute("SELECT slug,id FROM documents"))
    elif database.path.exists():
        with sqlite3.connect(database.path.resolve().as_uri()+"?mode=ro",uri=True) as db:
            tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "imports" in tables:existing={r[0]:r[1:] for r in db.execute("SELECT source,document_id,digest FROM imports")}
            if "documents" in tables:slugs=dict(db.execute("SELECT slug,id FROM documents"))
    for file in sorted((root/"content/posts").glob("*/index.qmd")):
        source=file.relative_to(root).as_posix()
        try:
            if file.is_symlink() or not file.resolve().is_relative_to(root.resolve()):raise ValueError("Ruta no permitida")
            original=file.read_bytes().decode("utf-8");digest=hashlib.sha256(original.encode()).hexdigest()
            metadata,body=split_source(original);slug=file.parent.name
            if source in existing:
                if existing[source][1]!=digest: raise ValueError("La fuente cambió después de importarse: requiere conciliación manual")
                records.append({"source":source,"action":"UNCHANGED","document_id":existing[source][0],"digest":digest});continue
            if slug in slugs:raise ValueError("Slug ocupado por otro documento")
            editorial_date=str(metadata["date"]);date.fromisoformat(editorial_date)
            for name in ["title","author","categories","image"]:
                if name not in metadata:raise ValueError("Falta "+name)
            image_path(metadata["image"])
            blocks=source_blocks(body)
            record={"source":source,"action":"IMPORT","digest":digest,"original":original,"slug":slug,"blocks":blocks,
                    "presentation":{"author":metadata["author"],"date":editorial_date,"categories":metadata["categories"],"description":metadata.get("description",""),"image":metadata["image"],"image_alt":metadata.get("image-alt",""),"path":f"posts/{slug}/index.qmd","source_preserved":True},"title":metadata["title"],
                    "notice":"Fuente Quarto íntegra conservada y utilizada para exportar. Tablas, listas, atributos, enlaces y HTML no se convierten a bloques editables; publicación inmutable."}
            records.append(record)
        except (ValueError,KeyError,TypeError,yaml.YAMLError,Problem) as error:conflicts.append({"source":source,"error":getattr(error,"message",str(error))})
    return {"records":records,"conflicts":conflicts,"lossless_strategy":"original-source-for-immutable-publications"}


def migration_template(db, kind, editable=False):
    name="Migración Quarto · "+kind
    row=db.execute("SELECT id FROM templates WHERE name=?",(name,)).fetchone()
    if row:return row[0]
    return CMS(None).create_template(db,{"name":name,"target_type":kind,"allow_published_edit":editable,"is_default":False,"metadata_contract":[{"field_key":"reading_time","expected_type":"INT","is_required":False}],"layout_structure":{"regions":["header","main_canvas","footer"]}})[1]["template_id"]


def apply_plan(database, report):
    if report["conflicts"]:raise ValueError("Importación cancelada: existen conflictos; no se aplicó ningún artículo.")
    cms=CMS(database)
    with database.transaction() as db:
        template=migration_template(db,"DEV_BLOG")
        for record in report["records"]:
            if record["action"]!="IMPORT":continue
            # Recheck inside the transaction; concurrent imports cannot duplicate content.
            if db.execute("SELECT 1 FROM imports WHERE source=?",(record["source"],)).fetchone():raise ValueError("La correspondencia cambió; vuelve a simular.")
            values=DocumentCreate(title=record["title"],slug=record["slug"],content_type="DEV_BLOG",template_id=template,metadata_values={},canvas_blocks=record["blocks"]).model_dump(mode="json")
            _,doc=cms.create_document(db,values)
            template_data=json.loads(db.execute("SELECT data FROM templates WHERE id=?",(template,)).fetchone()[0])
            doc.update(status="PUBLICADO",published_at=record["presentation"]["date"]+"T00:00:00Z",frozen_template={k:template_data[k] for k in ["layout_structure","metadata_contract","allow_published_edit"]})
            save_document(db,doc)
            db.execute("INSERT INTO presentations VALUES(?,?,?)",(doc["document_id"],record["source"],json.dumps(record["presentation"])))
            db.execute("INSERT INTO imports VALUES(?,?,?,?,?)",(record["source"],doc["document_id"],record["digest"],record["original"],now()))
        return enqueue(db)


HOME_PATTERNS={"intro":r'(<p class="intro">)(.*?)(</p>)',"about":r'(<h2 id="sobre-titulo">Un poco sobre mí</h2><p>)(.*?)(</p>)'}


def import_home(database, apply=False, root=ROOT):
    text=(root/"index.qmd").read_text(encoding="utf-8")
    values={}
    for binding,pattern in HOME_PATTERNS.items():
        matches=list(re.finditer(pattern,text,re.S))
        if len(matches)!=1 or "<" in matches[0][2]:raise ValueError("Sección no convertible de forma segura: "+binding)
        values[binding]=html.unescape(matches[0][2])
    if not apply:return {"bindings":list(values),"scope":"Solo descripción de portada y biografía; diseño, fotografía, títulos y proyectos conservados en Quarto"}
    with database.transaction() as db:
        template=migration_template(db,"LANDING_CV",True);cms=CMS(database)
        for binding,content in values.items():
            path="@home/"+binding
            if db.execute("SELECT 1 FROM presentations WHERE path=?",(path,)).fetchone():continue
            _,doc=cms.create_document(db,{"title":"Inicio · descripción" if binding=="intro" else "Sobre mí · biografía","slug":"inicio-descripcion" if binding=="intro" else "sobre-mi-biografia","content_type":"LANDING_CV","template_id":template,"metadata_values":{},"canvas_blocks":[{"block_type":"PARAGRAPH","order_index":1,"content_payload":{"text":content},"style_config":None}]})
            t=json.loads(db.execute("SELECT data FROM templates WHERE id=?",(template,)).fetchone()[0])
            doc.update(status="PUBLICADO",published_at=now(),frozen_template={k:t[k] for k in ["layout_structure","metadata_contract","allow_published_edit"]});save_document(db,doc)
            db.execute("INSERT INTO presentations VALUES(?,?,?)",(doc["document_id"],path,json.dumps({"binding":binding})))
        return {"job_id":enqueue(db),"bindings":list(values)}


def main():
    parser=argparse.ArgumentParser();group=parser.add_mutually_exclusive_group(required=True);group.add_argument("--dry-run",action="store_true");group.add_argument("--apply",action="store_true");parser.add_argument("--home",action="store_true");args=parser.parse_args()
    settings=Settings.from_environment();database=Database(settings.database,settings.admin_username,settings.admin_password,settings.database_url)
    backup=backup_database(database) if args.apply else None
    report=import_home(database,False) if args.home else plan(database)
    printable={k:v for k,v in report.items() if k!="records"}
    if "records" in report:printable["records"]=[{k:v for k,v in r.items() if k not in {"original","blocks"}} for r in report["records"]]
    print(json.dumps(printable,ensure_ascii=True,indent=2))
    if args.apply:
        if report.get("conflicts"):raise SystemExit("Conflictos detectados; nada importado. Backup: "+str(backup))
        database.initialize()
        result=import_home(database,True) if args.home else {"job_id":apply_plan(database,report)}
        print(json.dumps({"backup":str(backup),**result}))


if __name__=="__main__":main()
