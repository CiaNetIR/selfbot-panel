# -*- coding: utf-8 -*-
"""سوکت یونیکس بین پروسهٔ ربات (کلاینت Telethon) و پروسهٔ جداگانهٔ پنل وب.

نصب systemd پنل را با uvicorn جدا بالا می‌آورد؛ دیکشنری ACCOUNTS آنجا خالی
است و اندپوینت‌های لایو همیشه ۵۰۳ می‌دادند. ربات روی همین سوکت دستور را
اجرا می‌کند. توکن مشترک فایل ۰۶۰۰ است و سوکت TCP نیست.
"""
import asyncio
import hmac
import json
import os
import secrets
import socket
import stat

SOCK_NAME = "panel_ipc.sock"
TOKEN_NAME = ".panel_ipc_token"
_MAX_LINE = 1_000_000

_serving = False


def serving() -> bool:
    return _serving


def sock_path(data_dir: str) -> str:
    return os.path.join(os.path.abspath(data_dir), SOCK_NAME)


def token_path(data_dir: str) -> str:
    return os.path.join(os.path.abspath(data_dir), TOKEN_NAME)


def ensure_token(data_dir: str) -> str:
    path = token_path(data_dir)
    os.makedirs(os.path.abspath(data_dir), exist_ok=True)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            token = f.read().strip()
        if len(token) >= 32:
            return token
    token = secrets.token_urlsafe(32)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(path, flags, 0o600)
    try:
        os.write(fd, token.encode("utf-8"))
    finally:
        os.close(fd)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return token


def classify_chat_entity(entity) -> str:
    """مگاگروه، گروه است نه کانال. کانال فقط broadcast."""
    if entity is None:
        return "private"
    if getattr(entity, "megagroup", False) or getattr(entity, "gigagroup", False):
        return "group"
    if getattr(entity, "broadcast", False):
        return "channel"
    name = type(entity).__name__
    if name == "Chat":
        return "group"
    if getattr(entity, "title", None) and not getattr(entity, "first_name", None):
        return "group"
    return "private"


def _read_token(data_dir: str) -> str:
    path = token_path(data_dir)
    with open(path, "r", encoding="utf-8") as f:
        token = f.read().strip()
    if len(token) < 32:
        raise OSError("ipc token missing")
    return token


def call(data_dir: str, payload: dict, timeout: float = 25.0) -> dict:
    """یک درخواست خطی JSON. خطای سوکت را به caller می‌سپارد."""
    body = dict(payload)
    body["token"] = _read_token(data_dir)
    raw = json.dumps(body, ensure_ascii=False).encode("utf-8") + b"\n"
    if len(raw) > _MAX_LINE:
        return {"ok": False, "error": "too_large"}
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        sock.connect(sock_path(data_dir))
        sock.sendall(raw)
        buf = b""
        while b"\n" not in buf:
            chunk = sock.recv(65536)
            if not chunk:
                break
            buf += chunk
            if len(buf) > _MAX_LINE * 2:
                return {"ok": False, "error": "too_large"}
    if not buf:
        return {"ok": False, "error": "empty"}
    try:
        return json.loads(buf.split(b"\n", 1)[0].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {"ok": False, "error": "bad_response"}


async def serve(data_dir: str, dispatch) -> None:
    """dispatch(req) -> dict  (async). توکن را خودش چک می‌کند بعد از ما."""
    global _serving
    token = ensure_token(data_dir)
    path = sock_path(data_dir)
    if os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass

    async def _handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        resp = {"ok": False, "error": "internal"}
        try:
            line = await asyncio.wait_for(reader.readline(), timeout=20)
            if not line or len(line) > _MAX_LINE:
                resp = {"ok": False, "error": "bad_request"}
            else:
                req = json.loads(line.decode("utf-8"))
                got = str(req.get("token") or "")
                if not hmac.compare_digest(got, token):
                    resp = {"ok": False, "error": "forbidden"}
                else:
                    req.pop("token", None)
                    out = await dispatch(req)
                    resp = out if isinstance(out, dict) else {"ok": False, "error": "internal"}
        except (asyncio.TimeoutError, json.JSONDecodeError, UnicodeDecodeError):
            resp = {"ok": False, "error": "bad_request"}
        except Exception:
            resp = {"ok": False, "error": "internal"}
        try:
            writer.write(json.dumps(resp, ensure_ascii=False).encode("utf-8") + b"\n")
            await writer.drain()
        except Exception:
            pass
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass

    server = await asyncio.start_unix_server(_handle, path=path)
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass
    _serving = True
    try:
        async with server:
            await server.serve_forever()
    finally:
        _serving = False
