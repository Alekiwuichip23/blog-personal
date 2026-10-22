"""Exportación allowlist. El contenido editorial nuevo solo produce HTML escapado."""
import hashlib
import html
import json
from pathlib import Path, PurePosixPath
import re
import shutil

import yaml

from .config import ROOT
from .import_content import HOME_PATTERNS


def safe_relative(value):
    path=PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or "\\" in value or not path.parts:
        raise ValueError("Ruta de exportación no permitida")
    if path.parts[0] not in {"posts","paginas"} or path.name!="index.qmd":
        raise ValueError("La ruta del documento debe estar en posts/ o paginas/")
    return str(path)


def render_blocks(blocks):
    fragments=[]
    for block in blocks:
        payload=block["content_payload"];kind=block["block_type"]
        if kind=="HEADING":fragments.append("<h2>"+html.escape(str(payload.get("text","")))+"</h2>")
        elif kind=="PARAGRAPH":
            for paragraph in payload["text"].replace("\r\n","\n").split("\n\n"):
                if paragraph:fragments.append("<p>"+html.escape(paragraph).replace("\n","<br>\n")+"</p>")
        elif kind=="CODE":
            language=re.sub(r"[^a-zA-Z0-9_+-]","",str(payload.get("language","")))
            fragments.append('<pre><code class="language-'+language+'">'+html.escape(str(payload.get("code","")))+"</code></pre>")
        else:raise ValueError("Bloque no exportable")
    return "\n".join(fragments)


def article_source(doc, profile):
    # JSON strings are also valid YAML. No editorial value can inject YAML keys.
    values={"title":html.escape(doc["title"]),"author":html.escape(profile["author"]),"date":profile["date"],"description":html.escape(profile["description"]),"categories":[html.escape(c) for c in profile["categories"]],"date-format":"D [de] MMMM [de] YYYY"}
    if profile.get("image"):
        values.update(image=profile["image"],**{"image-alt":html.escape(profile.get("image_alt",""))})
    header="---\n"+"\n".join(f"{key}: {json.dumps(value,ensure_ascii=False)}" for key,value in values.items())+"\n---\n\n"
    body=render_blocks(doc["canvas_blocks"])
    if profile.get("image"):body=f'<img class="article-cover" src="{html.escape(profile["image"],quote=True)}" alt="{html.escape(profile.get("image_alt",""),quote=True)}">\n'+body
    body+='\n<a class="back-to-blog" href="../../blog/index.qmd">← Volver al blog</a>'
    # A fence longer than any run in editorial text cannot be closed by that text.
    fence="`"*(max([len(m[0]) for m in re.finditer(r"`+",body)]+[2])+1)
    return header+fence+"{=html}\n"+body+"\n"+fence+"\n"


def export(snapshot, destination, root=ROOT):
    destination=Path(destination).resolve()
    if destination.exists():raise ValueError("La exportación requiere un directorio nuevo; no se sobrescribe ningún proyecto")
    if destination==root.resolve() or destination.is_relative_to((root/"docs").resolve()) or destination.is_relative_to((root/"_site").resolve()):raise ValueError("Destino público original prohibido")
    destination.mkdir(parents=True)
    managed=set(snapshot["managed_paths"])
    files=[root/"index.qmd",root/"blog/index.qmd",root/"styles.scss",root/".nojekyll"]
    for folder in ["assets","templates","proyectos","posts"]:
        files.extend(p for p in (root/folder).rglob("*") if p.is_file())
    for file in files:
        relative=file.relative_to(root).as_posix()
        if relative in managed:continue
        if file.is_symlink() or not file.resolve().is_relative_to(root.resolve()):raise ValueError("Recurso público con enlace fuera del proyecto")
        if file.suffix.lower() in {".py",".pdf",".db",".sqlite",".sqlite3"} or file.name.startswith(".env"):raise ValueError("Archivo privado en recursos públicos")
        if file.is_file():
            target=destination/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(file,target)
    config=yaml.safe_load((root/"_quarto.yml").read_text(encoding="utf-8"))
    config["project"]["output-dir"]="_site"
    config["project"]["render"].append("paginas/**/*.qmd")
    config["execute"]={"enabled":False}
    (destination/"_quarto.yml").write_text(yaml.safe_dump(config,allow_unicode=True,sort_keys=False),encoding="utf-8")
    home=(destination/"index.qmd").read_text(encoding="utf-8")
    for entry in snapshot["entries"]:
        doc,profile=entry["document"],entry["presentation"]
        if doc["status"]!="PUBLICADO" or not doc.get("frozen_template"):raise ValueError("La instantánea contiene un documento no publicable")
        if profile.get("binding"):
            pattern=HOME_PATTERNS.get(profile["binding"])
            if not pattern or len(doc["canvas_blocks"])!=1 or doc["canvas_blocks"][0]["block_type"]!="PARAGRAPH":raise ValueError("Vinculación de inicio inválida")
            value=html.escape(doc["canvas_blocks"][0]["content_payload"]["text"])
            home,count=re.subn(pattern,lambda m:m[1]+value+m[3],home,flags=re.S)
            if count!=1:raise ValueError("La sección de inicio cambió; revisión manual necesaria")
            continue
        relative=safe_relative(profile["path"])
        original=entry.get("original")
        if original:
            source=original["original"]
            if hashlib.sha256(source.encode()).hexdigest()!=original["digest"]:raise ValueError("Fuente importada con huella inválida")
            if doc["frozen_template"]["allow_published_edit"]:raise ValueError("Una fuente importada original debe permanecer inmutable")
        else:source=article_source(doc,profile)
        target=destination/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.encode("utf-8"))
    (destination/"index.qmd").write_text(home,encoding="utf-8")
    return destination
