# -*- coding: utf-8 -*-
"""Installer, updater, README, and CI checks. No host mutation."""
import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(name):
    return (ROOT / name).read_text(encoding="utf-8")


class InstallerDevOpsTest(unittest.TestCase):
    def test_install_sh_uses_bcrypt_and_preserves_env(self):
        src = _read("install.sh")
        self.assertNotIn("sha256sum", src)
        self.assertIn("bcrypt", src)
        self.assertIn('if [ -f "$ENV_FILE" ]', src)
        self.assertIn("/etc/selfbot.env", src)
        self.assertIn("ReadWritePaths=", src)
        self.assertIn("/etc/selfbot.env", src.split("ReadWritePaths=", 1)[1][:200])

    def test_canonical_repo_url(self):
        for name in ("quick_install.sh", "install.sh", "README.md"):
            src = _read(name)
            self.assertIn("CiaNetIR/selfbot-panel", src, name)
            self.assertNotIn("CiaNetIR/CiaNet.ir.git", src, name)

    def test_quick_install_installs_git_and_chowns_env(self):
        src = _read("quick_install.sh")
        self.assertRegex(src, r"apt-get install[^\n]*git")
        self.assertIn("chown", src)
        self.assertIn("/etc/cianet.env", src)
        self.assertNotIn("password: ${BLUE}$PANEL_ADMIN_PASS", src)
        self.assertNotIn("پسورد پنل: $PANEL_PASS", src)

    def test_watchdog_uses_mainpid(self):
        src = _read("install_service.sh")
        self.assertIn("python3-venv", src)
        self.assertIn("MainPID", src)
        self.assertNotIn('pgrep -f "python3 main.py all"', src)

    def test_uninstall_backs_up_env_and_encrypted_backups(self):
        src = _read("uninstall.sh")
        self.assertIn("selfbot.env", src)
        self.assertIn("backups", src)
        self.assertIn("cloudflared.list", src)

    def test_updater_takes_db_backup_before_reset(self):
        src = _read("cianet_updater.py")
        self.assertIn("build_backup_zip", src)
        apply_fn = src.split("def apply_update", 1)[1]
        backup_at = apply_fn.find("build_backup_zip")
        reset_at = apply_fn.find("git\", \"reset\", \"--hard\"")
        if reset_at < 0:
            reset_at = apply_fn.find("reset --hard")
        self.assertGreater(backup_at, 0)
        self.assertGreater(reset_at, 0)
        self.assertLess(backup_at, reset_at)

    def test_backup_loop_heartbeat_not_every_minute_forever(self):
        src = _read("auto_backup_loop.py")
        self.assertNotIn('HEARTBEAT tehran=', src)

    def test_panel_installer_refuses_root_and_enables_gpgcheck(self):
        src = _read("install_panel.sh")
        self.assertIn("gpgcheck=1", src)
        self.assertNotIn("gpgcheck=0", src)
        self.assertIn("SERVICE_USER", src)
        self.assertRegex(src, r'SERVICE_USER.*=.*"root"|root.*fail|non-root|must not be root')

    def test_ci_workflow_exists(self):
        wf = ROOT / ".github" / "workflows" / "ci.yml"
        self.assertTrue(wf.exists())
        text = wf.read_text(encoding="utf-8")
        self.assertIn("unittest", text)

    def test_readme_matches_current_build_and_tests(self):
        readme = _read("README.md")
        core = _read("cianet/core.py")
        self.assertNotIn("2.14.2 STABLE", readme)
        self.assertNotIn("79  |", readme)
        self.assertIn("bot_data.db", readme)
        self.assertTrue((ROOT / "LICENSE").exists())
        self.assertIn("BUILD_VERSION", core)

    def test_requirements_have_upper_bounds_or_lock_comment(self):
        src = _read("requirements.txt")
        self.assertIn("bcrypt==4.0.1", src)
        self.assertTrue("telethon>=" in src)


if __name__ == "__main__":
    unittest.main()
