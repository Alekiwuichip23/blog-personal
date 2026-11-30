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
    body+='\n<a class="back-to-blog" href="../../blog/index.qmd">← Volver al blog</a>'
    # A fence longer than any run in editorial text cannot be closed by that text.
    fence="`"*(max([len(m[0]) for m in re.finditer(r"`+",body)]+[2])+1)
    return header+fence+"{=html}\n"+body+"\n"+fence+"\n"


LANDING_SITES = {"site-portafolio": "portafolio", "site-producto": "producto"}


def landing_card(entry, folder, destination=None, media_root=None, root=ROOT):
    doc, profile = entry["document"], entry["presentation"]
    body = render_blocks(doc["canvas_blocks"])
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
                file = (root / resource.lstrip("/")).resolve()
                if not file.is_relative_to((root / "assets/images").resolve()) or not file.is_file():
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
    return (f'<article class="cms-managed-project cms-update"><h3>{html.escape(doc["title"])}</h3>'
            f'{cover}<div class="cms-copy">{body}</div></article>')


def inject_landing_content(source, site_id, cards):
    marker = f'<div data-cms-managed-content="{site_id}"></div>'
    start = f'<!--CMS-MANAGED-START:{site_id}-->'
    end = f'<!--CMS-MANAGED-END:{site_id}-->'
    managed = start + marker + "".join(cards) + end
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    if pattern.search(source):
        return pattern.sub(lambda _: managed, source, count=1)
    if source.count(marker) != 1:
        raise ValueError(f"No se encontró el punto de contenido CMS para {site_id}")
    return source.replace(marker, managed, 1)


def render_landing_page(database, site_id, source, media_root=None, root=ROOT, destination=None):
    if site_id not in LANDING_SITES:
        raise ValueError("Sitio de landing no permitido")
    from .publishing import presentation
    with database.transaction() as db:
        rows = db.execute("SELECT data FROM documents WHERE site_id=? AND status='PUBLICADO' ORDER BY id", (site_id,)).fetchall()
        entries = []
        for row in rows:
            doc = json.loads(row["data"])
            entries.append({"document": doc, "presentation": presentation(db, doc)})
    cards = [landing_card(entry, LANDING_SITES[site_id], destination=destination, media_root=media_root, root=root) for entry in entries if entry["document"].get("frozen_template")]
    return inject_landing_content(source, site_id, cards)


def sync_landing_files(database, site_id=None, root=ROOT, media_root=None):
    """Actualiza solo las copias públicas de las landings en entornos locales."""
    sites = [site_id] if site_id else list(LANDING_SITES)
    for current_site in sites:
        folder = LANDING_SITES.get(current_site)
        if not folder:
            continue
        source = (root / folder / "index.html").read_text(encoding="utf-8")
        rendered = render_landing_page(database, current_site, source, media_root, root, destination=root / "docs")
        target = root / "docs" / folder / "index.html"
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
    files=[root/"index.qmd",root/"blog/index.qmd",root/"styles.scss",root/".nojekyll"]
    for folder in ["assets","templates","proyectos","posts", "portafolio", "producto"]:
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
    config["project"].setdefault("resources", []).extend(["media/**", "portafolio/**", "producto/**"])
    config["execute"]={"enabled":False}
    (destination/"_quarto.yml").write_text(yaml.safe_dump(config,allow_unicode=True,sort_keys=False),encoding="utf-8")
    home=(destination/"index.qmd").read_text(encoding="utf-8")
    landing_entries = {site: [] for site in LANDING_SITES}
    for entry in snapshot["entries"]:
        doc = entry["document"]
        site = doc.get("site_id")
        if site in landing_entries and doc["status"] == "PUBLICADO" and doc.get("frozen_template"):
            landing_entries[site].append(landing_card(entry, LANDING_SITES[site], destination, media_root, root))
    for site, folder in LANDING_SITES.items():
        page = destination / folder / "index.html"
        source = page.read_text(encoding="utf-8")
        marker = f'<div data-cms-managed-content="{site}"></div>'
        if source.count(marker) != 1:
            raise ValueError(f"No se encontró el punto de contenido CMS en {folder}/index.html")
        page.write_text(inject_landing_content(source, site, landing_entries[site]), encoding="utf-8")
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
