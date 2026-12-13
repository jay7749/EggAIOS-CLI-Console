# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from egg.engine import Engine
from egg.server import create_app
from egg.workspace import git, valid_path


class Providers:
    IDS=["codex","claude"]
    def __init__(self):
        self.responses={}
        self.ready=True
        self.seen=[]
        self.barrier=None

    def probe(self,agent):
        return dict(id=agent,ready=self.ready,auth="fixture",models=[],quota=None,installed=True)

    def run(self,agent,prompt,cwd,cancel,timeout,on_line):
        self.seen.append((agent,prompt,cwd))
        if self.barrier and len(self.seen)<=2:
            self.barrier.wait(timeout=5)
        on_line("fixture event")
        value=self.responses.get(agent,"fixture reply")
        if value=="wait":
            cancel.wait(5)
            value=("cancelled","stopped")
        if isinstance(value,tuple):
            return dict(ok=False,error=value[0],text=value[1],session=None,usage={})
        return dict(ok=True,error=None,text=value,session="test",usage={"input_tokens":4})


class Skills:
    def select(self,prompt):
        return [{"name":"fixture","body":"Use test evidence"}]

    def snapshot(self):
        return []

    def action(self,data):
        return {"reviews":[]}


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)
        self.provider=Providers()
        self.engine=Engine(Path(self.temp.name),self.provider,Skills())
        self.addCleanup(self.engine.close)

    def wait(self,ident):
        deadline=time.monotonic()+12
        while time.monotonic()<deadline:
            task=self.engine.store.task(ident)
            with self.engine.lock:
                if ident not in self.engine.jobs and task["status"] not in {"queued","waiting","running"}:
                    return task
            time.sleep(.03)
        self.fail("Task did not finish")

    def launch(self,**kwargs):
        task=self.engine.submit(dict(prompt="測試",**kwargs))
        return self.wait(task["id"])

    def test_plain_chat_keeps_workspace_verification_out_of_model_instructions(self):
        self.provider.IDS=[*self.provider.IDS,"antigravity"]
        task=self.launch(agents=["antigravity"])
        self.assertEqual(task["status"],"completed")
        prompt=self.provider.seen[0][1]
        self.assertIn("請勿執行指令或存取檔案",prompt)
        self.assertNotIn(str(self.provider.seen[0][2]),prompt)
        self.assertTrue(self.engine.store.detail(task["id"])["attempts"][0]["head"])

    def test_quota_checkpoint_fallback_and_handoff(self):
        self.provider.responses["codex"]=("quota","progress saved")
        t=self.launch()
        self.assertEqual(t["status"],"completed")
        detail=self.engine.store.detail(t["id"])
        self.assertEqual([a["agent"] for a in detail["attempts"]],["codex","claude"])
        self.assertIn("progress saved",self.provider.seen[-1][1])
        self.assertNotEqual(self.provider.seen[0][2],self.provider.seen[1][2])
        folder=self.engine.store.path/"runs"/t["id"]
        self.assertTrue((folder/"checkpoint.json").exists())
        self.assertEqual(json.loads((folder/"handoff.json").read_text(encoding="utf8"))["task"]["result"],"fixture reply")
        self.assertIn("fixture",detail["attempts"][0]["skills"])

    def test_one_broken_probe_keeps_other_membership_available(self):
        def partial(agent):
            if agent=="codex":
                raise OSError("fixture")
            return dict(id=agent,ready=True,auth="fixture",installed=True)
        self.provider.probe=partial
        statuses=self.engine.refresh()
        self.assertEqual(statuses[0]["auth"],"unknown")
        self.assertEqual(self.launch()["status"],"completed")
        self.assertEqual(self.provider.seen[0][0],"claude")

    def test_unavailable_pause_retry(self):
        self.provider.ready=False
        self.engine.refresh()
        t=self.launch()
        self.assertEqual(t["status"],"paused")
        self.provider.ready=True
        self.engine.refresh()
        new=self.engine.operation(t["id"],"retry")
        self.assertEqual(self.wait(new["id"])["parent"],t["id"])

    def test_parallel_debate_independence_and_synthesis(self):
        self.provider.barrier=threading.Barrier(2)
        t=self.launch(mode="debate")
        a=self.engine.store.detail(t["id"])["attempts"]
        self.assertEqual(t["status"],"completed")
        self.assertEqual(len({v["cwd"] for v in a}),4)
        self.assertEqual([v["phase"] for v in a][-2:],["critique","synthesis"])

    def test_parallel_quota_uses_distinct_reserve(self):
        self.provider.IDS=["codex","claude","grok"]
        self.engine.refresh()
        self.provider.responses["codex"]=("quota","stopped")
        t=self.launch(mode="compare")
        self.assertEqual(t["status"],"completed")
        self.assertIn("## grok",t["result"])
        self.assertIn("## claude",t["result"])
        self.assertTrue((self.engine.store.path/"runs"/t["id"]/"checkpoint.json").is_file())

    def test_independent_review(self):
        t=self.launch(mode="review")
        a=self.engine.store.detail(t["id"])["attempts"]
        self.assertEqual([v["phase"] for v in a],["author","review"])
        self.assertNotEqual(a[0]["agent"],a[1]["agent"])

    def test_cancel_running(self):
        self.provider.responses["codex"]="wait"
        t=self.engine.submit({"prompt":"wait"})
        self.engine.operation(t["id"],"cancel")
        self.assertEqual(self.wait(t["id"])["status"],"cancelled")

    def test_review_diff_dependencies_and_conflict(self):
        self.provider.responses["codex"]='{"files":{"a.json":"{}"}}'
        a=self.launch(mode="develop",scope=["a.json"])
        b=self.launch(mode="develop",scope=["a.json"])
        self.assertEqual(a["status"],"awaiting_review")
        self.assertFalse((self.engine.work.base/"a.json").exists())
        self.assertIn("+{}",self.engine.store.detail(a["id"])["diff"])
        dependent=self.engine.submit({"prompt":"follow","depends":[a["id"]]})
        self.assertEqual(dependent["status"],"waiting")
        self.assertEqual(self.engine.operation(a["id"],"merge")["status"],"merged")
        self.assertEqual(self.wait(dependent["id"])["status"],"completed")
        with self.assertRaises(ValueError):
            self.engine.operation(b["id"],"merge")
        self.assertEqual((self.engine.work.base/"a.json").read_text(),"{}")
        self.assertIn("diff-review",[a["phase"] for a in self.engine.store.detail(a["id"])["attempts"]])
        self.assertEqual(self.engine.operation(a["id"],"revert")["status"],"reverted")
        self.assertFalse((self.engine.work.base/"a.json").exists())

    def test_retry_review_reuses_exact_proposal(self):
        self.provider.responses={"codex":'{"files":{"a.json":"{}"}}',"claude":("timeout","deadline")}
        t=self.launch(mode="develop",scope=["a.json"])
        self.assertEqual(t["status"],"failed")
        self.provider.responses["claude"]="reviewed"
        retry=self.wait(self.engine.operation(t["id"],"retry")["id"])
        self.assertEqual(retry["status"],"awaiting_review")
        self.assertEqual(retry["branch"],t["branch"])
        self.assertEqual([a[0] for a in self.provider.seen],["codex","claude","claude"])
        self.assertEqual(self.engine.store.detail(retry["id"])["diff"],self.engine.store.detail(t["id"])["diff"])

    def test_failing_validation_preserves_diff(self):
        self.provider.responses["codex"]='{"files":{"a.py":"def broken("}}'
        t=self.launch(mode="develop",scope=["a.py"])
        d=self.engine.store.detail(t["id"])
        self.assertEqual(t["status"],"failed")
        self.assertEqual(d["attempts"][-1]["checks"][0]["status"],"FAIL")
        self.assertIn("def broken(",d["diff"])

    def test_out_of_scope_not_written(self):
        self.provider.responses["codex"]='{"files":{"elsewhere.py":"pass"}}'
        t=self.launch(mode="develop",scope=["ok.py"])
        self.assertEqual(t["status"],"failed")
        self.assertFalse((self.provider.seen[0][2]/"elsewhere.py").exists())
        for name in ["../bad.py","D:/bad.py",".git/config.txt","COM1.txt","path\\a.py","x:stream.py"]:
            with self.subTest(name=name),self.assertRaises(ValueError):
                valid_path(name)

    def test_detect_native_worktree_change_before_proposal(self):
        run=self.provider.run
        def unexpected(agent,prompt,cwd,cancel,timeout,on_line):
            (cwd/"README.md").write_text("Fixture change",encoding="utf8")
            return run(agent,prompt,cwd,cancel,timeout,on_line)
        self.provider.run=unexpected
        t=self.launch(agents=["codex"])
        self.assertEqual(t["status"],"failed")
        attempt=self.engine.store.detail(t["id"])["attempts"][0]
        self.assertEqual(attempt["error"],"permission")
        self.assertIn("Fixture change",attempt["unexpected_diff"])
        self.assertNotIn("Fixture change",(self.engine.work.base/"README.md").read_text(encoding="utf8"))

    def test_origin_host_and_admin_boundary(self):
        client=TestClient(create_app(self.engine,8776,"secret",lambda:None),base_url="http://127.0.0.1:8776")
        headers={"X-Egg-Request":"dashboard"}
        self.assertEqual(client.get("/api/state").status_code,200)
        self.assertEqual(client.get("/api/state",headers={"host":"elsewhere.local"}).status_code,403)
        self.assertEqual(client.post("/api/settings",json={"timeout":30}).status_code,403)
        self.assertEqual(client.post("/api/settings",json={"timeout":30},headers={**headers,"Origin":"http://elsewhere.invalid"}).status_code,403)
        self.assertEqual(client.post("/api/settings",json={"timeout":30},headers=headers).status_code,200)
        self.assertEqual(client.post("/api/shutdown",json={"token":"wrong"},headers=headers).status_code,403)

