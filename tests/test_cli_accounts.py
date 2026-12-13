# SPDX-License-Identifier: Apache-2.0
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from egg import cli_accounts as accounts,providers
from tools import windows_path


class AccountTests(unittest.TestCase):
    def test_user_path_preserves_variable_entries_order_and_duplicates(self):
        raw=r"%USERPROFILE%\工具;C:\Other"
        directory=Path(r"D:\A\.local\bin")
        repaired=windows_path.append_directory(raw,directory)
        self.assertEqual(repaired,raw+";"+str(directory))
        self.assertEqual(windows_path.append_directory(repaired,directory),repaired)
        self.assertEqual(windows_path.append_directory(r'd:\a\.LOCAL\BIN\\',directory),r'd:\a\.LOCAL\BIN\\')

    def test_version_failure_does_not_claim_installed(self):
        with patch.object(providers,"executable",return_value=["grok.exe"]),patch.object(providers,"_check",return_value=(1,"")):
            status=providers.probe("grok")
        self.assertFalse(status["installed"])
        self.assertFalse(status["ready"])

    def test_offline_catalog_and_network_failure_are_distinct(self):
        with patch.object(providers,"_custom_grok_config",return_value=False):
            for msg,expected in [("You are not authenticated.","login_required"),("model refresh failed","unknown")]:
                with patch.object(providers,"_check",return_value=(0,msg+"\n * grok-4.6 (default)")):
                    auth,_,models=providers._membership("grok",["grok.exe"])
                    self.assertEqual((auth,models),(expected,[]))

    def test_google_api_config_precedes_catalog_and_oauth_receipt(self):
        with patch.object(providers,"google_auth_type",return_value="custom"),patch.object(providers,"_check") as cmd:
            self.assertEqual(providers._membership("antigravity",["agy.exe"])[0],"unverified")
            self.assertFalse(providers.oauth_verified("antigravity",["agy.exe"]))
            cmd.assert_not_called()

    def test_official_login_receipt_is_bound_to_binary(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(providers,"PROJECT",Path(tmp)),patch.object(providers,"grok_personal_login",return_value=True):
            exe=Path(tmp)/"test.exe"
            exe.write_bytes(b"test")
            providers.remember_oauth("grok",[str(exe)])
            self.assertTrue(providers.oauth_verified("grok",[str(exe)]))
            record=json.loads(providers._consent_path("grok").read_text())
            self.assertEqual(set(record),{"method","binding"})
            exe.write_bytes(b"different")
            self.assertFalse(providers.oauth_verified("grok",[str(exe)]))

    def test_quota_only_accepts_explicit_remaining_percent(self):
        cases=[
            ("antigravity",(0,"Remaining: 62.5%"),[62.5]),
            ("antigravity",(0,"Used: 12%\nReset in 3 hours"),[]),
            ("grok",(0,'{"weekly":{"remainingPercent":0},"tokens":100}'),[0]),
            ("grok",(0,'{"usage":80,"remaining_percent":150}'),[]),
            ("grok",(1,"Run /usage inside grok instead."),[])]
        for provider,output,expected in cases:
            with self.subTest(provider=provider,output=output),patch.object(providers,"_check",return_value=output):
                self.assertEqual([v["remaining"] for v in providers.official_quota(provider,["test"]) .values()],expected)

    def test_login_success_and_cancel_both_refresh_only_target(self):
        for rc,busy_message in ((0,"已完成會員登入"),(1,"取消或失敗")):
            engine=Mock()
            engine.refresh_provider.return_value={"ready":True}
            actions=accounts.AccountActions(engine)
            proc=Mock()
            proc.wait.return_value=rc
            actions.watch("antigravity",proc)
            engine.refresh_provider.assert_called_once_with("antigravity")
            self.assertFalse(actions.ops["antigravity"]["busy"])
            self.assertIn(busy_message,actions.ops["antigravity"]["message"])

    def test_management_allowlist_and_duplicate_login(self):
        actions=accounts.AccountActions(Mock())
        for provider,op in (("codex","login"),("claude","relogin"),("grok","shell")):
            with self.assertRaises(ValueError):
                actions.action(provider,op)
        with patch.object(accounts,"open_console") as launch,patch.object(accounts.threading,"Thread") as thread:
            actions.action("grok","login")
            actions.action("grok","login")
            launch.assert_called_once_with("grok","login")
            thread.return_value.start.assert_called_once()
