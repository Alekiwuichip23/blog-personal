from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import json
import secrets
import sqlite3
import time
import uuid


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
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def transaction(self):
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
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
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            statements = [
                "CREATE TABLE IF NOT EXISTS schema_version(version INTEGER PRIMARY KEY)",
                "CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role='admin'))",
                "CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id TEXT REFERENCES users(id), csrf TEXT NOT NULL, expires REAL NOT NULL)",
                "CREATE TABLE IF NOT EXISTS login_attempts(key TEXT PRIMARY KEY, failures INTEGER NOT NULL, expires REAL NOT NULL)",
                "CREATE TABLE IF NOT EXISTS templates(id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, is_default INTEGER NOT NULL CHECK(is_default IN (0,1)), data TEXT NOT NULL)",
                "CREATE UNIQUE INDEX IF NOT EXISTS one_default ON templates(is_default) WHERE is_default=1",
                "CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY, slug TEXT UNIQUE NOT NULL, status TEXT NOT NULL CHECK(status IN ('BORRADOR','EN_REVISION','PUBLICADO','ARCHIVADO')), template_id TEXT NOT NULL, data TEXT NOT NULL)",
                "CREATE TABLE IF NOT EXISTS idempotency(scope TEXT NOT NULL, key TEXT NOT NULL, digest TEXT NOT NULL, status INTEGER NOT NULL, response TEXT NOT NULL, expires REAL NOT NULL, PRIMARY KEY(scope,key))",
                "CREATE TABLE IF NOT EXISTS presentations(document_id TEXT PRIMARY KEY, path TEXT UNIQUE NOT NULL, data TEXT NOT NULL)",
                "CREATE TABLE IF NOT EXISTS imports(source TEXT PRIMARY KEY, document_id TEXT UNIQUE NOT NULL, digest TEXT NOT NULL, original TEXT NOT NULL, imported_at TEXT NOT NULL)",
                "CREATE TABLE IF NOT EXISTS builds(id TEXT PRIMARY KEY, digest TEXT UNIQUE NOT NULL, snapshot TEXT NOT NULL, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, lease REAL NOT NULL DEFAULT 0, error TEXT, artifact TEXT, created_at TEXT NOT NULL, finished_at TEXT)",
                "CREATE TABLE IF NOT EXISTS review_tasks(id TEXT PRIMARY KEY, document_id TEXT NOT NULL, revision TEXT NOT NULL, snapshot TEXT NOT NULL, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, error TEXT)",
            ]
            for statement in statements:
                db.execute(statement)
            if "lease" not in [r[1] for r in db.execute("PRAGMA table_info(review_tasks)")]:
                db.execute("ALTER TABLE review_tasks ADD COLUMN lease REAL NOT NULL DEFAULT 0")
            versions = [r[0] for r in db.execute("SELECT version FROM schema_version")]
            if versions and versions != [1]:
                raise RuntimeError("Versión de base de datos no compatible; no se efectuó ninguna migración.")
            db.execute("INSERT OR IGNORE INTO schema_version VALUES(1)")
            if not db.execute("SELECT 1 FROM templates LIMIT 1").fetchone():
                template = {
                    "template_id": identifier(), "name": "Plantilla inicial del CMS",
                    "target_type": "DEV_BLOG", "is_default": True, "allow_published_edit": False,
                    "metadata_contract": [{"field_key": "reading_time", "expected_type": "INT", "is_required": False}],
                    "layout_structure": {"regions": ["header", "main_canvas", "footer"]}, "created_at": now(),
                }
                db.execute("INSERT INTO templates VALUES(?,?,?,?)", (template["template_id"], template["name"], 1, json.dumps(template)))
            if db.execute("SELECT count(*) FROM templates WHERE is_default=1").fetchone()[0] != 1:
                raise RuntimeError("Se requiere exactamente una plantilla predeterminada. Revise la base de datos.")
