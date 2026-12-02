from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import json
import re
import secrets
import sqlite3
import time
import uuid
from threading import RLock


class _PgRow(dict):
    """Small sqlite3.Row-compatible mapping used by the PostgreSQL adapter."""
    def __init__(self, values):
        super().__init__(values)
        self._values = tuple(values.values())

    def __getitem__(self, key):
        return self._values[key] if isinstance(key, int) else super().__getitem__(key)


class _PgCursor:
    def __init__(self, cursor):
        self.cursor = cursor
        self.rowcount = cursor.rowcount

    def fetchone(self):
        row = self.cursor.fetchone()
        return _PgRow(row) if row is not None else None

    def fetchall(self):
        return [_PgRow(row) for row in self.cursor.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())


class _PgConnection:
    """Translate the repository's small SQLite SQL subset to PostgreSQL."""
    def __init__(self, connection, database_path):
        self.connection = connection
        self.database_path = str(database_path)

    def execute(self, sql, params=()):
        import re
        statement = sql.strip()
        if statement.upper() == "PRAGMA FOREIGN_KEYS=ON":
            return _PgCursor(self.connection.execute("SELECT 1 WHERE false"))
        table_info = re.fullmatch(r"PRAGMA\s+table_info\((\w+)\)", statement, re.I)
        if table_info:
            cursor = self.connection.execute(
                "SELECT (ordinal_position - 1)::int AS cid, column_name AS name "
                "FROM information_schema.columns WHERE table_schema=current_schema() AND table_name=%s "
                "ORDER BY ordinal_position", (table_info.group(1),))
            return _PgCursor(cursor)
        if statement.upper() == "PRAGMA DATABASE_LIST":
            return _PgCursor(self.connection.execute("SELECT 0 AS seq, 'main' AS name, %s AS file", (self.database_path,)))
        ignore = bool(re.match(r"INSERT\s+OR\s+IGNORE\s+INTO\s", statement, re.I))
        if ignore:
            statement = re.sub(r"^INSERT\s+OR\s+IGNORE\s+INTO\s", "INSERT INTO ", statement, flags=re.I)
            statement += " ON CONFLICT DO NOTHING"
        statement = statement.replace("?", "%s")
        try:
            return _PgCursor(self.connection.execute(statement, params))
        except Exception as error:
            try:
                import psycopg
                if isinstance(error, psycopg.IntegrityError):
                    raise sqlite3.IntegrityError(str(error)) from error
            except ImportError:
                pass
            raise

    def commit(self): self.connection.commit()
    def rollback(self): self.connection.rollback()
    def close(self): self.connection.close()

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


def merge_defaults(existing, defaults):
    if not isinstance(defaults, dict):
        return defaults if existing is None else existing
    current = existing if isinstance(existing, dict) else {}
    merged = dict(defaults)
    for key, value in current.items():
        merged[key] = merge_defaults(value, defaults[key]) if key in defaults else value
    return merged


def site_has_content_document(db, site_id):
    for row in db.execute("SELECT data FROM documents WHERE site_id=?", (site_id,)).fetchall():
        try:
            item = json.loads(row[0])
        except (TypeError, json.JSONDecodeError):
            continue
        if item.get("title", "").strip() and isinstance(item.get("canvas_blocks"), list) and item["canvas_blocks"]:
            return True
    return False


def markdown_from_document(item):
    import html
    parts = []
    for block in item.get("canvas_blocks") or []:
        props = (block.get("style_config") or {}).get("props") or {}
        editor_type = (block.get("style_config") or {}).get("editor_type", "")
        payload = block.get("content_payload") or {}
        text = str(props.get("text") or payload.get("text") or "")
        if not text and payload.get("html"):
            text = html.unescape(re.sub(r"<[^>]+>", " ", str(payload["html"]))).strip()
        if editor_type in {"h2", "h3"}:
            parts.append(f"{'##' if editor_type == 'h2' else '###'} {text}")
        elif editor_type == "code" or block.get("block_type") == "CODE":
            code = str(props.get("code") or payload.get("code") or text)
            parts.append(f"```{props.get('language') or payload.get('language') or ''}\n{code}\n```")
        elif editor_type == "divider":
            parts.append("---")
        elif editor_type == "image":
            for image in props.get("images") or []:
                if image.get("url"):
                    parts.append(f"![{image.get('alt', '')}]({image['url']})")
        elif text:
            parts.append(text)
    return "\n\n".join(parts)


class Database:
    def __init__(self, path: Path, admin_username="admin", admin_password="", database_url=""):
        self.path = Path(path)
        self.database_url = database_url or ""
        self.admin_username = admin_username
        self.admin_password = admin_password
        _DATABASES[self.database_url or str(self.path.resolve())] = self

    @contextmanager
    def transaction(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.database_url:
            import psycopg
            from psycopg.rows import dict_row
            connection = _PgConnection(psycopg.connect(self.database_url, row_factory=dict_row), self.path)
        else:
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
        resolved_path = self.database_url or str(self.path.resolve())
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
            if self.database_url:
                db.execute("SELECT pg_advisory_xact_lock(hashtext('trazo-studio-schema'))")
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
                "CREATE TABLE IF NOT EXISTS review_tasks(id TEXT PRIMARY KEY, document_id TEXT NOT NULL, revision TEXT NOT NULL, snapshot TEXT NOT NULL, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, error TEXT, lease REAL NOT NULL DEFAULT 0)",
            ]
            for statement in statements:
                db.execute(statement)
            admin_name = self.admin_username.strip()
            if (admin_name and len(admin_name) <= 100 and 12 <= len(self.admin_password) <= 256
                    and not db.execute("SELECT 1 FROM users WHERE username=?", (admin_name,)).fetchone()):
                from argon2 import PasswordHasher
                db.execute("INSERT INTO users VALUES(?,?,?,'admin')", (identifier(), admin_name, PasswordHasher().hash(self.admin_password)))
            seeded_sites = [("site-blog", "blog-personal", "Blog Personal", "DEV_BLOG", "#059669"), ("site-portafolio", "landing-profesional", "Landing Profesional", "LANDING_CV", "#7c3aed"), ("site-producto", "landing-producto", "Landing de Producto · Trazo Studio", "LANDING_PRODUCT", "#059669")]
            for site_id, slug, name, site_type, color in seeded_sites:
                db.execute("INSERT OR IGNORE INTO sites(id,slug,name,site_type,color,is_active,created_at) VALUES(?,?,?,?,?,1,?)", (site_id, slug, name, site_type, color, now()))
            db.execute("UPDATE sites SET name='Landing de Producto · Trazo Studio',color='#059669' WHERE id='site-producto'")
            db.execute("UPDATE sites SET color='#059669' WHERE id='site-blog'")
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
            has_blog_template = any(json.loads(row[0]).get("target_type") == "DEV_BLOG" for row in db.execute("SELECT data FROM templates WHERE site_id='site-blog'").fetchall())
            if not has_blog_template:
                make_blog_default = db.execute("SELECT 1 FROM templates WHERE site_id='site-blog' AND is_default=1 LIMIT 1").fetchone() is None
                template = {
                    "template_id": identifier(), "name": "Blog Personal",
                    "target_type": "DEV_BLOG", "is_default": make_blog_default, "allow_published_edit": True,
                    "metadata_contract": [{"field_key": "reading_time", "expected_type": "INT", "is_required": False}],
                    "layout_structure": {"blog": {"accentColor": "#059669", "fontFamily": "Inter", "density": "comfortable"}, "articleType": {"DEV_BLOG": {"maxWidth": "760px", "showAuthor": True}}, "canvas": {"blocks": {"paragraph": {"fontSize": "1rem"}, "h2": {"fontSize": "1.5rem"}}, "regions": ["header", "main_canvas", "footer"]}}, "created_at": now(),
                }
                template["site_id"] = "site-blog"
                db.execute("INSERT INTO templates VALUES(?,?,?,?,?)", (template["template_id"], template["name"], "site-blog", int(make_blog_default), json.dumps(template)))
            blog_template_row = db.execute("SELECT id,name,data FROM templates WHERE site_id='site-blog' ORDER BY is_default DESC,id").fetchall()
            blog_template_row = next((row for row in blog_template_row if json.loads(row["data"]).get("target_type") == "DEV_BLOG"), None)
            if blog_template_row:
                blog_template = json.loads(blog_template_row["data"])
                blog_template["allow_published_edit"] = True
                if db.execute("SELECT count(*) FROM templates WHERE site_id='site-blog' AND is_default=1").fetchone()[0] == 0:
                    blog_template["is_default"] = True
                    db.execute("UPDATE templates SET is_default=1 WHERE id=?", (blog_template_row["id"],))
                blog_template["layout_structure"] = merge_defaults(blog_template.get("layout_structure"), {
                    "blog": {"accentColor": "#059669", "fontFamily": "Inter", "density": "comfortable"},
                    "articleType": {"DEV_BLOG": {"maxWidth": "760px", "showAuthor": True}},
                    "canvas": {"blocks": {"paragraph": {"fontSize": "1rem"}, "h2": {"fontSize": "1.5rem"}}, "regions": ["header", "main_canvas", "footer"]},
                })
                blog_template["layout_structure"].setdefault("blog", {})["accentColor"] = "#059669"
                if blog_template.get("name") != "Blog Personal" and not db.execute("SELECT 1 FROM templates WHERE site_id='site-blog' AND name='Blog Personal' AND id!=?", (blog_template_row["id"],)).fetchone():
                    blog_template["name"] = "Blog Personal"
                db.execute("UPDATE templates SET name=?,data=? WHERE id=?", (blog_template["name"], json.dumps(blog_template, ensure_ascii=False), blog_template_row["id"]))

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
                    "title": "Trazo Studio",
                    "slug": "landing-producto",
                    "blocks": [
                        ("h2", "Trazo Studio"),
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
                        ("paragraph", "Centraliza tu contenido, crea una experiencia coherente y mide resultados desde Trazo Studio."),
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
                        "name": "Landing Profesional" if site_id == "site-portafolio" else "Landing de Producto",
                        "target_type": spec["content_type"],
                        "is_default": not has_default,
                        "allow_published_edit": True,
                        "metadata_contract": [{"field_key": "reading_time", "expected_type": "INT", "is_required": False}],
                        "layout_structure": {"blog": {"accentColor": "#7c3aed" if site_id == "site-portafolio" else "#059669", "fontFamily": "Inter", "density": "comfortable"}, "articleType": {spec["content_type"]: {"maxWidth": "1120px", "showAuthor": False}}, "canvas": {"blocks": {"paragraph": {"fontSize": "1rem"}, "h2": {"fontSize": "2rem"}, "h3": {"fontSize": "1.25rem"}}, "regions": ["header", "main_canvas", "footer"]}},
                        "created_at": now(),
                        "site_id": site_id,
                    }
                    db.execute("INSERT INTO templates VALUES(?,?,?,?,?)", (template["template_id"], template["name"], site_id, int(template["is_default"]), json.dumps(template, ensure_ascii=False)))
                base_name = "Landing Profesional" if site_id == "site-portafolio" else "Landing de Producto"
                template["layout_structure"] = merge_defaults(template.get("layout_structure"), {
                    "blog": {"accentColor": "#7c3aed" if site_id == "site-portafolio" else "#059669", "fontFamily": "Inter", "density": "comfortable"},
                    "articleType": {spec["content_type"]: {"maxWidth": "1120px", "showAuthor": False}},
                    "canvas": {"blocks": {"paragraph": {"fontSize": "1rem"}, "h2": {"fontSize": "2rem"}, "h3": {"fontSize": "1.25rem"}}, "regions": ["header", "main_canvas", "footer"]},
                })
                if template.get("name") != base_name and not db.execute("SELECT 1 FROM templates WHERE site_id=? AND name=? AND id!=?", (site_id, base_name, template["template_id"])).fetchone():
                    template["name"] = base_name
                if db.execute("SELECT count(*) FROM templates WHERE site_id=? AND is_default=1", (site_id,)).fetchone()[0] == 0:
                    template["is_default"] = True
                    db.execute("UPDATE templates SET is_default=1 WHERE id=?", (template["template_id"],))
                db.execute("UPDATE templates SET name=?,data=? WHERE id=?", (template["name"], json.dumps(template, ensure_ascii=False), template["template_id"]))
                # Landing pages are intentionally editable after publication.
                # Keep existing local/Vercel databases aligned with the policy.
                for row in db.execute("SELECT id,data FROM templates WHERE site_id=?", (site_id,)).fetchall():
                    existing_template = json.loads(row["data"])
                    if existing_template.get("target_type") == spec["content_type"] and not existing_template.get("allow_published_edit"):
                        existing_template["allow_published_edit"] = True
                        db.execute("UPDATE templates SET data=? WHERE id=?", (json.dumps(existing_template, ensure_ascii=False), row["id"]))
                        if row["id"] == template["template_id"]:
                            template["allow_published_edit"] = True
                for row in db.execute("SELECT id,data FROM documents WHERE site_id=? AND status='PUBLICADO'", (site_id,)).fetchall():
                    existing_document = json.loads(row["data"])
                    frozen = existing_document.get("frozen_template") or {}
                    if not frozen.get("allow_published_edit"):
                        frozen["allow_published_edit"] = True
                        existing_document["frozen_template"] = frozen
                        db.execute("UPDATE documents SET data=? WHERE id=?", (json.dumps(existing_document, ensure_ascii=False), row["id"]))
                if not site_has_content_document(db, site_id):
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
                    existing_seed = db.execute("SELECT id FROM documents WHERE site_id=? AND slug=?", (site_id, spec["slug"])).fetchone()
                    doc_id = existing_seed["id"] if existing_seed else identifier()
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
                    if existing_seed:
                        db.execute("UPDATE documents SET status=?,template_id=?,data=? WHERE id=?", (doc["status"], template["template_id"], json.dumps(doc, ensure_ascii=False), doc_id))
                    else:
                        db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?)", (doc_id, doc["slug"], site_id, doc["status"], template["template_id"], json.dumps(doc, ensure_ascii=False)))

            # Migrate product branding in persisted public-site data too.
            for row in db.execute("SELECT id,data FROM documents WHERE site_id='site-producto'").fetchall():
                serialized = row["data"]
                for old_name in ("InkStack CMS Studio", "InkStack CMS", "InkStack"):
                    serialized = serialized.replace(old_name, "Trazo Studio")
                product_document = json.loads(serialized)
                if product_document.get("slug") == "landing-producto" and product_document.get("title") in {"InkStack CMS Studio", "InkStack CMS", "InkStack"}:
                    product_document["title"] = "Trazo Studio"
                db.execute("UPDATE documents SET data=? WHERE id=?", (json.dumps(product_document, ensure_ascii=False), row["id"]))

            # A clean Vercel database also needs a real, editable blog document.
            if not site_has_content_document(db, "site-blog"):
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
                existing_seed = db.execute("SELECT id FROM documents WHERE site_id='site-blog' AND slug='desarrollo-con-proposito'").fetchone()
                doc_id = existing_seed["id"] if existing_seed else identifier()
                document = {
                    "document_id": doc_id, "site_id": "site-blog", "title": "Desarrollo con propósito",
                    "slug": "desarrollo-con-proposito", "content_type": "DEV_BLOG",
                    "template_id": blog_template["template_id"], "summary": blog_content[1][1],
                    "content_markdown": "\n\n".join((f"## {text}" if kind == "h2" else text) for kind, text in blog_content),
                    "metadata_values": {"excerpt": blog_content[1][1]},
                    "canvas_blocks": canvas_blocks, "status": "PUBLICADO", "frozen_template": {key: blog_template[key] for key in ["layout_structure", "metadata_contract", "allow_published_edit"]},
                    "latest_review": None, "updated_at": now(), "published_at": now(),
                }
                if existing_seed:
                    db.execute("UPDATE documents SET status='PUBLICADO',template_id=?,data=? WHERE id=?", (blog_template["template_id"], json.dumps(document, ensure_ascii=False), doc_id))
                else:
                    db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?)", (doc_id, document["slug"], "site-blog", "PUBLICADO", blog_template["template_id"], json.dumps(document, ensure_ascii=False)))

            # Repair older seed rows that were created before summary/markdown
            # were persisted, and keep the three public landing seeds editable.
            initial_slugs = {"desarrollo-con-proposito", "landing-profesional", "landing-producto"}
            for row in db.execute("SELECT id,slug,site_id,status,template_id,data FROM documents").fetchall():
                item = json.loads(row["data"])
                if item.get("title") and item.get("canvas_blocks"):
                    metadata = item.get("metadata_values") or {}
                    item.setdefault("summary", metadata.get("excerpt") or item["title"])
                    if not item.get("content_markdown"):
                        item["content_markdown"] = markdown_from_document(item)
                    if row["slug"] in initial_slugs and row["status"] in {"BORRADOR", "PUBLICADO"}:
                        template_row = db.execute("SELECT data FROM templates WHERE id=?", (row["template_id"],)).fetchone()
                        if template_row:
                            seed_template = json.loads(template_row["data"])
                            seed_template["allow_published_edit"] = True
                            if row["status"] == "BORRADOR":
                                item["status"] = "PUBLICADO"
                                item["published_at"] = item.get("published_at") or now()
                            item["frozen_template"] = {key: seed_template[key] for key in ["layout_structure", "metadata_contract", "allow_published_edit"]}
                    db.execute("UPDATE documents SET status=?,data=? WHERE id=?", (item.get("status", row["status"]), json.dumps(item, ensure_ascii=False), row["id"]))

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
    """Repair missing base rows on access, including warm serverless instances."""
    global _INITIALIZED_DB_PATH
    row = conn.execute("PRAGMA database_list").fetchone()
    path = str(Path(row[2]).resolve()) if row and row[2] else ""
    if not path:
        return
    with _INIT_LOCK:
        if path in _INITIALIZING_DB_PATHS:
            return
        try:
            site_ids = {row[0] for row in conn.execute("SELECT id FROM sites").fetchall()}
            required = {"site-blog", "site-portafolio", "site-producto"}
            template_types = set()
            for template_row in conn.execute("SELECT site_id,data FROM templates").fetchall():
                template_types.add((template_row["site_id"], json.loads(template_row["data"]).get("target_type")))
            document_sites = set()
            for document_row in conn.execute("SELECT site_id,data FROM documents").fetchall():
                document = json.loads(document_row["data"])
                if (document.get("title", "").strip() and document.get("summary") and document.get("content_markdown")
                        and isinstance(document.get("canvas_blocks"), list) and document["canvas_blocks"]):
                    document_sites.add(document_row["site_id"])
            from datetime import date, timedelta
            first_day = (date.today() - timedelta(days=6)).isoformat()
            metric_days = {(row[0], row[1]) for row in conn.execute("SELECT DISTINCT site_id,date FROM metric_snapshots WHERE date>=?", (first_day,)).fetchall()}
            expected_templates = {("site-blog", "DEV_BLOG"), ("site-portafolio", "LANDING_CV"), ("site-producto", "LANDING_PRODUCT")}
            database = _DATABASES.get(path) or Database(Path(path))
            has_admin = not database.admin_password or conn.execute("SELECT 1 FROM users WHERE username=?", (database.admin_username.strip(),)).fetchone() is not None
            complete = (required <= site_ids and expected_templates <= template_types and required <= document_sites
                        and len(metric_days & {(site_id, (date.today() - timedelta(days=offset)).isoformat()) for site_id in required for offset in range(7)}) == 21
                        and has_admin)
        except sqlite3.OperationalError:
            complete = False
            database = _DATABASES.get(path) or Database(Path(path))
        if complete and _INITIALIZED_DB_PATH == path:
            return
        database.initialize()
        _INITIALIZED_DB_PATH = path
