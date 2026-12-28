# -*- coding: utf-8 -*-
"""Telethon lifecycle and web runtime regressions. No live Telegram needed."""
import ast
import os
import sys
import unittest
from pathlib import Path

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)


class HandlerRegistrationTest(unittest.TestCase):
    def test_service_handler_is_inside_once_guard(self):
        src = Path(ROOT, "cianet/bots/self.py").read_text(encoding="utf-8")
        guard = src.find("if not self._handlers_registered:")
        service = src.find("from_users=TELEGRAM_SERVICE_ID")
        assigned = src.find("self._handlers_registered = True")
        self.assertGreater(guard, 0)
        self.assertGreater(service, 0)
        self.assertGreater(assigned, 0)
        self.assertLess(guard, service)
        self.assertLess(service, assigned)

    def test_reconnect_uses_backoff_helper(self):
        src = Path(ROOT, "cianet/bots/self.py").read_text(encoding="utf-8")
        self.assertIn("_reconnect_delay", src)
        self.assertNotIn("await asyncio.sleep(4)", src)


class WebRuntimeSourceTest(unittest.TestCase):
    def test_account_delete_awaits_stop_and_fails_closed(self):
        src = Path(ROOT, "web_panel.py").read_text(encoding="utf-8")
        self.assertNotIn("asyncio.run(m.ensure_stopped", src)
        self.assertIn("admin_stop", src)
        delete_fn = src.split("async def account_delete", 1)[1].split("@app.", 1)[0]
        self.assertIn("stopped", delete_fn)
        self.assertIn("HTTPException", delete_fn)

    def test_live_send_handles_floodwait(self):
        src = Path(ROOT, "web_panel.py").read_text(encoding="utf-8")
        send_fn = src.split("async def user_send_message", 1)[1].split("@app.", 1)[0]
        self.assertIn("FloodWait", send_fn)
        self.assertIn("429", send_fn)

    def test_live_session_get_checks_ownership(self):
        src = Path(ROOT, "web_panel.py").read_text(encoding="utf-8")
        get_fn = src.split("async def user_get_live_session", 1)[1].split("@app.", 1)[0]
        self.assertIn("account_belongs_to", get_fn)

    def test_wizard_stops_runtime_before_connect(self):
        src = Path(ROOT, "cianet/bots/admin.py").read_text(encoding="utf-8")
        fn = src.split("async def _do_send_code", 1)[1].split("async def ", 1)[0]
        self.assertIn("ensure_stopped", fn)
        connect_at = fn.find("temp_client.connect")
        stop_at = fn.find("ensure_stopped")
        self.assertGreater(connect_at, 0)
        self.assertGreater(stop_at, 0)
        self.assertLess(stop_at, connect_at)

    def test_dice_and_broadcast_features_still_present(self):
        src = Path(ROOT, "cianet/bots/self.py").read_text(encoding="utf-8")
        self.assertIn("async def _run_dice_game", src)
        self.assertIn("async def _do_broadcast", src)
        self.assertIn("async def _tabchi_loop", src)


class ReconnectDelayTest(unittest.TestCase):
    def test_delay_grows_and_caps(self):
        from cianet.bots.self import _reconnect_delay

        d1 = _reconnect_delay(1)
        d3 = _reconnect_delay(3)
        d20 = _reconnect_delay(20)
        self.assertGreaterEqual(d1, 1)
        self.assertGreaterEqual(d3, d1)
        self.assertLessEqual(d20, 60)


if __name__ == "__main__":
    unittest.main()
