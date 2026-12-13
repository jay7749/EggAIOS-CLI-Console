# SPDX-License-Identifier: Apache-2.0
"""Offline behavior checks plus real Windows child-process cancellation/timeout."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from egg import providers as p


class ProviderTests(unittest.TestCase):
    def test_keys_and_endpoint_overrides_are_never_inherited(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test", "ANTHROPIC_BASE_URL": "test",
                                     "GEMINI_API_KEY": "test", "XAI_API_KEY": "test",
                                     "AGY_ADC_AUTH": "test", "NODE_OPTIONS": "test"}):
            self.assertFalse(set(p.child_env()) & {"OPENAI_API_KEY", "ANTHROPIC_BASE_URL", "GEMINI_API_KEY",
                                                   "XAI_API_KEY", "AGY_ADC_AUTH", "NODE_OPTIONS"})

    def test_authenticated_api_account_is_not_membership(self):
        with patch.object(p, "_check", return_value=(0, '{"loggedIn":true,"authMethod":"api_key"}')):
            self.assertNotEqual(p._membership("claude", ["unused"])[0], "subscription")
        with patch.object(p, "_check", return_value=(0, "Logged in using API key")):
            self.assertNotEqual(p._membership("codex", ["unused"])[0], "subscription")

    def test_quota_block_precedes_inference(self):
        with patch.object(p, "probe", return_value={"ready": True, "quota": 0}):
            r = p.run("codex", "x", ".", threading.Event(), 5, print)
            self.assertEqual(r["error"], "quota")

    def test_grok_offline_catalog_is_not_evidence_of_login(self):
        with patch.object(p, "_custom_grok_config", return_value=False), patch.object(
                p, "_check", return_value=(0, "You are not authenticated.\nAvailable models:\n  * grok-test")):
            self.assertEqual(p._membership("grok", ["unused"])[0], "login_required")

    def test_cli_parsers(self):
        samples = [
            ("codex", [{"type":"thread.started", "thread_id":"codex-session"},
                       {"type":"item.completed", "item":{"type":"agent_message","text":"answer"}},
                       {"type":"turn.completed","usage":{"input_tokens":2}}]),
            ("claude", [{"type":"result", "result":"answer","session_id":"test",
                         "usage":{"input_tokens":2}}]),
            ("antigravity", [{"event":"result","result":{"response":"answer","conversation_id":"test",
                            "status":"SUCCESS","usage":{"input_tokens":2}}}]),
            ("gemini", [{"type":"init","session_id":"test"},{"type":"message","role":"assistant","content":"answer"},
                        {"type":"result","stats":{"input_tokens":2}}]),
            ("grok", [{"type":"result","result":"answer","session_id":"test","usage":{"input_tokens":2}}]),
        ]
        for provider, events in samples:
            with self.subTest(provider=provider):
                result = p._base()
                for evt in events:
                    p._parse(provider, evt, result)
                self.assertEqual(result["text"], "answer")
                self.assertTrue(result["session"])
                self.assertEqual(result["usage"]["input_tokens"], 2)

    def test_malformed_antigravity_result_is_not_an_answer(self):
        r = p._base()
        self.assertIsNone(p._parse("antigravity", {"event":"result","result":"unexpected"}, r))
        self.assertEqual(r["text"], "")

    def test_catalog_without_membership_attestation_is_blocked(self):
        with patch.object(p, "executable", return_value=["grok.exe"]), patch.object(
                p, "_check", return_value=(0,"grok 1.0.92")), patch.object(
                p, "_membership", return_value=("account_available","",["grok-x"])), patch.object(
                p, "_has_consent", return_value=False):
            self.assertFalse(p.probe("grok")["ready"])

    def test_preflight_process_observes_task_timeout(self):
        slow = [sys.executable, "-c", "import time;time.sleep(30)"]
        with patch.object(p, "executable", return_value=slow):
            started = time.monotonic()
            result = p.run("grok","hi",".",threading.Event(),0.4,print)
            self.assertEqual(result["error"], "timeout")
            self.assertLess(time.monotonic()-started, 3)

    def test_model_answer_not_interpreted_as_provider_fault(self):
        result = p._base()
        p._parse("claude", {"type":"result","result":"Network error: permission denied"}, result)
        self.assertIsNone(result["error"])

    def test_structured_failure(self):
        result = p._base()
        p._parse("codex", {"type":"turn.failed","error":{"message":"Usage limit reached"}}, result)
        self.assertEqual(result["error"], "quota")
        for message, error in [("authentication required","auth"),("permission denied","permission"),
                               ("network unavailable","network"),("segmentation fault","crash"),
                               ("bad command","execution")]:
            self.assertEqual(p._classify(message), error)

    def test_process_tree_cancel_and_timeout(self):
        child = "import time;time.sleep(60)"
        runner = ("import pathlib,subprocess,sys,time;"
                  "p=subprocess.Popen([sys.executable,'-c',sys.argv[1]]);"
                  "pathlib.Path('pid').write_text(str(p.pid));time.sleep(60)")
        for mode in ("cancelled", "timeout"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as folder:
                stop = threading.Event()
                timer = threading.Timer(0.6, stop.set)
                if mode == "cancelled":
                    timer.start()
                result = p._stream([sys.executable, "-c", runner, child], "", folder, stop,
                                   time.monotonic() + (5 if mode == "cancelled" else 0.7),
                                   "codex", lambda message: None)
                timer.cancel()
                self.assertEqual(result["error"], mode)
                pid = int((Path(folder)/"pid").read_text())
                if os.name == "nt":
                    import ctypes
                    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
                    kernel.OpenProcess.restype = ctypes.c_void_p
                    handle = kernel.OpenProcess(0x100000, False, pid)
                    if handle:
                        try:
                            self.assertEqual(kernel.WaitForSingleObject(ctypes.c_void_p(handle), 2000), 0)
                        finally:
                            kernel.CloseHandle(ctypes.c_void_p(handle))

    def test_manual_login_and_cancellation_do_not_start_cli(self):
        with patch.object(p, "_stream", side_effect=AssertionError("must not launch")):
            stop = threading.Event()
            stop.set()
            self.assertEqual(p.run("claude","hello",".", stop,5,print)["error"], "cancelled")
            with patch.object(p, "probe", return_value={"ready":False,"auth":"login_required","detail":"login"}):
                self.assertEqual(p.run("antigravity","hi",".",threading.Event(),5,print)["error"], "auth")

