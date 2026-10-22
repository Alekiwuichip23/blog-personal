from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
import os

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    database: Path = ROOT / "var/cms.sqlite3"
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

    def __post_init__(self):
        parts = urlsplit(self.origin)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.path:
            raise ValueError("CMS_ORIGIN debe contener solo esquema, host y puerto, sin ruta.")
        if self.environment == "production" and (not self.cookie_secure or parts.scheme != "https"):
            raise ValueError("Producción requiere HTTPS y CMS_COOKIE_SECURE=true.")
        if not 1 <= self.session_hours <= 24:
            raise ValueError("CMS_SESSION_HOURS debe estar entre 1 y 24.")
        resolved = self.database.resolve()
        for public in [ROOT / "docs", ROOT / "_site", ROOT / "assets"]:
            if resolved.is_relative_to(public.resolve()):
                raise ValueError("La base de datos debe estar fuera de las carpetas públicas.")

    @classmethod
    def from_environment(cls):
        load_dotenv(ROOT / ".env", override=False)
        path = Path(os.getenv("CMS_DATABASE", "var/cms.sqlite3"))
        return cls(
            database=path if path.is_absolute() else ROOT / path,
            origin=os.getenv("CMS_ORIGIN", "http://127.0.0.1:8000").rstrip("/"),
            environment=os.getenv("CMS_ENV", "development"),
            cookie_secure=os.getenv("CMS_COOKIE_SECURE", "false").lower() == "true",
            session_hours=int(os.getenv("CMS_SESSION_HOURS", "8")),
            agent_url=os.getenv("CMS_AGENT_URL", ""), agent_token=os.getenv("CMS_AGENT_TOKEN", ""),
            callback_token=os.getenv("CMS_AGENT_CALLBACK_TOKEN", ""),
            preview_url=os.getenv("CMS_PREVIEW_URL", ""), preview_token=os.getenv("CMS_PREVIEW_TOKEN", ""),
            metrics_url=os.getenv("CMS_METRICS_URL", ""), metrics_token=os.getenv("CMS_METRICS_TOKEN", ""),
        )
