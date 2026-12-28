# -*- coding: utf-8 -*-
"""Isolated fixtures for audit regression tests. Never touches production DBs."""
import os
import sys
import tempfile
import types
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

def isolate_data_dir():
    tmp = tempfile.TemporaryDirectory()
    os.environ["SELFBOT_DATA_DIR"] = tmp.name
    os.environ["CIANET_AUTO_BACKUP"] = "0"
    os.environ.setdefault("ADMIN_ID", "1")
    os.environ.setdefault("CIANET_EMBED_PANEL", "0")
    return tmp


class IsolatedCoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = isolate_data_dir()
        import cianet.core as core

        self.core = core
        self._old_db = core.DB_PATH
        self._old_bot = core.DB_NAME
        self._old_data = core.DATA_DIR
        core.DATA_DIR = self.tmp.name
        core.DB_PATH = os.path.join(self.tmp.name, "saas.db")
        core.DB_NAME = os.path.join(self.tmp.name, "bot_data.db")
        for pool in (core._SAAS_POOL, core._SAAS_POOL_IMMEDIATE):
            while pool:
                pool.pop().close()
        core._setting_cache.clear()
        core._role_cache.clear()
        core._block_cache.clear()
        core._sub_cache.clear()
        core.db_init_db()
        core.init_db()
        core.ensure_wallet_schema()

    def tearDown(self):
        core = self.core
        for pool in (core._SAAS_POOL, core._SAAS_POOL_IMMEDIATE):
            while pool:
                pool.pop().close()
        core.DB_PATH = self._old_db
        core.DB_NAME = self._old_bot
        core.DATA_DIR = self._old_data
        self.tmp.cleanup()

    def add_user(self, uid, balance=0, referred_by=None):
        with self.core._conn_immediate() as c:
            c.execute(
                "INSERT OR REPLACE INTO users (user_id, username, first_name, created_at, wallet_balance, referred_by) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (uid, f"u{uid}", "t", self.core._now(), balance, referred_by),
            )

    def add_pricing(self, plan, price, days=30):
        with self.core._conn_immediate() as c:
            c.execute(
                "INSERT OR REPLACE INTO pricing (plan, price_toman, duration_days) VALUES (?, ?, ?)",
                (plan, price, days),
            )
