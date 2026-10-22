import hashlib
import secrets
import time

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
            return dict(row) if row else None

    def issue(self, user_id=None):
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        ttl = self.settings.session_hours * 3600 if user_id else 900
        with self.database.transaction() as db:
            db.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))
            db.execute("INSERT INTO sessions VALUES(?,?,?,?)", (digest(token), user_id, csrf, time.time() + ttl))
        return token, csrf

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
        origin = request.headers.get("origin")
        if origin and origin != self.settings.origin:
            raise Problem(403, "INVALID_ORIGIN", "Origen no permitido.")
        if not session or not supplied or not secrets.compare_digest(session["csrf"], supplied):
            raise Problem(403, "INVALID_CSRF", "Token CSRF ausente o inválido. Recarga la página.")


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
