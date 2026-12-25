# -*- coding: utf-8 -*-
"""رمز بکاپ CNB1 (قدیمی، ۱۰۰هزار دور) و CNB2 (فعلی، ۶۰۰هزار دور).

قالب: magic(4) + salt(16) + توکن Fernet.
CNB1 برای بازکردن بکاپ‌های قبلی می‌ماند و دیگر نوشته نمی‌شود.
قالب بدون magic (sha256 خام) فقط خوانده می‌شود — نوشتنش ممنوع است.
"""
import base64
import hashlib
import os

CNB1_MAGIC = b"CNB1"
CNB2_MAGIC = b"CNB2"
CNB1_ITERATIONS = 100_000
CNB2_ITERATIONS = 600_000


def _fernet_key(password: str, salt: bytes, iterations: int) -> bytes:
    from cryptography.fernet import Fernet  # noqa: F401 — import چک وابستگی
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=iterations,
    )
    return base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))


def encrypt_backup(plain: bytes, password: str) -> bytes:
    """همیشه CNB2. پسورد خالی یا plaintext خالی رد می‌شود."""
    if not password:
        raise ValueError("password required")
    if plain is None:
        raise ValueError("plaintext required")
    from cryptography.fernet import Fernet

    salt = os.urandom(16)
    key = _fernet_key(password, salt, CNB2_ITERATIONS)
    return CNB2_MAGIC + salt + Fernet(key).encrypt(plain)


def decrypt_backup(data: bytes, password: str) -> bytes:
    """CNB2، سپس CNB1، سپس قالب قدیمیِ sha256 بدون salt.

    رمز غلط یا قالب ناشناس ValueError می‌دهد (fail-closed).
    """
    if not password:
        raise ValueError("password required")
    if not data:
        raise ValueError("empty backup")
    from cryptography.fernet import Fernet, InvalidToken

    try:
        if data.startswith(CNB2_MAGIC) or data.startswith(CNB1_MAGIC):
            if len(data) < 24:
                raise ValueError("truncated backup")
            iterations = CNB2_ITERATIONS if data.startswith(CNB2_MAGIC) else CNB1_ITERATIONS
            salt, token = data[4:20], data[20:]
            key = _fernet_key(password, salt, iterations)
        else:
            token = data
            key = base64.urlsafe_b64encode(hashlib.sha256(password.encode("utf-8")).digest())
        return Fernet(key).decrypt(token)
    except InvalidToken as e:
        raise ValueError("invalid backup password or ciphertext") from e
