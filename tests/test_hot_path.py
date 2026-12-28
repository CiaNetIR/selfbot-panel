# -*- coding: utf-8 -*-
"""کش و استخر دیتابیسِ مسیر کلیک. دیتابیس موقت است و saas.db واقعی را لمس نمی‌کند."""
import os
import sqlite3
import sys
import tempfile
import time
import types
import unittest

try:
    import telethon  # noqa: F401
except ImportError:
    if "telethon" not in sys.modules:
        _tg = types.ModuleType("telethon")
        _tg.TelegramClient = object
        _tg.Button = object
        _tg.errors = types.SimpleNamespace()
        sys.modules["telethon"] = _tg

import cianet.core as core


class HotPathTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "saas.db")
        self._old_db = core.DB_PATH
        core.DB_PATH = self.db
        core._SAAS_POOL.clear()
        core._SAAS_POOL_IMMEDIATE.clear()
        core._setting_cache.clear()
        core._role_cache.clear()
        core._block_cache.clear()
        core._sub_cache.clear()
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT)")
        con.execute(
            "CREATE TABLE admins (user_id INTEGER PRIMARY KEY, role TEXT, "
            "added_by INTEGER, reseller_max_users INTEGER, created_at TEXT)"
        )
        con.execute(
            "CREATE TABLE logs (id INTEGER PRIMARY KEY, actor_id INTEGER, "
            "action TEXT, details TEXT, created_at TEXT)"
        )
        con.commit()
        con.close()

    def tearDown(self):
        for pool in (core._SAAS_POOL, core._SAAS_POOL_IMMEDIATE):
            while pool:
                pool.pop().close()
        core.DB_PATH = self._old_db
        self.tmp.cleanup()

    def test_setting_cache_and_pool_reuse(self):
        core.set_setting("card_number", "6219")
        self.assertEqual(core.get_setting("card_number"), "6219")
        self.assertEqual(core.get_setting("missing", "x"), "x")
        opens = len(core._SAAS_POOL) + len(core._SAAS_POOL_IMMEDIATE)
        for _ in range(30):
            core.get_setting("card_number")
        self.assertEqual(core.get_setting("card_number"), "6219")
        self.assertLessEqual(len(core._SAAS_POOL) + len(core._SAAS_POOL_IMMEDIATE), opens)
        core.set_setting("card_number", "0000")
        self.assertEqual(core.get_setting("card_number"), "0000")

    def test_role_cache_invalidated_on_remove(self):
        core.add_admin_or_reseller(42, core.ROLE_ADMIN, 1)
        self.assertEqual(core.get_role(42, 1), core.ROLE_ADMIN)
        core.remove_admin_or_reseller(42, 1)
        self.assertEqual(core.get_role(42, 1), core.ROLE_USER)

    def test_config_copy_is_isolated(self):
        src = {"a": {"phone": "1", "proxy": {"h": "x"}}}
        dst = core._copy_json(src)
        dst["a"]["phone"] = "2"
        dst["a"]["proxy"]["h"] = "y"
        self.assertEqual(src["a"]["phone"], "1")
        self.assertEqual(src["a"]["proxy"]["h"], "x")

    def test_repeated_reads_are_faster_than_fresh_connects(self):
        core.set_setting("k", "v")
        t0 = time.perf_counter()
        for _ in range(100):
            core.get_setting("k")
        cached = time.perf_counter() - t0

        def cold():
            c = sqlite3.connect(self.db, timeout=10)
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("SELECT value FROM settings WHERE key = ?", ("k",)).fetchone()
            c.commit()
            c.close()

        t1 = time.perf_counter()
        for _ in range(100):
            cold()
        fresh = time.perf_counter() - t1
        self.assertLess(cached, fresh)


if __name__ == "__main__":
    unittest.main()
