"""Exportación allowlist. El contenido editorial nuevo solo produce HTML escapado."""
import hashlib
import html
import json
from pathlib import Path, PurePosixPath
import re
import shutil

import yaml

from .config import ROOT
from .rich_content import Images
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
        elif kind=="RICH_TEXT":
            from .rich_content import sanitize
            fragments.append(sanitize(payload["html"]))
        elif kind=="CODE":
            language=re.sub(r"[^a-zA-Z0-9_+-]","",str(payload.get("language","")))
            fragments.append('<pre><code class="language-'+language+'">'+html.escape(str(payload.get("code","")))+"</code></pre>")
        else:raise ValueError("Bloque no exportable")
    return "\n".join(fragments)


def article_source(doc, profile):
    from .categories import normalize
    profile = {**profile, 'categories': normalize(profile.get('categories', []))}
    # JSON strings are also valid YAML. No editorial value can inject YAML keys.
    values={"title":html.escape(doc["title"]),"author":html.escape(profile["author"]),"date":profile["date"],"description":html.escape(profile["description"]),"categories":[html.escape(c) for c in profile["categories"]],"date-format":"D [de] MMMM [de] YYYY"}
    if profile.get("image"):
        values.update(image=profile["image"],**{"image-alt":html.escape(profile.get("image_alt",""))})
    header="---\n"+"\n".join(f"{key}: {json.dumps(value,ensure_ascii=False)}" for key,value in values.items())+"\n---\n\n"
    body=render_blocks(doc["canvas_blocks"])
    if profile.get("image") and profile["image"] not in Images(body).paths:body=f'<img class="article-cover" src="{html.escape(profile["image"],quote=True)}" alt="{html.escape(profile.get("image_alt",""),quote=True)}">\n'+body
    body+='\n<a class="back-to-blog" href="../../content/blog/index.html">← Volver al blog</a>'
    # A fence longer than any run in editorial text cannot be closed by that text.
    fence="`"*(max([len(m[0]) for m in re.finditer(r"`+",body)]+[2])+1)
    return header+fence+"{=html}\n"+body+"\n"+fence+"\n"


LANDING_SITES = {"site-portafolio": "portafolio", "site-producto": "producto"}


def landing_card(entry, folder, destination=None, media_root=None, root=ROOT, visible_headings=()):
    doc, profile = entry["document"], entry["presentation"]
    title = doc["title"].strip()
    normalized_headings = {re.sub(r"\s+", " ", html.unescape(value)).strip().casefold() for value in visible_headings}
    body_fragments = []
    for block in doc["canvas_blocks"]:
        payload = block.get("content_payload") or {}
        text = payload.get("text", "")
        if not text and payload.get("html"):
            text = re.sub(r"<[^>]+>", " ", html.unescape(str(payload["html"])))
        if block["block_type"] == "HEADING" or block["block_type"] == "RICH_TEXT":
            plain_heading = re.sub(r"\s+", " ", str(text)).strip().casefold()
            if plain_heading in normalized_headings or plain_heading == title.casefold():
                continue
        if block["block_type"] == "PARAGRAPH":
            lines = [line.strip() for line in str(text).splitlines() if line.strip()]
            unordered = [re.match(r"^[-*+]\s+(.+)$", line) for line in lines]
            ordered = [re.match(r"^\d+[.)]\s+(.+)$", line) for line in lines]
            if lines and all(unordered):
                body_fragments.append("<ul>" + "".join(f"<li>{html.escape(match.group(1))}</li>" for match in unordered) + "</ul>")
                continue
            if lines and all(ordered):
                body_fragments.append("<ol>" + "".join(f"<li>{html.escape(match.group(1))}</li>" for match in ordered) + "</ol>")
                continue
        body_fragments.append(render_blocks([block]))
    body = "\n".join(body_fragments)
    image = profile.get("image", "")
    resources = Images(body).paths | ({image} if image else set())
    if destination is not None:
        from .media import media_file
        for resource in resources:
            if resource.startswith("/media/"):
                file = media_file(media_root or root / "var/uploads", resource.removeprefix("/media/"))
                target = destination / folder / "media" / file.name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file, target)
            elif resource.startswith("/assets/images/"):
                file = (root / "content/recursos" / resource.removeprefix("/assets/")).resolve()
                if not file.is_relative_to((root / "content/recursos/images").resolve()) or not file.is_file():
                    raise ValueError("Imagen de landing no permitida")
                target = destination / folder / "assets" / "images" / file.name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file, target)
        body = body.replace('src="/media/', 'src="media/').replace('src="/assets/images/', 'src="assets/images/')
    else:
        body = body.replace('src="/media/', 'src="/published-media/')
    cover = ""
    if image:
        src = image if destination is None else image.removeprefix("/")
        if destination is None and src.startswith("/media/"):
            src = src.replace("/media/", "/published-media/", 1)
        if src.startswith(("media/", "assets/images/", "/media/", "/assets/images/", "/published-media/")):
            cover = f'<img src="{html.escape(src, quote=True)}" alt="{html.escape(profile.get("image_alt", ""), quote=True)}">'
    heading = "" if title.casefold() in normalized_headings else f'<h2>{html.escape(title)}</h2>'
    return (f'<article class="cms-managed-project cms-update">{heading}'
            f'{cover}<div class="cms-copy">{body}</div></article>')



def render_landing_page(database, site_id, source, media_root=None, root=ROOT, destination=None):
    if site_id not in LANDING_SITES:
        raise ValueError("Sitio de landing no permitido")
    # Public landing pages stay static; CMS cards are not appended.
    source = re.sub(
        re.escape(f'<!--CMS-MANAGED-START:{site_id}-->')
        + r".*?"
        + re.escape(f'<!--CMS-MANAGED-END:{site_id}-->'),
        "",
        source,
        flags=re.S,
    )
    source = source.replace(f'<div data-cms-managed-content="{site_id}"></div>', "")
    source = re.sub(
        r'<section class="cms-published-content"\b[^>]*>.*?</section>',
        "",
        source,
        flags=re.S | re.I,
    )
    return source

def sync_landing_files(database, site_id=None, root=ROOT, media_root=None):
    """Actualiza solo las copias públicas de las landings en entornos locales."""
    sites = [site_id] if site_id else list(LANDING_SITES)
    for current_site in sites:
        folder = LANDING_SITES.get(current_site)
        if not folder:
            continue
        source = (root / "sites" / folder / "index.html").read_text(encoding="utf-8")
        rendered = render_landing_page(database, current_site, source, media_root, root, destination=root / "docs")
        target = root / "docs" / "sites" / folder / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(rendered, encoding="utf-8")


def export(snapshot, destination, root=ROOT, media_root=None):
    destination=Path(destination).resolve()
    if destination.exists():raise ValueError("La exportación requiere un directorio nuevo; no se sobrescribe ningún proyecto")
    if destination==root.resolve() or destination.is_relative_to((root/"docs").resolve()) or destination.is_relative_to((root/"_site").resolve()):raise ValueError("Destino público original prohibido")
    destination.mkdir(parents=True)
    from .rich_content import Images
    from .media import media_file
    for entry in snapshot["entries"]:
        paths = Images(render_blocks(entry["document"]["canvas_blocks"])).paths | {entry["presentation"].get("image", "")}
        for resource in paths:
            if resource.startswith("/media/"):
                file = media_file(media_root or root / "var/uploads", resource.removeprefix("/media/"))
                target = destination / "media" / file.name
                target.parent.mkdir(exist_ok=True)
                shutil.copyfile(file, target)
    managed=set(snapshot["managed_paths"])
    files=[root/"index.qmd",root/"content/blog/index.qmd",root/"styles.scss",root/".nojekyll"]
    for folder in ["content/recursos","content/plantillas","content/proyectos","content/posts", "sites/portafolio", "sites/producto"]:
        files.extend(p for p in (root/folder).rglob("*") if p.is_file())
    for file in files:
        relative=file.relative_to(root).as_posix()
        if relative in managed:continue
        if file.is_symlink() or not file.resolve().is_relative_to(root.resolve()):raise ValueError("Recurso público con enlace fuera del proyecto")
        if file.suffix.lower() in {".py",".pdf",".db",".sqlite",".sqlite3"} or file.name.startswith(".env"):raise ValueError("Archivo privado en recursos públicos")
        if file.is_file():
            target=destination/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(file,target)
    resources=destination/"content/recursos"
    if resources.is_dir():
        shutil.copytree(resources,destination/"assets",dirs_exist_ok=True)
    config=yaml.safe_load((root/"_quarto.yml").read_text(encoding="utf-8"))
    config["project"]["output-dir"]="_site"
    config["project"]["render"].append("paginas/**/*.qmd")
    config["project"].setdefault("resources", []).extend(["media/**", "sites/portafolio/**", "sites/producto/**"])
    config["execute"]={"enabled":False}
    (destination/"_quarto.yml").write_text(yaml.safe_dump(config,allow_unicode=True,sort_keys=False),encoding="utf-8")
    home=(destination/"index.qmd").read_text(encoding="utf-8")
    for entry in snapshot["entries"]:
        doc,profile=entry["document"],entry["presentation"]
        if doc["status"]!="PUBLICADO" or not doc.get("frozen_template"):raise ValueError("La instantánea contiene un documento no publicable")
        if doc.get("site_id") in LANDING_SITES:
            continue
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
        else:
            source=article_source(doc,profile)
            source=re.sub(r'(src=")/(media|assets)/', r'\g<1>../../\2/', source)
            source=source.replace('image: "/media/', 'image: "../../media/').replace('image: "/assets/', 'image: "../../assets/')
        target=destination/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.encode("utf-8"))
    (destination/"index.qmd").write_text(home,encoding="utf-8")
    return destination
