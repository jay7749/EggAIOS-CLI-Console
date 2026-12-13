# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from egg import providers as p
from tools.antigravity_tier import reported_tier


class AntigravityAccountTests(unittest.TestCase):
    def test_tier_callback_preserves_official_name_only(self):
        payload = {"product":"antigravity", "email":"private@example.invalid", "quota":{}}
        self.assertIsNone(reported_tier(payload))
        self.assertEqual(reported_tier({**payload,"plan_tier":"Antigravity Starter Quota"}), "Antigravity Starter Quota")
        self.assertIsNone(reported_tier({**payload, "plan_tier":payload["email"]}))

    def test_catalog_does_not_imply_google_subscription(self):
        for tier, expected in [(None,None), ("Antigravity Starter Quota",None), ("Google AI Pro","Google AI Pro")]:
            with self.subTest(tier=tier), patch.object(p,"executable",return_value=["agy.exe"]), \
                    patch.object(p,"_check",return_value=(0,"1.5.16")), \
                    patch.object(p,"_membership",return_value=("account_available","",["gemini-test"])), \
                    patch.object(p,"oauth_verified",return_value=True), patch.object(p,"official_quota",return_value={}), \
                    patch.object(p,"google_tier",return_value=tier):
                state=p.probe("antigravity")
                self.assertEqual(state["google_ai_plan"],expected)
                self.assertEqual(state["plan_tier"],tier)
                self.assertIsNone(state["quota"])

    def test_quota_preserves_groups_zero_and_unknown_reset(self):
        data=("Gemini Models\tWeekly Limit Remaining\t0%\t2026-12-01T12:00:00Z\n"
              "Claude and GPT models\tWeekly Limit Remaining\t75%\tunknown")
        with patch.object(p,"_check",return_value=(0,data)) as call:
            readings=list(p.official_quota("antigravity",["agy.exe"]).values())
        argv=call.call_args.args[0]
        settings=json.loads(argv[argv.index("--settings")+1])
        self.assertIs(settings["useG1Credits"],False)
        self.assertIs(settings["disableSlashCommands"],False)
        self.assertEqual(argv[-2:],["--print","/usage"])
        self.assertEqual([v["remaining"] for v in readings],[0,75])
        self.assertEqual([v["group"] for v in readings],["Gemini Models","Claude and GPT models"])
        self.assertEqual(readings[0]["reset"],1796126400)
        self.assertNotIn("reset",readings[1])

    def test_requests_disable_credits_and_treat_slash_text_as_data(self):
        argv, body=p._command("antigravity",["agy.exe"],"/credits","unused")
        self.assertIs(json.loads(argv[argv.index("--settings")+1])["useG1Credits"],False)
        self.assertIn("--disable-slash-commands",argv)
        self.assertEqual(json.loads(body)["message"]["content"],"/credits")

    def test_ambiguous_method_does_not_override_enterprise(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(Path,"home",return_value=Path(temp)):
            folder=Path(temp)/".gemini/antigravity-cli"
            (folder/"cache").mkdir(parents=True)
            (folder/"settings.json").write_text('{"auth":{"type":"oauth-personal"}}')
            (folder/"cache/acp-auth-state.json").write_text('{"methodId":"oauth-business"}')
            self.assertFalse(p.oauth_verified("antigravity",["agy.exe"]))

    def test_expired_quota_never_uses_other_sessions_observations(self):
        state=dict(id="antigravity",ready=True,models=["current"],checked_at=time.time()-400,
                   quota_windows={"weekly":{"remaining":100}})
        with patch.dict(p.OBSERVED_MODELS,antigravity={"previous"}):
            live=p.latest(state)
        self.assertEqual(live["models"],["current"])
        self.assertIsNone(live["quota"])
