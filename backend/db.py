from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import json
import secrets
import sqlite3
import time
import uuid
from threading import RLock

_INITIALIZED_DB_PATH = None
_INITIALIZING_DB_PATHS = set()
_INIT_LOCK = RLock()
_DATABASES = {}


def identifier():
    if hasattr(uuid, "uuid7"):
        return str(uuid.uuid7())
    # UUIDv7 (RFC 9562): timestamp de 48 bits y 74 bits aleatorios.
    value = (int(time.time() * 1000) << 80) | (7 << 76)
    value |= secrets.randbits(12) << 64
    value |= (2 << 62) | secrets.randbits(62)
    return str(uuid.UUID(int=value))


def now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class Database:
    def __init__(self, path: Path, admin_username="admin", admin_password=""):
        self.path = Path(path)
        self.admin_username = admin_username
        self.admin_password = admin_password
        _DATABASES[str(self.path.resolve())] = self

    @contextmanager
    def transaction(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        ensure_initialized(connection)
        connection.execute("BEGIN IMMEDIATE")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self):
        global _INITIALIZED_DB_PATH
        resolved_path = str(self.path.resolve())
        with _INIT_LOCK:
            if resolved_path in _INITIALIZING_DB_PATHS:
                return
            _INITIALIZING_DB_PATHS.add(resolved_path)
        try:
            self._initialize_schema()
        except Exception:
            raise
        else:
            _INITIALIZED_DB_PATH = resolved_path
        finally:
            with _INIT_LOCK:
                _INITIALIZING_DB_PATHS.discard(resolved_path)

    def _initialize_schema(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            statements = [
                "CREATE TABLE IF NOT EXISTS schema_version(version INTEGER PRIMARY KEY)",
                "CREATE TABLE IF NOT EXISTS sites(id TEXT PRIMARY KEY, slug TEXT UNIQUE NOT NULL, name TEXT NOT NULL, site_type TEXT NOT NULL, domain TEXT, color TEXT, is_active INTEGER DEFAULT 1, created_at TEXT)",
                "CREATE TABLE IF NOT EXISTS metric_snapshots(id TEXT PRIMARY KEY, site_id TEXT NOT NULL, document_id TEXT, date TEXT NOT NULL, views INTEGER DEFAULT 0, unique_visitors INTEGER DEFAULT 0, avg_dwell_time_sec REAL DEFAULT 0, FOREIGN KEY(site_id) REFERENCES sites(id))",
                "CREATE INDEX IF NOT EXISTS metric_snapshots_site_date ON metric_snapshots(site_id,date)",
                "CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role='admin'))",
                "CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id TEXT REFERENCES users(id), csrf TEXT NOT NULL, expires REAL NOT NULL)",
                "CREATE TABLE IF NOT EXISTS login_attempts(key TEXT PRIMARY KEY, failures INTEGER NOT NULL, expires REAL NOT NULL)",
                "CREATE TABLE IF NOT EXISTS templates(id TEXT PRIMARY KEY, name TEXT NOT NULL, site_id TEXT NOT NULL, is_default INTEGER NOT NULL CHECK(is_default IN (0,1)), data TEXT NOT NULL, UNIQUE(site_id,name))",
                "CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY, slug TEXT NOT NULL, site_id TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('BORRADOR','EN_REVISION','PUBLICADO','ARCHIVADO')), template_id TEXT NOT NULL, data TEXT NOT NULL, UNIQUE(site_id,slug))",
                "CREATE TABLE IF NOT EXISTS idempotency(scope TEXT NOT NULL, key TEXT NOT NULL, digest TEXT NOT NULL, status INTEGER NOT NULL, response TEXT NOT NULL, expires REAL NOT NULL, PRIMARY KEY(scope,key))",
                "CREATE TABLE IF NOT EXISTS presentations(document_id TEXT PRIMARY KEY, path TEXT UNIQUE NOT NULL, data TEXT NOT NULL)",
                "CREATE TABLE IF NOT EXISTS imports(source TEXT PRIMARY KEY, document_id TEXT UNIQUE NOT NULL, digest TEXT NOT NULL, original TEXT NOT NULL, imported_at TEXT NOT NULL)",
                "CREATE TABLE IF NOT EXISTS builds(id TEXT PRIMARY KEY, digest TEXT UNIQUE NOT NULL, snapshot TEXT NOT NULL, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, lease REAL NOT NULL DEFAULT 0, error TEXT, artifact TEXT, created_at TEXT NOT NULL, finished_at TEXT)",
                "CREATE TABLE IF NOT EXISTS review_tasks(id TEXT PRIMARY KEY, document_id TEXT NOT NULL, revision TEXT NOT NULL, snapshot TEXT NOT NULL, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, error TEXT)",
            ]
            for statement in statements:
                db.execute(statement)
            admin_name = self.admin_username.strip()
            if (admin_name and len(admin_name) <= 100 and 12 <= len(self.admin_password) <= 256
                    and not db.execute("SELECT 1 FROM users WHERE username=?", (admin_name,)).fetchone()):
                from argon2 import PasswordHasher
                db.execute("INSERT INTO users VALUES(?,?,?,'admin')", (identifier(), admin_name, PasswordHasher().hash(self.admin_password)))
            seeded_sites = [("site-blog", "blog-personal", "Blog Personal", "DEV_BLOG", "#2563eb"), ("site-portafolio", "landing-profesional", "Landing Profesional", "LANDING_CV", "#7c3aed"), ("site-producto", "landing-producto", "Landing de Producto", "LANDING_PRODUCT", "#059669")]
            if not db.execute("SELECT 1 FROM sites LIMIT 1").fetchone():
                for site_id, slug, name, site_type, color in seeded_sites:
                    db.execute("INSERT INTO sites(id,slug,name,site_type,color,is_active,created_at) VALUES(?,?,?,?,?,1,?)", (site_id, slug, name, site_type, color, now()))
            if "site_id" not in [r[1] for r in db.execute("PRAGMA table_info(templates)")]:
                db.execute("DROP INDEX IF EXISTS one_default")
                db.execute("ALTER TABLE templates RENAME TO templates_legacy")
                db.execute("CREATE TABLE templates(id TEXT PRIMARY KEY, name TEXT NOT NULL, site_id TEXT NOT NULL, is_default INTEGER NOT NULL CHECK(is_default IN (0,1)), data TEXT NOT NULL, UNIQUE(site_id,name))")
                for row in db.execute("SELECT * FROM templates_legacy").fetchall():
                    data = json.loads(row["data"]); data["site_id"] = "site-blog"
                    db.execute("INSERT INTO templates VALUES(?,?,?,?,?)", (row["id"], row["name"], "site-blog", row["is_default"], json.dumps(data)))
                db.execute("DROP TABLE templates_legacy")
            if "site_id" not in [r[1] for r in db.execute("PRAGMA table_info(documents)")]:
                db.execute("ALTER TABLE documents RENAME TO documents_legacy")
                db.execute("CREATE TABLE documents(id TEXT PRIMARY KEY, slug TEXT NOT NULL, site_id TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('BORRADOR','EN_REVISION','PUBLICADO','ARCHIVADO')), template_id TEXT NOT NULL, data TEXT NOT NULL, UNIQUE(site_id,slug))")
                for row in db.execute("SELECT * FROM documents_legacy").fetchall():
                    data = json.loads(row["data"]); data["site_id"] = "site-blog"
                    db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?)", (row["id"], row["slug"], "site-blog", row["status"], row["template_id"], json.dumps(data)))
                db.execute("DROP TABLE documents_legacy")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_default_per_site ON templates(site_id) WHERE is_default=1")
            db.execute("CREATE INDEX IF NOT EXISTS documents_site_id ON documents(site_id)")
            db.execute("CREATE INDEX IF NOT EXISTS templates_site_id ON templates(site_id)")
            for table in ("templates", "documents"):
                for row in db.execute(f"SELECT id,data FROM {table}").fetchall():
                    data = json.loads(row["data"])
                    if "site_id" not in data:
                        data["site_id"] = "site-blog"
                        db.execute(f"UPDATE {table} SET data=? WHERE id=?", (json.dumps(data), row["id"]))
            if not db.execute("SELECT 1 FROM metric_snapshots LIMIT 1").fetchone():
                from datetime import date, timedelta
                for position, site in enumerate(db.execute("SELECT id FROM sites WHERE is_active=1 ORDER BY id").fetchall()):
                    documents = db.execute("SELECT id FROM documents WHERE site_id=? ORDER BY id", (site["id"],)).fetchall()
                    for day in range(7):
                        stamp = (date.today() - timedelta(days=6-day)).isoformat()
                        views = 420 + position * 170 + day * 37
                        if documents:
                            per_document = max(1, views // len(documents))
                            for doc_index, document in enumerate(documents):
                                doc_views = per_document + (views % len(documents) if doc_index == 0 else 0)
                                db.execute("INSERT INTO metric_snapshots VALUES(?,?,?,?,?,?,?)", (identifier(), site["id"], document["id"], stamp, doc_views, int(doc_views * .72), 210.0 + position * 35 + day * 2))
                        else:
                            db.execute("INSERT INTO metric_snapshots VALUES(?,?,?,?,?,?,?)", (identifier(), site["id"], None, stamp, views, int(views * .72), 210.0 + position * 35 + day * 2))
            if "lease" not in [r[1] for r in db.execute("PRAGMA table_info(review_tasks)")]:
                db.execute("ALTER TABLE review_tasks ADD COLUMN lease REAL NOT NULL DEFAULT 0")
            versions = [r[0] for r in db.execute("SELECT version FROM schema_version")]
            if versions and versions not in ([1], [2]):
                raise RuntimeError("Versión de base de datos no compatible; no se efectuó ninguna migración.")
            if versions == [1]:
                db.execute("DELETE FROM schema_version")
            db.execute("INSERT OR IGNORE INTO schema_version VALUES(2)")
            if not db.execute("SELECT 1 FROM templates LIMIT 1").fetchone():
                template = {
                    "template_id": identifier(), "name": "Plantilla inicial del CMS",
                    "target_type": "DEV_BLOG", "is_default": True, "allow_published_edit": True,
                    "metadata_contract": [{"field_key": "reading_time", "expected_type": "INT", "is_required": False}],
                    "layout_structure": {"blog": {"accentColor": "#2563eb", "fontFamily": "Inter", "density": "comfortable"}, "articleType": {"DEV_BLOG": {"maxWidth": "760px", "showAuthor": True}}, "canvas": {"blocks": {"paragraph": {"fontSize": "1rem"}, "h2": {"fontSize": "1.5rem"}}, "regions": ["header", "main_canvas", "footer"]}}, "created_at": now(),
                }
                template["site_id"] = "site-blog"
                db.execute("INSERT INTO templates VALUES(?,?,?,?,?)", (template["template_id"], template["name"], "site-blog", 1, json.dumps(template)))
            if db.execute("SELECT count(*) FROM templates WHERE site_id='site-blog' AND is_default=1").fetchone()[0] != 1:
                raise RuntimeError("Se requiere exactamente una plantilla predeterminada. Revise la base de datos.")

            landing_specs = {
                "site-portafolio": {
                    "content_type": "LANDING_CV",
                    "title": "Portafolio de Alessandra Beltr\u00e1n",
                    "slug": "landing-profesional",
                    "blocks": [
                        ("h2", "Alessandra.dev"),
                        ("paragraph", "Desarrolladora de Aplicaciones Web y Moviles. Diseno y construyo productos digitales con arquitectura full-stack, interfaces accesibles y bases de datos relacionales."),
                        ("h2", "Proyectos destacados"),
                        ("h3", "Sistema de Bases de Datos Relacionales"),
                        ("paragraph", "Modelado relacional, normalizacion, indices y optimizacion de consultas para datos consistentes y aplicaciones escalables."),
                        ("h3", "Diseno de Interfaces y UX"),
                        ("paragraph", "Interfaces responsivas y accesibles, flujos claros y sistemas de diseno con componentes reutilizables."),
                        ("h3", "Arquitectura Web Full-Stack"),
                        ("paragraph", "Aplicaciones web completas con React, TypeScript, Python, FastAPI y APIs REST."),
                        ("h2", "Stack tecnologico"),
                        ("paragraph", "HTML, CSS, JavaScript, TypeScript, React, React Native, Python, FastAPI, Node.js, PostgreSQL, SQLite, Git, Docker y Figma."),
                        ("h2", "Contacto"),
                        ("paragraph", "Email: hola@alessandra.dev | GitHub: github.com/Alekiwuichip23 | LinkedIn: perfil profesional de Alessandra Beltr\u00e1n."),
                    ],
                },
                "site-producto": {
                    "content_type": "LANDING_PRODUCT",
                    "title": "InkStack CMS Studio",
                    "slug": "landing-producto",
                    "blocks": [
                        ("h2", "InkStack CMS Studio"),
                        ("paragraph", "Administra blogs, portafolios y sitios de producto desde un solo panel visual multi-sitio."),
                        ("h2", "Caracteristicas"),
                        ("h3", "Gestion Multi-Sitio"),
                        ("paragraph", "Administra el Blog Personal, la Landing Profesional y la Landing de Producto desde un selector unificado."),
                        ("h3", "Editor Visual por Bloques"),
                        ("paragraph", "Crea y edita contenido con bloques reutilizables y vista previa responsiva."),
                        ("h3", "Plantillas en Cascada"),
                        ("paragraph", "Personaliza colores, tipografias, densidad y estilos de bloque por sitio."),
                        ("h3", "Analitica Integrada"),
                        ("paragraph", "Consulta visitas, visitantes unicos, retencion y rendimiento de documentos."),
                        ("h2", "Flujo de publicacion"),
                        ("paragraph", "1. Conecta el sitio. 2. Personaliza la plantilla. 3. Revisa y publica los cambios."),
                        ("h2", "Planes Starter y Pro"),
                        ("paragraph", "Starter incluye hasta tres sitios, editor de bloques y analitica basica. Pro agrega sitios ilimitados, plantillas avanzadas y exportacion CSV."),
                        ("h2", "Empieza a publicar"),
                        ("paragraph", "Centraliza tu contenido, crea una experiencia coherente y mide resultados desde InkStack CMS Studio."),
                    ],
                },
            }
            for site_id, spec in landing_specs.items():
                site_templates = [json.loads(row[0]) for row in db.execute("SELECT data FROM templates WHERE site_id=? ORDER BY is_default DESC,id", (site_id,)).fetchall()]
                template = next((item for item in site_templates if item.get("target_type") == spec["content_type"]), None)
                if template is None:
                    has_default = any(item.get("is_default") for item in site_templates)
                    template = {
                        "template_id": identifier(),
                        "name": "Plantilla base " + ("Landing Profesional" if site_id == "site-portafolio" else "Landing de Producto"),
                        "target_type": spec["content_type"],
                        "is_default": not has_default,
                        "allow_published_edit": True,
                        "metadata_contract": [{"field_key": "reading_time", "expected_type": "INT", "is_required": False}],
                        "layout_structure": {"blog": {"accentColor": "#7c3aed" if site_id == "site-portafolio" else "#059669", "fontFamily": "Inter", "density": "comfortable"}, "articleType": {spec["content_type"]: {"maxWidth": "1120px", "showAuthor": False}}, "canvas": {"blocks": {"paragraph": {"fontSize": "1rem"}, "h2": {"fontSize": "2rem"}, "h3": {"fontSize": "1.25rem"}}, "regions": ["header", "main_canvas", "footer"]}},
                        "created_at": now(),
                        "site_id": site_id,
                    }
                    db.execute("INSERT INTO templates VALUES(?,?,?,?,?)", (template["template_id"], template["name"], site_id, int(template["is_default"]), json.dumps(template, ensure_ascii=False)))
                # Landing pages are intentionally editable after publication.
                # Keep existing local/Vercel databases aligned with the policy.
                for row in db.execute("SELECT id,data FROM templates WHERE site_id=?", (site_id,)).fetchall():
                    existing_template = json.loads(row["data"])
                    if existing_template.get("target_type") == spec["content_type"] and not existing_template.get("allow_published_edit"):
                        existing_template["allow_published_edit"] = True
                        db.execute("UPDATE templates SET data=? WHERE id=?", (json.dumps(existing_template, ensure_ascii=False), row["id"]))
                for row in db.execute("SELECT id,data FROM documents WHERE site_id=? AND status='PUBLICADO'", (site_id,)).fetchall():
                    existing_document = json.loads(row["data"])
                    frozen = existing_document.get("frozen_template") or {}
                    if not frozen.get("allow_published_edit"):
                        frozen["allow_published_edit"] = True
                        existing_document["frozen_template"] = frozen
                        db.execute("UPDATE documents SET data=? WHERE id=?", (json.dumps(existing_document, ensure_ascii=False), row["id"]))
                if not db.execute("SELECT 1 FROM documents WHERE site_id=? LIMIT 1", (site_id,)).fetchone():
                    canvas_blocks = []
                    for index, (editor_type, text) in enumerate(spec["blocks"], start=1):
                        block_id = identifier()
                        if editor_type == "paragraph":
                            block_type = "PARAGRAPH"
                            payload = {"text": text}
                        else:
                            import html
                            block_type = "RICH_TEXT"
                            payload = {"html": f"<{editor_type}>{html.escape(text)}</{editor_type}>"}
                        canvas_blocks.append({
                            "block_id": block_id,
                            "block_type": block_type,
                            "order_index": index,
                            "content_payload": payload,
                            "style_config": {"editor_type": editor_type, "id": f"landing-{index}", "props": {"text": text}},
                        })
                    doc_id = identifier()
                    doc = {
                        "document_id": doc_id,
                        "site_id": site_id,
                        "title": spec["title"],
                        "slug": spec["slug"],
                        "content_type": spec["content_type"],
                        "template_id": template["template_id"],
                        "summary": "Contenido inicial editable de la landing.",
                        "content_markdown": "\n\n".join((f"## {text}" if kind == "h2" else f"### {text}" if kind == "h3" else text) for kind, text in spec["blocks"]),
                        "metadata_values": {"excerpt": "Contenido inicial editable de la landing."},
                        "canvas_blocks": canvas_blocks,
                        "status": "PUBLICADO",
                        "frozen_template": {key: template[key] for key in ["layout_structure", "metadata_contract", "allow_published_edit"]},
                        "latest_review": None,
                        "updated_at": now(),
                        "published_at": now(),
                    }
                    db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?)", (doc_id, doc["slug"], site_id, doc["status"], template["template_id"], json.dumps(doc, ensure_ascii=False)))

            # A clean Vercel database also needs a real, editable blog document.
            if not db.execute("SELECT 1 FROM documents WHERE site_id='site-blog' LIMIT 1").fetchone():
                blog_templates = [json.loads(row[0]) for row in db.execute("SELECT data FROM templates WHERE site_id='site-blog'",).fetchall()]
                blog_template = next((item for item in blog_templates if item.get("target_type") == "DEV_BLOG"), None)
                if blog_template is None:
                    raise RuntimeError("No hay una plantilla DEV_BLOG disponible para sembrar el documento inicial.")
                blog_content = [
                    ("h2", "Desarrollo con propósito"),
                    ("paragraph", "Notas sobre desarrollo web, aplicaciones móviles y construcción de productos digitales."),
                    ("h2", "Ideas y proyectos"),
                    ("paragraph", "Este espacio reúne artículos técnicos, aprendizajes y proyectos de Alessandra Beltrán."),
                ]
                canvas_blocks = []
                import html
                for index, (editor_type, text) in enumerate(blog_content, start=1):
                    block_id = identifier()
                    if editor_type == "paragraph":
                        block_type, payload = "PARAGRAPH", {"text": text}
                    else:
                        block_type, payload = "RICH_TEXT", {"html": f"<{editor_type}>{html.escape(text)}</{editor_type}>"}
                    canvas_blocks.append({
                        "block_id": block_id, "block_type": block_type, "order_index": index,
                        "content_payload": payload,
                        "style_config": {"editor_type": editor_type, "id": f"blog-{index}", "props": {"text": text}},
                    })
                doc_id = identifier()
                document = {
                    "document_id": doc_id, "site_id": "site-blog", "title": "Desarrollo con propósito",
                    "slug": "desarrollo-con-proposito", "content_type": "DEV_BLOG",
                    "template_id": blog_template["template_id"], "summary": blog_content[1][1],
                    "content_markdown": "\n\n".join((f"## {text}" if kind == "h2" else text) for kind, text in blog_content),
                    "metadata_values": {"excerpt": blog_content[1][1]},
                    "canvas_blocks": canvas_blocks, "status": "PUBLICADO", "frozen_template": {key: blog_template[key] for key in ["layout_structure", "metadata_contract", "allow_published_edit"]},
                    "latest_review": None, "updated_at": now(), "published_at": now(),
                }
                db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?)", (doc_id, document["slug"], "site-blog", "PUBLICADO", blog_template["template_id"], json.dumps(document, ensure_ascii=False)))

            # Ensure every site has one metric snapshot per day and associate
            # seed snapshots with its editable published document.
            from datetime import date, timedelta
            for position, site in enumerate(db.execute("SELECT id FROM sites WHERE is_active=1 ORDER BY id").fetchall()):
                document = db.execute("SELECT id FROM documents WHERE site_id=? AND status='PUBLICADO' ORDER BY id LIMIT 1", (site["id"],)).fetchone()
                for day in range(7):
                    stamp = (date.today() - timedelta(days=6-day)).isoformat()
                    existing = db.execute("SELECT id FROM metric_snapshots WHERE site_id=? AND date=? LIMIT 1", (site["id"], stamp)).fetchone()
                    if existing:
                        if document:
                            db.execute("UPDATE metric_snapshots SET document_id=COALESCE(document_id,?) WHERE site_id=? AND date=?", (document["id"], site["id"], stamp))
                    else:
                        views = 420 + position * 170 + day * 37
                        db.execute("INSERT INTO metric_snapshots VALUES(?,?,?,?,?,?,?)", (identifier(), site["id"], document["id"] if document else None, stamp, views, int(views * .72), 210.0 + position * 35 + day * 2))


def ensure_initialized(conn):
    """Lazily make a database ready before any service transaction uses it."""
    global _INITIALIZED_DB_PATH
    row = conn.execute("PRAGMA database_list").fetchone()
    path = str(Path(row[2]).resolve()) if row and row[2] else ""
    if not path:  # SQLite :memory: databases are isolated per connection.
        return
    with _INIT_LOCK:
        if path in _INITIALIZING_DB_PATHS:
            return
        try:
            sites_count = conn.execute("SELECT COUNT(*) FROM sites").fetchone()[0]
        except sqlite3.OperationalError:
            sites_count = 0
        if sites_count >= 3 and _INITIALIZED_DB_PATH == path:
            return
        database = _DATABASES.get(path) or Database(Path(path))
        database.initialize()
        _INITIALIZED_DB_PATH = path
