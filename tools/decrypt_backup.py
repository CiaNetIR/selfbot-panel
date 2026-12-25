#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ابزار رمزگشایی بکاپ CiaNet (CNB2، CNB1 و قالب قدیمی)."""
import getpass
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cianet.backup_crypto import decrypt_backup as _decrypt


def decrypt_backup(input_path: str, output_path: str, password: str) -> None:
    with open(input_path, "rb") as f:
        data = f.read()
    plain = _decrypt(data, password)
    with open(output_path, "wb") as out:
        out.write(plain)
    os.chmod(output_path, 0o600)


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python3 tools/decrypt_backup.py <encrypted_backup.zip> [output_decrypted.zip]")
        return 1
    in_path = sys.argv[1]
    out_path = sys.argv[2] if len(sys.argv) > 2 else in_path + ".decrypted.zip"
    pw = os.environ.get("CIANET_BACKUP_PASS", "").strip()
    if not pw:
        pw = getpass.getpass("CIANET_BACKUP_PASS: ").strip()
    if not pw:
        print("Error: password required.", file=sys.stderr)
        return 1
    decrypt_backup(in_path, out_path, pw)
    print(f"Decrypted backup written to: {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())