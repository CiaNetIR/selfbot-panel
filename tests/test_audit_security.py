# -*- coding: utf-8 -*-
"""Web panel security regressions. Uses TestClient and isolated data."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(__file__))

from audit_helpers import isolate_data_dir  # noqa: F401


def _boot_panel(tmpdir):
    os.environ["SELFBOT_DATA_DIR"] = tmpdir
    os.environ["CIANET_AUTO_BACKUP"] = "0"
    os.environ["ADMIN_ID"] = "1"
    os.environ["PANEL_ADMIN_USER"] = "owneradmin"
    os.environ["PANEL_COOKIE_SECURE"] = "0"
    os.environ["PANEL_CORS_ORIGINS"] = "http://localhost:8000"
    from passlib.hash import bcrypt

    os.environ["PANEL_ADMIN_PASS_HASH"] = bcrypt.hash("owner-pass-ok")
    os.environ["PANEL_STAFF_USER"] = "staffadmin"
    os.environ["PANEL_STAFF_PASS_HASH"] = bcrypt.hash("staff-pass-ok")
    import importlib
    import cianet.core as core

    core.DATA_DIR = tmpdir
    core.DB_PATH = os.path.join(tmpdir, "saas.db")
    core.DB_NAME = os.path.join(tmpdir, "bot_data.db")
    core.CONFIG_FILE = os.path.join(tmpdir, "config.json")
    for pool in (core._SAAS_POOL, core._SAAS_POOL_IMMEDIATE):
        while pool:
            pool.pop().close()
    core.db_init_db()
    core.init_db()
    core.ensure_wallet_schema()
    if "web_panel" in sys.modules:
        importlib.reload(sys.modules["web_panel"])
    import web_panel

    return web_panel, core


class PanelSecurityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.panel, self.core = _boot_panel(self.tmp.name)
        from fastapi.testclient import TestClient

        self.client = TestClient(self.panel.app)
        cfg = {
            "acc1": {
                "phone": "989121234567",
                "api_id": 111,
                "api_hash": "SECRET_HASH_VALUE",
                "token": "SECRET_BOT_TOKEN",
                "owner_user_id": 77,
                "proxy": {"proxy_type": "socks5", "addr": "1.2.3.4", "port": 1080, "password": "PROXYSECRET"},
            }
        }
        self.core.save_config(cfg)

    def tearDown(self):
        self.tmp.cleanup()

    def _login_owner(self):
        r = self.client.post(
            "/api/auth/login",
            json={"username": "owneradmin", "password": "owner-pass-ok"},
        )
        self.assertEqual(r.status_code, 200, r.text)
        return r

    def _csrf(self):
        return self.client.cookies.get("cianet_csrf_token")

    def test_account_detail_redacts_secrets(self):
        self._login_owner()
        r = self.client.get("/api/accounts/acc1")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        blob = str(body)
        self.assertNotIn("SECRET_HASH_VALUE", blob)
        self.assertNotIn("SECRET_BOT_TOKEN", blob)
        self.assertNotIn("PROXYSECRET", blob)
        self.assertNotIn("api_hash", body.get("acc") or body)
        phone = (body.get("acc") or body).get("phone") or body.get("phone")
        if phone:
            self.assertNotEqual(phone, "989121234567")

    def test_accounts_list_masks_phone(self):
        self._login_owner()
        r = self.client.get("/api/accounts")
        self.assertEqual(r.status_code, 200, r.text)
        item = r.json()["items"][0]
        self.assertNotEqual(item.get("phone"), "989121234567")

    def test_staff_cannot_apply_update(self):
        r = self.client.post(
            "/api/auth/login",
            json={"username": "staffadmin", "password": "staff-pass-ok"},
        )
        self.assertEqual(r.status_code, 200, r.text)
        csrf = self.client.cookies.get("cianet_csrf_token")
        denied = self.client.post(
            "/api/version/apply-update",
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(denied.status_code, 403, denied.text)

    def test_csrf_cookie_must_match_header(self):
        self._login_owner()
        r = self.client.post(
            "/api/accounts/acc1/disable",
            headers={"X-CSRF-Token": "not-the-cookie"},
        )
        self.assertEqual(r.status_code, 403)

    def test_expired_license_cannot_login(self):
        with self.core._conn_immediate() as c:
            c.execute(
                "INSERT INTO users (user_id, username, first_name, created_at) VALUES (77, 'u', 'u', ?)",
                (self.core._now(),),
            )
            c.execute(
                "INSERT INTO licenses (code, license_type, duration_days, max_uses, used_count, created_by, created_at, is_active) "
                "VALUES ('SELF-TEST-EXP1', 'account', 30, 1, 1, 1, ?, 1)",
                (self.core._now(),),
            )
            lic_id = c.execute("SELECT id FROM licenses WHERE code='SELF-TEST-EXP1'").fetchone()[0]
            c.execute(
                "INSERT INTO subscriptions (user_id, plan, start_date, expire_date, status, license_id, created_at) "
                "VALUES (77, 'plan-a', '2020-01-01', '2020-02-01', 'expired', ?, ?)",
                (lic_id, self.core._now()),
            )
        r = self.client.post("/api/user/login", json={"license_code": "SELF-TEST-EXP1"})
        self.assertEqual(r.status_code, 401, r.text)

    def test_active_license_can_login(self):
        with self.core._conn_immediate() as c:
            c.execute(
                "INSERT INTO users (user_id, username, first_name, created_at) VALUES (88, 'u', 'u', ?)",
                (self.core._now(),),
            )
            c.execute(
                "INSERT INTO licenses (code, license_type, duration_days, max_uses, used_count, created_by, created_at, is_active) "
                "VALUES ('SELF-TEST-ACT1', 'account', 30, 1, 1, 1, ?, 1)",
                (self.core._now(),),
            )
            lic_id = c.execute("SELECT id FROM licenses WHERE code='SELF-TEST-ACT1'").fetchone()[0]
            c.execute(
                "INSERT INTO subscriptions (user_id, plan, start_date, expire_date, status, license_id, created_at) "
                "VALUES (88, 'plan-a', '2026-01-01', '2099-01-01', 'active', ?, ?)",
                (lic_id, self.core._now()),
            )
        r = self.client.post("/api/user/login", json={"license_code": "SELF-TEST-ACT1"})
        self.assertEqual(r.status_code, 200, r.text)

    def test_user_cannot_patch_api_hash(self):
        with self.core._conn_immediate() as c:
            c.execute(
                "INSERT INTO users (user_id, username, first_name, created_at) VALUES (77, 'u', 'u', ?)",
                (self.core._now(),),
            )
            c.execute(
                "INSERT INTO licenses (code, license_type, duration_days, max_uses, used_count, created_by, created_at, is_active) "
                "VALUES ('SELF-TEST-API1', 'account', 30, 1, 1, 1, ?, 1)",
                (self.core._now(),),
            )
            lic_id = c.execute("SELECT id FROM licenses WHERE code='SELF-TEST-API1'").fetchone()[0]
            c.execute(
                "INSERT INTO subscriptions (user_id, plan, start_date, expire_date, status, license_id, created_at) "
                "VALUES (77, 'plan-a', '2026-01-01', '2099-01-01', 'active', ?, ?)",
                (lic_id, self.core._now()),
            )
        login = self.client.post("/api/user/login", json={"license_code": "SELF-TEST-API1"})
        self.assertEqual(login.status_code, 200, login.text)
        csrf = self.client.cookies.get("cianet_user_csrf_token")
        self.client.post(
            "/api/user/live-session",
            json={"tag": "acc1"},
            headers={"X-CSRF-Token": csrf},
        )
        r = self.client.patch(
            "/api/user/account/settings",
            json={"api_hash": "ATTACKER"},
            headers={"X-CSRF-Token": csrf},
        )
        self.assertIn(r.status_code, (400, 403), r.text)
        cfg = self.core.load_config()
        self.assertEqual(cfg["acc1"]["api_hash"], "SECRET_HASH_VALUE")

    def test_login_guard_writes_runtime_state(self):
        self._login_owner()
        csrf = self._csrf()
        r = self.client.post(
            "/api/accounts/acc1/login_guard",
            json={"enabled": True},
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(r.status_code, 200, r.text)
        state = self.core.get_all_state("acc1")
        self.assertTrue(state.get("login_code_guard"))

    def test_cors_does_not_allow_arbitrary_trycloudflare(self):
        src = Path(ROOT, "web_panel.py").read_text(encoding="utf-8")
        self.assertNotIn("trycloudflare", src)
        self.assertNotIn("app.lhr.life", src)

    def test_user_js_does_not_persist_license(self):
        src = Path(ROOT, "web_static/u/app.js").read_text(encoding="utf-8")
        self.assertNotIn("localStorage.setItem(STORAGE_KEY_LICENSE", src)
        self.assertNotIn("localStorage.setItem('cianet_license_code'", src)

    def test_owner_bypass_removed_from_user_schedule_api(self):
        src = Path(ROOT, "web_panel.py").read_text(encoding="utf-8")
        self.assertNotIn("is_owner_bypass(uid)", src)


if __name__ == "__main__":
    unittest.main()
