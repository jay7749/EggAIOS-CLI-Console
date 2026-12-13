# SPDX-License-Identifier: Apache-2.0
"""Submit a subscription-backed independent review using the real browser form."""
import argparse
import json
import os
import time
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

ROOT=Path(__file__).resolve().parents[1]
if __name__=="__main__":
    args=argparse.ArgumentParser()
    args.add_argument("--port",type=int,required=True)
    base=f"http://127.0.0.1:{args.parse_args().port}"
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=str(Path(os.environ["ProgramFiles"])/"Google/Chrome/Application/chrome.exe"))
        page=browser.new_page(locale="zh-TW")
        page.goto(base+"/#develop")
        expect(page.locator("#connection")).to_have_text("本機已連線")
        page.locator('[name="mode"]').select_option("review")
        page.locator('[name="scope"]').fill("README.md")
        page.locator('[name="prompt"]').fill("驗收雙 AI 審查：依提供的 README 內容，用一句繁中說明工作區用途。審查者也只需一句。")
        page.locator('[name="lead"]').select_option("claude")
        for ident in ("claude","codex"):
            page.locator(f'[name="agents"][value="{ident}"]').check()
        with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/tasks")) as submitted:
            page.locator("#compose button[type=submit]").click()
        task=submitted.value.json()
        expect(page.locator("#detail")).to_be_visible()
        for _ in range(420):
            detail=page.request.get(base+"/api/task/"+task["id"]).json()
            if detail["task"]["status"] not in {"waiting","queued","running"}:
                break
            time.sleep(1)
        assert detail["task"]["status"]=="completed",detail["task"]["result"]
        assert [(a["agent"],a["phase"]) for a in detail["attempts"]]==[("claude","author"),("codex","review")]
        expect(page.locator("#dialog-content")).to_contain_text(detail["task"]["result"][:20],timeout=12000)
        report={"status":"PASS","source":"real browser form and membership CLIs","id":task["id"],
                "answer":detail["task"]["result"],"attempts":[{"agent":a["agent"],"phase":a["phase"],"usage":a["usage"]} for a in detail["attempts"]]}
        (ROOT/"evidence/browser-review.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf8")
        print(report["status"])
        browser.close()

