import hashlib
import base64
import hmac
import json
import os
import secrets
import time
from urllib.parse import urlsplit

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Header, Request, Security
from fastapi.security import APIKeyCookie

from .db import identifier
from .services import Problem

hasher = PasswordHasher()


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Auth:
    def __init__(self, database, settings):
        self.database, self.settings = database, settings
        self.dummy_hash = hasher.hash(secrets.token_urlsafe(32))

    def create_admin(self, username, password):
        username = username.strip()
        if not username or len(username) > 100 or not 12 <= len(password) <= 256:
            raise ValueError("Usa un nombre de 1–100 caracteres y una contraseña de 12–256 caracteres.")
        with self.database.transaction() as db:
            if db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
                raise ValueError("La cuenta ya existe; no fue modificada.")
            db.execute("INSERT INTO users VALUES(?,?,?,'admin')", (identifier(), username, hasher.hash(password)))

    def session(self, token):
        if not token:
            return None
        with self.database.transaction() as db:
            row = db.execute("SELECT sessions.*, users.username,users.role FROM sessions LEFT JOIN users ON users.id=sessions.user_id WHERE token_hash=? AND expires>?", (digest(token), time.time())).fetchone()
            if row:
                return dict(row)
            if os.getenv("VERCEL") != "1":
                return None
            payload = self._verify_serverless_token(token)
            if not payload:
                return None
            if payload.get("u") is None:
                return {"token_hash": digest(token), "user_id": None, "csrf": payload["c"], "expires": payload["e"], "username": None, "role": None}
            user = db.execute("SELECT id,username,role FROM users WHERE username=?", (payload["u"],)).fetchone()
            if not user or user["role"] != "admin":
                return None
            return {"token_hash": digest(token), "user_id": user["id"], "csrf": payload["c"], "expires": payload["e"], "username": user["username"], "role": user["role"]}

    def issue(self, user_id=None):
        csrf = secrets.token_urlsafe(32)
        ttl = self.settings.session_hours * 3600 if user_id else 900
        with self.database.transaction() as db:
            username = None
            if user_id:
                user = db.execute("SELECT username FROM users WHERE id=? AND role='admin'", (user_id,)).fetchone()
                if not user:
                    raise ValueError("La cuenta administrativa no existe.")
                username = user["username"]
            expires = time.time() + ttl
            token = self._signed_serverless_token(username, csrf, expires) if os.getenv("VERCEL") == "1" else secrets.token_urlsafe(32)
            db.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))
            db.execute("INSERT INTO sessions VALUES(?,?,?,?)", (digest(token), user_id, csrf, expires))
        return token, csrf

    def _session_secret(self):
        configured = os.getenv("CMS_SESSION_SECRET") or self.settings.admin_password
        if not configured:
            return None
        return hashlib.sha256(("inkstack-session-v1:" + configured).encode()).digest()

    @staticmethod
    def _b64encode(value):
        return base64.urlsafe_b64encode(value).decode().rstrip("=")

    @staticmethod
    def _b64decode(value):
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

    def _signed_serverless_token(self, username, csrf, expires):
        secret = self._session_secret()
        if not secret:
            raise RuntimeError("Configura CMS_SESSION_SECRET o CMS_ADMIN_PASSWORD para firmar sesiones en Vercel.")
        body = self._b64encode(json.dumps({"u": username, "c": csrf, "e": int(expires), "n": secrets.token_urlsafe(12)}, separators=(",", ":")).encode())
        signature = self._b64encode(hmac.new(secret, body.encode(), hashlib.sha256).digest())
        return f"v1.{body}.{signature}"

    def _verify_serverless_token(self, token):
        secret = self._session_secret()
        if not secret:
            return None
        try:
            version, body, signature = token.split(".", 2)
            expected = self._b64encode(hmac.new(secret, body.encode(), hashlib.sha256).digest())
            if version != "v1" or not hmac.compare_digest(signature, expected):
                return None
            payload = json.loads(self._b64decode(body))
            if not isinstance(payload, dict) or not isinstance(payload.get("c"), str) or payload.get("e", 0) <= time.time():
                return None
            return payload
        except (ValueError, TypeError, json.JSONDecodeError):
            return None

    def invalidate(self, token):
        if token:
            with self.database.transaction() as db:
                db.execute("DELETE FROM sessions WHERE token_hash=?", (digest(token),))

    def login(self, username, password, ip):
        key = digest(f"{ip}:{username}")
        with self.database.transaction() as db:
            attempt = db.execute("SELECT * FROM login_attempts WHERE key=? AND expires>?", (key, time.time())).fetchone()
            if attempt and attempt["failures"] >= 10:
                raise Problem(429, "LOGIN_LIMIT", "Demasiados intentos. Intenta de nuevo en 15 minutos.")
            row = db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        try:
            valid = hasher.verify(row["password_hash"] if row else self.dummy_hash, password)
        except (VerificationError, InvalidHashError):
            valid = False
        if not row or not valid:
            with self.database.transaction() as db:
                db.execute("DELETE FROM login_attempts WHERE expires<=?", (time.time(),))
                db.execute("INSERT INTO login_attempts VALUES(?,1,?) ON CONFLICT(key) DO UPDATE SET failures=failures+1", (key, time.time() + 900))
            raise Problem(401, "INVALID_CREDENTIALS", "Usuario o contraseña incorrectos.")
        with self.database.transaction() as db:
            db.execute("DELETE FROM login_attempts WHERE key=?", (key,))
            if hasher.check_needs_rehash(row["password_hash"]):
                db.execute("UPDATE users SET password_hash=? WHERE id=?", (hasher.hash(password), row["id"]))
        return self.issue(row["id"])

    def cookie(self, response, token, *, login=False):
        response.set_cookie("cms_login" if login else "cms_session", token,
                            httponly=True, secure=self.settings.cookie_secure, samesite="strict",
                            path="/admin" if login else "/", max_age=900 if login else self.settings.session_hours * 3600)

    def csrf(self, request, session, supplied):
        origin = request.headers.get("origin") or request.headers.get("referer")
        if origin and not self._origin_allowed(origin):
            raise Problem(403, "INVALID_ORIGIN", "Origen no permitido.")
        if not session or not supplied or not secrets.compare_digest(session["csrf"], supplied):
            raise Problem(403, "INVALID_CSRF", "Token CSRF ausente o inv\u00e1lido. Recarga la p\u00e1gina.")

    def _origin_allowed(self, value):
        try:
            parsed = urlsplit(value)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                return False
            origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
            if origin.lower() == self.settings.origin.lower():
                return True
            if os.getenv("VERCEL") != "1":
                return False
            host = parsed.hostname.lower().rstrip(".")
            configured_hosts = {
                item.lower().rstrip("/").lower().rstrip(".")
                for item in (os.getenv("VERCEL_URL", ""), os.getenv("VERCEL_PROJECT_PRODUCTION_URL", ""))
                if item
            }
            if host in configured_hosts and host.endswith(".vercel.app"):
                return True
            production = os.getenv("VERCEL_PROJECT_PRODUCTION_URL", "").lower().rstrip("/").rstrip(".")
            if production.endswith(".vercel.app"):
                project_name = production.removesuffix(".vercel.app")
                if host.endswith(".vercel.app") and (
                    host == production
                    or host.startswith(project_name + "-")
                    or host.endswith("." + production)
                ):
                    return True
            return False
        except (ValueError, UnicodeError):
            return False


def require_admin(request: Request):
    session = request.app.state.auth.session(request.cookies.get("cms_session"))
    if not session or not session["user_id"]:
        raise Problem(401, "AUTH_REQUIRED", "Inicia sesión para continuar.")
    if session["role"] != "admin":
        raise Problem(403, "FORBIDDEN", "No tienes permisos administrativos.")
    return {"id": session["user_id"], "username": session["username"], "csrf": session["csrf"], "role": session["role"]}


session_cookie = APIKeyCookie(name="cms_session", auto_error=False)


def protect_api(request: Request, token=Security(session_cookie), x_csrf_token: str | None = Header(default=None)):
    admin = require_admin(request)
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        request.app.state.auth.csrf(request, admin, x_csrf_token)
    request.state.admin = admin
    return admin
