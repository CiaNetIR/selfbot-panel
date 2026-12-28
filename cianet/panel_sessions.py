# -*- coding: utf-8 -*-
"""نشست‌های پنل وب روی SQLite تا ری‌استارت و چند پروسه آن‌ها را گم نکنند.

توکن در کوکی است؛ csrf و user_id و active_tag اینجاست، نه فقط در RAM.
"""
import os
import sqlite3
import time

_ALLOWED_UPDATE = {"active_tag", "live_started_at", "csrf"}


def db_path(data_dir: str) -> str:
    return os.path.join(os.path.abspath(data_dir), "panel_sessions.db")


def _connect(path: str) -> sqlite3.Connection:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=3000")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS panel_web_sessions (
            token TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            user_id INTEGER,
            csrf TEXT NOT NULL,
            created_at REAL NOT NULL,
            active_tag TEXT,
            live_started_at REAL,
            role TEXT
        )"""
    )
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(panel_web_sessions)").fetchall()}
        if "role" not in cols:
            conn.execute("ALTER TABLE panel_web_sessions ADD COLUMN role TEXT")
    except sqlite3.Error:
        pass
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return conn


def put(path: str, token: str, kind: str, csrf: str, created_at: float,
        user_id=None, active_tag=None, live_started_at=None, role=None) -> None:
    if kind not in ("admin", "user"):
        raise ValueError("bad session kind")
    with _connect(path) as c:
        c.execute(
            """INSERT INTO panel_web_sessions
               (token, kind, user_id, csrf, created_at, active_tag, live_started_at, role)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(token) DO UPDATE SET
                 kind=excluded.kind,
                 user_id=excluded.user_id,
                 csrf=excluded.csrf,
                 created_at=excluded.created_at,
                 active_tag=excluded.active_tag,
                 live_started_at=excluded.live_started_at,
                 role=excluded.role
            """,
            (token, kind, user_id, csrf, float(created_at), active_tag, live_started_at, role),
        )


def get(path: str, token: str):
    if not token:
        return None
    with _connect(path) as c:
        row = c.execute(
            "SELECT * FROM panel_web_sessions WHERE token = ?", (token,)
        ).fetchone()
    return dict(row) if row else None


def delete(path: str, token: str) -> None:
    if not token:
        return
    with _connect(path) as c:
        c.execute("DELETE FROM panel_web_sessions WHERE token = ?", (token,))


def update_fields(path: str, token: str, **fields) -> None:
    bad = set(fields) - _ALLOWED_UPDATE
    if bad or not fields:
        raise ValueError("bad session update")
    cols = ", ".join(f"{k} = ?" for k in fields)
    with _connect(path) as c:
        c.execute(
            f"UPDATE panel_web_sessions SET {cols} WHERE token = ?",
            (*fields.values(), token),
        )


def sweep(path: str, now: float, admin_ttl: float, user_ttl: float) -> int:
    with _connect(path) as c:
        cur = c.execute(
            """DELETE FROM panel_web_sessions
               WHERE (kind = 'admin' AND created_at < ?)
                  OR (kind = 'user' AND created_at < ?)""",
            (now - admin_ttl, now - user_ttl),
        )
        return int(cur.rowcount or 0)


def expired(row: dict, now: float, admin_ttl: float, user_ttl: float) -> bool:
    age = now - float(row["created_at"])
    ttl = admin_ttl if row["kind"] == "admin" else user_ttl
    return age > ttl
