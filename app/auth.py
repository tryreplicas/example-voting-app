import hashlib
import hmac
import secrets

from fastapi import Cookie, HTTPException

from .db import connect


def hash_password(password: str, salt: str) -> str:
    return hashlib.scrypt(password.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex()


def new_user(conn, org_id: int, email: str, password: str, name: str | None = None) -> None:
    salt = secrets.token_hex(16)
    conn.execute("INSERT INTO users (org_id, email, name, password_hash, salt) VALUES (?, ?, ?, ?, ?)", (org_id, email, name, hash_password(password, salt), salt))


def login(email: str, password: str) -> str | None:
    with connect() as conn:
        user = conn.execute("SELECT id, password_hash, salt FROM users WHERE email = ?", (email,)).fetchone()
        digest = hash_password(password, user["salt"] if user else "")
        if not user or not hmac.compare_digest(user["password_hash"], digest):
            return None
        token = secrets.token_urlsafe(32)
        conn.execute("INSERT INTO sessions (token, user_id) VALUES (?, ?)", (token, user["id"]))
        return token


def current_user(session: str | None = Cookie(default=None)) -> dict:
    with connect() as conn:
        row = conn.execute("SELECT u.id, u.org_id, u.email, u.name FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ?", (session or "",)).fetchone()
    if not row:
        raise HTTPException(401, "unauthorized")
    return dict(row)
