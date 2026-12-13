# SPDX-License-Identifier: Apache-2.0
"""Explicit operator test using two already logged-in subscription CLIs and the local service."""
import argparse
import json
import time
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def run(base):
    headers={"X-Egg-Request":"dashboard","Content-Type":"application/json"}
    def api(endpoint,data=None):
        body=None if data is None else json.dumps(data).encode()
        request=urllib.request.Request(base+"/api/"+endpoint,data=body,headers=headers)
        with urllib.request.urlopen(request,timeout=240) as r:
            return json.load(r)

    def wait(task):
        end=time.monotonic()+480
        while time.monotonic()<end:
            detail=api("task/"+task["id"])
            if detail["task"]["status"] not in {"running","queued","waiting"}:
                return detail
            time.sleep(1)
        raise TimeoutError(task["id"])

    def summary(detail):
        return {"id":detail["task"]["id"],"status":detail["task"]["status"],
                "result":detail["task"]["result"][:450],"diff":detail["diff"][:800],
                "attempts":[{k:a[k] for k in ("agent","phase","ok","error","usage","skills","checks","commit") if k in a}
                            for a in detail["attempts"]],"log_count":len(detail["logs"])}
    report={}
    def save():
        (ROOT/"evidence/live-workflows.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    providers=api("state")["providers"]
    if not all(any(p["id"]==name and p["ready"] for p in providers) for name in ["codex","claude"]):
        raise ValueError("Real membership tests require Codex and Claude")
    specs={
        "compare":("使用 egg-multi-agent 驗收整合。請只回答 EGG_COMPARE_OK。",[]),
        "develop":('使用 egg-auto-testing 做本機驗收。在 acceptance/workflow.json 寫入單一 JSON 物件，欄位 verified 值為 true。',["acceptance/workflow.json"]),
        "debate":("使用 egg-multi-agent 比較 SQLite 和文字檔保存任務狀態的差異，每次作答限兩句。",[])}
    tasks={mode:api("tasks",dict(prompt=prompt,mode=mode,scope=scope,agents=["codex","claude"]))
           for mode,(prompt,scope) in specs.items()}
    for mode,t in tasks.items():
        detail=wait(t)
        report[mode]=summary(detail)
        save()
        if mode=="develop" and detail["task"]["status"]=="awaiting_review":
            if not any(a["phase"]=="diff-review" and a["ok"] for a in detail["attempts"]):
                raise ValueError("Missing independent review")
            if not any(a.get("checks") and all(c["status"]=="PASS" for c in a["checks"]) for a in detail["attempts"]):
                raise ValueError("JSON acceptance check missing")
            from egg.workspace import git
            tree=Path(next(a["cwd"] for a in detail["attempts"] if a["phase"]=="answer"))
            if json.loads((tree/"acceptance/workflow.json").read_text(encoding="utf8"))!={"verified":True}:
                raise ValueError("Unexpected proposal")
            if git(tree,"diff","--name-only","HEAD^","HEAD")!="acceptance/workflow.json":
                raise ValueError("Unexpected changed files")
            report["merge"]=api(f"task/{t['id']}/merge",{})["status"]
            report["revert"]=api(f"task/{t['id']}/revert",{})["status"]
            save()
    chat=wait(api("tasks",{"mode":"chat","agents":["claude"],"prompt":"這是聊天記憶驗收，本輪代號為 JADE-71。只回覆此代號。"}))
    report["chat"]=summary(chat)
    save()
    if chat["task"]["status"]=="completed":
        follow=wait(api("task/"+chat["task"]["id"]+"/followup",{"prompt":"上一輪給你的代號是什麼？只回覆代號。"}))
        report["followup"]=summary(follow)
        report["recall_verified"]="JADE-71" in follow["task"]["result"]
        save()
    expected={"compare":"completed","develop":"awaiting_review","debate":"completed","chat":"completed","followup":"completed"}
    report["status"]="PASS" if all(report.get(k,{}).get("status")==v for k,v in expected.items()) and report.get("revert")=="reverted" and report.get("recall_verified") else "FAIL"
    save()
    print(report["status"],[(k,r.get("status")) for k,r in report.items() if isinstance(r,dict)])
    return report["status"]=="PASS"


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,required=True)
    args=parser.parse_args()
    raise SystemExit(0 if run(f"http://127.0.0.1:{args.port}") else 1)

