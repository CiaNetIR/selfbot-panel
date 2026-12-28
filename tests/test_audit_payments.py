# -*- coding: utf-8 -*-
"""Payment, wallet, group-plan, and affiliate regressions on isolated DBs."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from audit_helpers import IsolatedCoreTest


class GatewayReplayTest(IsolatedCoreTest):
    def test_same_authority_replay_does_not_credit_wallet(self):
        uid = 101
        self.add_user(uid, 0)
        self.add_pricing("plan-a", 50000, 30)
        order = self.core.create_order(uid, "plan-a", 50000, 1.0)
        ref = "A000000000000000000000000000000099"
        rec = self.core.record_gateway_ref(order["id"], "zarinpal", ref)
        self.assertTrue(rec.get("ok"), rec)
        first = self.core.fulfill_gateway_payment(ref, "zarinpal", 50000)
        self.assertEqual(first.get("status"), "paid", first)
        self.assertEqual(self.core.get_wallet_balance(uid), 0)
        second = self.core.fulfill_gateway_payment(ref, "zarinpal", 50000)
        self.assertEqual(second.get("status"), "already_processed", second)
        self.assertEqual(self.core.get_wallet_balance(uid), 0)

    def test_different_captured_ref_on_paid_order_credits_once(self):
        uid = 102
        self.add_user(uid, 0)
        self.add_pricing("plan-a", 20000, 30)
        order = self.core.create_order(uid, "plan-a", 20000, 1.0)
        self.core.record_gateway_ref(order["id"], "zarinpal", "AUTH-ONE")
        self.core.fulfill_gateway_payment("AUTH-ONE", "zarinpal", 20000)
        over = self.core.fulfill_gateway_payment("AUTH-TWO", "zarinpal", 20000, order_id=order["id"])
        self.assertEqual(over.get("status"), "overpay_credited", over)
        self.assertEqual(self.core.get_wallet_balance(uid), 20000)
        again = self.core.fulfill_gateway_payment("AUTH-TWO", "zarinpal", 20000, order_id=order["id"])
        self.assertIn(again.get("status"), ("already_processed", "overpay_already_credited"))
        self.assertEqual(self.core.get_wallet_balance(uid), 20000)

    def test_fulfillment_creates_subscription_atomically(self):
        uid = 103
        self.add_user(uid, 0)
        self.add_pricing("plan-a", 15000, 30)
        order = self.core.create_order(uid, "plan-a", 15000, 1.0)
        self.core.record_gateway_ref(order["id"], "zibal", "555001")
        result = self.core.fulfill_gateway_payment("555001", "zibal", 15000)
        self.assertEqual(result.get("status"), "paid")
        sub = self.core.get_active_subscription(uid)
        self.assertIsNotNone(sub)
        paid = self.core.get_order(order["id"])
        self.assertEqual(paid["status"], "paid")

    def test_dedicated_gateway_pay_flags_activation(self):
        uid = 104
        self.add_user(uid, 0)
        plan = self.core.DEDICATED_BOT_PLAN
        self.add_pricing(plan, 90000, 30)
        order = self.core.create_order(uid, plan, 90000, 1.0)
        self.core.record_gateway_ref(order["id"], "zarinpal", "AUTH-DED")
        result = self.core.fulfill_gateway_payment("AUTH-DED", "zarinpal", 90000)
        self.assertEqual(result.get("status"), "paid")
        self.assertTrue(result.get("dedicated"))
        self.assertIsNone(self.core.get_active_subscription(uid))


class GatewayRefIsolationTest(IsolatedCoreTest):
    def test_pending_guard_and_separate_refs(self):
        uid = 105
        self.add_user(uid, 0)
        self.add_pricing("plan-a", 10000, 30)
        order = self.core.create_order(uid, "plan-a", 10000, 1.0)
        first = self.core.record_gateway_ref(order["id"], "zarinpal", "AUTH-A")
        self.assertTrue(first.get("ok"), first)
        second = self.core.record_gateway_ref(order["id"], "zibal", "TRACK-B")
        self.assertFalse(second.get("ok"), second)
        row = self.core.get_order(order["id"])
        self.assertEqual(row.get("gateway_ref") or row.get("txid"), "AUTH-A")
        self.core.fulfill_gateway_payment("AUTH-A", "zarinpal", 10000)
        blocked = self.core.record_gateway_ref(order["id"], "zibal", "TRACK-C")
        self.assertFalse(blocked.get("ok"), blocked)


class GroupPlanAtomicTest(IsolatedCoreTest):
    def test_crash_after_marker_still_mints_seats_on_retry(self):
        uid = 106
        self.add_user(uid, 0)
        self.add_pricing("plan-a", 10000, 30)
        plan = "👥 گروهی 3 نفره · plan-a"
        self.add_pricing(plan, 25000, 30)
        order = self.core.create_order(uid, plan, 25000, 1.0)
        with self.core._conn_immediate() as c:
            c.execute(
                "UPDATE orders SET status='paid', paid_at=? WHERE id=?",
                (self.core._now(), order["id"]),
            )
            c.execute(
                "INSERT INTO settings (key, value) VALUES (?, '1') ON CONFLICT(key) DO NOTHING",
                (f"groupsub_done:{order['id']}",),
            )
        self.core.maybe_fulfill_group_order(order_id=order["id"])
        with self.core._conn() as c:
            n = c.execute(
                "SELECT COUNT(*) FROM licenses WHERE created_by=?", (uid,)
            ).fetchone()[0]
        self.assertEqual(n, 2)

    def test_partial_batch_is_not_success(self):
        uid = 107
        self.add_user(uid, 0)
        codes = self.core._create_group_licenses_internal(uid, 2, 30, 1)
        self.assertEqual(len(codes), 2)


class AffiliateAllMethodsTest(IsolatedCoreTest):
    def _commission_count(self, order_id):
        with self.core._conn() as c:
            return c.execute(
                "SELECT COUNT(*) FROM affiliate_commissions WHERE order_id=?",
                (order_id,),
            ).fetchone()[0]

    def test_wallet_pay_awards_affiliate(self):
        self.add_user(1, 0)
        self.add_user(201, 80000, referred_by=1)
        self.add_pricing("plan-a", 10000, 30)
        order = self.core.create_order(201, "plan-a", 10000, 1.0)
        result = self.core.pay_order_wallet_atomic(201, order["id"])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(self._commission_count(order["id"]), 1)

    def test_gateway_pay_awards_affiliate(self):
        self.add_user(1, 0)
        self.add_user(202, 0, referred_by=1)
        self.add_pricing("plan-a", 10000, 30)
        order = self.core.create_order(202, "plan-a", 10000, 1.0)
        self.core.record_gateway_ref(order["id"], "zarinpal", "AUTH-AFF")
        self.core.fulfill_gateway_payment("AUTH-AFF", "zarinpal", 10000)
        self.assertEqual(self._commission_count(order["id"]), 1)

    def test_card_approve_awards_affiliate(self):
        self.add_user(1, 0)
        self.add_user(203, 0, referred_by=1)
        self.add_pricing("plan-a", 10000, 30)
        pay_id = self.core.create_payment(203, "plan-a", 10000, "chat:1", "file-1")
        res = self.core.approve_card_payment_atomic(pay_id, 1)
        self.assertTrue(res.get("applied"), res)
        with self.core._conn() as c:
            n = c.execute(
                "SELECT COUNT(*) FROM affiliate_commissions WHERE referred_id=?",
                (203,),
            ).fetchone()[0]
        self.assertEqual(n, 1)


class WalletReconcileTest(IsolatedCoreTest):
    def test_reconcile_report_matches_ledger(self):
        self.add_user(301, 0)
        actor = int(self.core.OWNER_ID or 1)
        try:
            self.core.add_admin_or_reseller(actor, self.core.ROLE_OWNER, actor)
        except Exception:
            pass
        self.core.wallet_credit(301, 500, actor, reason="t")
        report = self.core.reconcile_wallet_balances()
        self.assertTrue(report.get("ok"), report)
        self.assertEqual(report.get("mismatches"), [])


if __name__ == "__main__":
    unittest.main()
