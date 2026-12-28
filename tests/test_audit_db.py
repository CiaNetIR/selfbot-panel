# -*- coding: utf-8 -*-
"""Database timeout, index migration, and expiry query regressions."""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from audit_helpers import IsolatedCoreTest


class BotDataTimeoutTest(IsolatedCoreTest):
    def test_get_db_sets_busy_timeout(self):
        conn = self.core.get_db()
        try:
            busy = conn.execute("PRAGMA busy_timeout").fetchone()[0]
            self.assertGreaterEqual(int(busy), 5000)
        finally:
            conn.close()


class IndexMigrationTest(IsolatedCoreTest):
    def test_safe_unique_wallet_ref_index_after_duplicates(self):
        self.add_user(401, 0)
        with self.core._conn_immediate() as c:
            c.execute("DROP INDEX IF EXISTS idx_wallet_type_ref")
            c.execute(
                "INSERT INTO wallet_transactions "
                "(user_id, amount, balance_after, type, ref, reason, created_by, created_at) "
                "VALUES (401, 10, 10, 'refund', 'DUPREF', 'a', 0, ?)",
                (self.core._now(),),
            )
            c.execute(
                "INSERT INTO wallet_transactions "
                "(user_id, amount, balance_after, type, ref, reason, created_by, created_at) "
                "VALUES (401, 10, 20, 'refund', 'DUPREF', 'b', 0, ?)",
                (self.core._now(),),
            )
        self.core.ensure_audit_indexes()
        with self.core._conn() as c:
            rows = c.execute(
                "SELECT COUNT(*) FROM wallet_transactions WHERE type='refund' AND ref='DUPREF'"
            ).fetchone()[0]
            idx = [
                r[0]
                for r in c.execute(
                    "SELECT name FROM sqlite_master WHERE type='index'"
                ).fetchall()
            ]
        self.assertEqual(rows, 2)
        self.assertIn("idx_wallet_type_ref", idx)

    def test_login_rate_and_receipt_indexes_exist(self):
        self.core.ensure_audit_indexes()
        with self.core._conn() as c:
            idx = {
                r[0]
                for r in c.execute(
                    "SELECT name FROM sqlite_master WHERE type='index'"
                ).fetchall()
            }
        self.assertIn("idx_login_rate_k_ts", idx)
        self.assertIn("idx_payments_receipt_ref", idx)
        self.assertIn("idx_payments_receipt_uid", idx)
        self.assertIn("idx_orders_gateway_ref", idx)


class ExpiryQueryTest(IsolatedCoreTest):
    def test_list_expired_does_not_require_python_scan_of_future_rows(self):
        self.add_user(501, 0)
        with self.core._conn_immediate() as c:
            c.execute(
                "INSERT INTO subscriptions (user_id, plan, start_date, expire_date, status, created_at) "
                "VALUES (501, 'plan-a', '2020-01-01', '2020-02-01', 'active', ?)",
                (self.core._now(),),
            )
            c.execute(
                "INSERT INTO subscriptions (user_id, plan, start_date, expire_date, status, created_at) "
                "VALUES (501, 'plan-a', '2026-01-01', '2099-01-01', 'superseded', ?)",
                (self.core._now(),),
            )
        expired = self.core.list_expired_subscriptions()
        self.assertEqual(len(expired), 1)
        self.assertEqual(expired[0]["expire_date"], "2020-02-01")


class LegacyGatewayRefMigrationTest(IsolatedCoreTest):
    def test_existing_txid_copied_to_gateway_ref(self):
        self.add_user(601, 0)
        self.add_pricing("plan-a", 1000, 30)
        order = self.core.create_order(601, "plan-a", 1000, 1.0)
        with self.core._conn_immediate() as c:
            c.execute(
                "UPDATE orders SET txid=?, pay_method='zarinpal', gateway_ref=NULL WHERE id=?",
                ("LEGACY-AUTH", order["id"]),
            )
        self.core.ensure_order_gateway_schema()
        row = self.core.get_order(order["id"])
        self.assertEqual(row.get("gateway_ref"), "LEGACY-AUTH")


if __name__ == "__main__":
    unittest.main()
