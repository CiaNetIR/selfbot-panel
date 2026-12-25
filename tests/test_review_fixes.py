# -*- coding: utf-8 -*-
import os
import tempfile
import unittest

from cianet.backup_crypto import (
    CNB1_ITERATIONS,
    decrypt_backup,
    encrypt_backup,
    _fernet_key,
)
from cianet.cmdnorm import group_command_allowed, normalize_self_command
from cianet.panel_ipc import classify_chat_entity
from cianet import panel_sessions as ps


class _Ent:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class ReviewFixesTest(unittest.TestCase):
    def test_command_normalization_and_group_gate(self):
        self.assertEqual(normalize_self_command("  سلف\u200c  روشن \t"), "سلف روشن")
        safe = frozenset({"پینگ", "انتخاب تبچی"})
        self.assertTrue(group_command_allowed("حذف 5", safe))
        self.assertTrue(group_command_allowed("انتخاب تبچی 10", safe))
        self.assertFalse(group_command_allowed("حذف نکن", safe))
        self.assertFalse(group_command_allowed("انتخاب تبچی لطفا", safe))
        self.assertTrue(group_command_allowed("پینگ", safe))

    def test_megagroup_is_group(self):
        self.assertEqual(classify_chat_entity(_Ent(megagroup=True, broadcast=False)), "group")
        self.assertEqual(classify_chat_entity(_Ent(megagroup=False, broadcast=True)), "channel")
        self.assertEqual(classify_chat_entity(_Ent()), "private")

    def test_backup_cnb2_and_legacy_cnb1(self):
        from cryptography.fernet import Fernet

        blob = encrypt_backup(b"zip-bytes", "s3cret")
        self.assertTrue(blob.startswith(b"CNB2"))
        self.assertEqual(decrypt_backup(blob, "s3cret"), b"zip-bytes")
        salt = os.urandom(16)
        old = b"CNB1" + salt + Fernet(_fernet_key("s3cret", salt, CNB1_ITERATIONS)).encrypt(b"old")
        self.assertEqual(decrypt_backup(old, "s3cret"), b"old")
        with self.assertRaises(ValueError):
            decrypt_backup(blob, "wrong")

    def test_panel_sessions_survive_and_expire(self):
        path = ps.db_path(tempfile.mkdtemp())
        ps.put(path, "tok", "user", "csrf", 1_000.0, user_id=7, active_tag="8102")
        row = ps.get(path, "tok")
        self.assertEqual(row["user_id"], 7)
        self.assertEqual(row["active_tag"], "8102")
        ps.update_fields(path, "tok", active_tag=None)
        self.assertIsNone(ps.get(path, "tok")["active_tag"])
        self.assertFalse(ps.expired(ps.get(path, "tok"), 1_000.0 + 10, 8 * 3600, 24 * 3600))
        removed = ps.sweep(path, now=1_000.0 + 24 * 3600 + 1, admin_ttl=8 * 3600, user_ttl=24 * 3600)
        self.assertEqual(removed, 1)
        self.assertIsNone(ps.get(path, "tok"))


if __name__ == "__main__":
    unittest.main()
