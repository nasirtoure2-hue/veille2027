"""Authentification : mots de passe (scrypt), sessions, CSRF, limitation des tentatives."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from . import db
from .config import settings

ROLES = {"reader": "Lecteur", "analyst": "Analyste", "admin": "Administrateur"}
ROLE_RANK = {"reader": 0, "analyst": 1, "admin": 2}


def hash_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(dk).decode()


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, s, h = stored.split("$")
        dk = hashlib.scrypt(pw.encode(), salt=base64.b64decode(s), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(dk, base64.b64decode(h))
    except (ValueError, TypeError):
        return False


def password_problem(pw: str) -> str | None:
    if len(pw) < 12:
        return "Le mot de passe doit contenir au moins 12 caractères."
    classes = sum([any(c.islower() for c in pw), any(c.isupper() for c in pw), any(c.isdigit() for c in pw), any(not c.isalnum() for c in pw)])
    if classes < 3:
        return "Utilisez au moins 3 types de caractères (minuscules, majuscules, chiffres, symboles)."
    return None


def create_user(username: str, password: str, role: str = "reader", email: str | None = None) -> int:
    cur = db.ex(
        "INSERT INTO users(username, email, password_hash, role, created_at) VALUES (?,?,?,?,?)",
        (username.strip(), (email or "").strip() or None, hash_password(password), role, db.now_iso()),
    )
    return cur.lastrowid


# ------------------------------------------------------------------ sessions
def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    db.ex(
        "INSERT INTO sessions(token, user_id, csrf, created_at, expires_at) VALUES (?,?,?,?,?)",
        (_h(token), user_id, secrets.token_urlsafe(24), now.isoformat(), (now + timedelta(hours=settings.session_hours)).isoformat()),
    )
    db.ex("UPDATE users SET last_login=? WHERE id=?", (now.isoformat(), user_id))
    db.ex("DELETE FROM sessions WHERE expires_at < ?", (now.isoformat(),))
    return token


def _h(token: str) -> str:
    # Seule une empreinte du jeton est stockée en base.
    return hashlib.sha256(token.encode()).hexdigest()


def session_user(token: str | None):
    if not token:
        return None
    return db.q1(
        "SELECT u.*, s.csrf FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires_at > ? AND u.active=1",
        (_h(token), db.now_iso()),
    )


def destroy_session(token: str | None) -> None:
    if token:
        db.ex("DELETE FROM sessions WHERE token=?", (_h(token),))


# ------------------------------------------------------------------ anti-bruteforce
_fails: dict[str, list[float]] = defaultdict(list)
WINDOW, MAX_FAILS = 900, 5


def throttled(key: str) -> bool:
    now = time.time()
    _fails[key] = [t for t in _fails[key] if now - t < WINDOW]
    return len(_fails[key]) >= MAX_FAILS


def record_fail(key: str) -> None:
    _fails[key].append(time.time())


def clear_fails(key: str) -> None:
    _fails.pop(key, None)
