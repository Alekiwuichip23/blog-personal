from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
import os
import tempfile

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]


def _writable_database_path(path: Path) -> Path:
    """Use the configured database when writable; serverless filesystems fall back to /tmp."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(prefix=".cms-write-check-", dir=path.parent, delete=True):
            pass
        return path
    except OSError:
        fallback = Path(os.getenv("CMS_RUNTIME_DIR", "/tmp/inkstack_var")) / "cms.db"
        fallback.parent.mkdir(parents=True, exist_ok=True)
        return fallback


@dataclass(frozen=True)
class Settings:
    database: Path = ROOT / "var/cms.sqlite3"
    database_url: str = ""
    origin: str = "http://127.0.0.1:8000"
    environment: str = "development"
    cookie_secure: bool = False
    session_hours: int = 8
    agent_url: str = ""
    agent_token: str = ""
    callback_token: str = ""
    preview_url: str = ""
    preview_token: str = ""
    metrics_url: str = ""
    metrics_token: str = ""
    admin_username: str = "admin"
    admin_password: str = ""

    def __post_init__(self):
        parts = urlsplit(self.origin)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.path:
            raise ValueError("CMS_ORIGIN debe contener solo esquema, host y puerto, sin ruta.")
        if self.environment == "production" and (not self.cookie_secure or parts.scheme != "https"):
            raise ValueError("Producción requiere HTTPS y CMS_COOKIE_SECURE=true.")
        if not 1 <= self.session_hours <= 24:
            raise ValueError("CMS_SESSION_HOURS debe estar entre 1 y 24.")
        resolved = self.database.resolve()
        for public in [ROOT / "docs", ROOT / "_site", ROOT / "content/recursos"]:
            if resolved.is_relative_to(public.resolve()):
                raise ValueError("La base de datos debe estar fuera de las carpetas públicas.")

    @classmethod
    def from_environment(cls):
        load_dotenv(ROOT / ".env", override=False)
        on_vercel = os.getenv("VERCEL") == "1"
        database_url = os.getenv("DATABASE_URL", "")
        if on_vercel and not database_url:
            raise RuntimeError("Configura DATABASE_URL con una base PostgreSQL persistente; SQLite en /tmp no conserva los datos entre invocaciones.")
        if database_url and not database_url.startswith(("postgres://", "postgresql://")):
            raise ValueError("DATABASE_URL debe usar el protocolo PostgreSQL (postgres:// o postgresql://).")
        if on_vercel:
            path = Path(os.getenv("CMS_RUNTIME_DIR", "/tmp/inkstack_var")) / "cms.db"
        else:
            path = Path(os.getenv("CMS_DATABASE", "var/cms.sqlite3"))
        if not path.is_absolute():
            path = ROOT / path
        path = _writable_database_path(path)
        vercel_host = os.getenv("VERCEL_URL") or os.getenv("VERCEL_PROJECT_PRODUCTION_URL")
        default_origin = f"https://{vercel_host}" if on_vercel and vercel_host else ("https://localhost" if on_vercel else "http://127.0.0.1:8000")
        return cls(
            database=path,
            database_url=database_url,
            origin=os.getenv("CMS_ORIGIN", default_origin).rstrip("/"),
            environment=os.getenv("CMS_ENV", "production" if on_vercel else "development"),
            cookie_secure=os.getenv("CMS_COOKIE_SECURE", "true" if on_vercel else "false").lower() == "true",
            session_hours=int(os.getenv("CMS_SESSION_HOURS", "8")),
            agent_url=os.getenv("CMS_AGENT_URL", ""), agent_token=os.getenv("CMS_AGENT_TOKEN", ""),
            callback_token=os.getenv("CMS_AGENT_CALLBACK_TOKEN", ""),
            preview_url=os.getenv("CMS_PREVIEW_URL", ""), preview_token=os.getenv("CMS_PREVIEW_TOKEN", ""),
            metrics_url=os.getenv("CMS_METRICS_URL", ""), metrics_token=os.getenv("CMS_METRICS_TOKEN", ""),
            admin_username=os.getenv("CMS_ADMIN_USER", os.getenv("CMS_ADMIN_USERNAME", "admin")),
            admin_password=os.getenv("CMS_ADMIN_PASSWORD", ""),
        )
