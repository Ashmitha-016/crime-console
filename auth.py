"""
Accounts stored in SQLite.
- Police: only the pre-authorised officer IDs below can be set up. Officers
  create a password once, then sign in with their ID.
- Citizens: anyone can register a username.
Passwords are hashed with PBKDF2-SHA256 and a per-user salt.
"""
import hashlib
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).with_name("crime_console.db")
ITERATIONS = 200_000

POLICE_IDS = {
    "POL-2026-10001",
    "POL-2026-10002",
    "POL-2026-10003",
    "POL-2026-10004",
    "POL-2026-10005",
}
POLICE_PREFIX = "POL-"


@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init_auth():
    with conn() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                salt BLOB NOT NULL,
                pw_hash BLOB NOT NULL,
                role TEXT NOT NULL,
                created TEXT NOT NULL
            )"""
        )


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)


def _check_password(password: str):
    if len(password) < 8:
        return False, "Password must be at least 8 characters."
    return True, ""


def _insert(username: str, password: str, role: str):
    salt = secrets.token_bytes(16)
    with conn() as c:
        c.execute(
            "INSERT INTO users (username, salt, pw_hash, role, created) VALUES (?, ?, ?, ?, datetime('now'))",
            (username, salt, _hash(password, salt), role),
        )


def register_citizen(username: str, password: str):
    username = username.strip()
    if len(username) < 3:
        return False, "Username must be at least 3 characters."
    if username.upper().startswith(POLICE_PREFIX):
        return False, "This username is reserved. Choose another."
    ok, msg = _check_password(password)
    if not ok:
        return False, msg
    with conn() as c:
        if c.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
            return False, "That username is already taken."
    _insert(username, password, "citizen")
    return True, "Account created. You can sign in now."


def setup_police(officer_id: str, password: str):
    oid = officer_id.strip().upper()
    if oid not in POLICE_IDS:
        return False, "This officer ID is not on the authorised list."
    ok, msg = _check_password(password)
    if not ok:
        return False, msg
    with conn() as c:
        if c.execute("SELECT 1 FROM users WHERE username = ?", (oid,)).fetchone():
            return False, "This officer ID is already set up. Sign in instead."
    _insert(oid, password, "police")
    return True, "Password set. You can now sign in with your officer ID."


def authenticate(identifier: str, password: str):
    key = identifier.strip()
    if key.upper() in POLICE_IDS:
        key = key.upper()
    with conn() as c:
        row = c.execute("SELECT * FROM users WHERE username = ?", (key,)).fetchone()
    if row is None:
        _hash(password, secrets.token_bytes(16))  # keep timing similar for unknown users
        return None
    if secrets.compare_digest(_hash(password, row["salt"]), row["pw_hash"]):
        return {"username": row["username"], "role": row["role"]}
    return None