# SPDX-License-Identifier: Apache-2.0
"""Exercise the actual Dashboard controls. --login opens real interactive vendor windows."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
from playwright.sync_api import expect,sync_playwright

ROOT=Path(__file__).resolve().parents[1]
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--port",type=int,required=True)
    p.add_argument("--login",action="store_true")
    args=p.parse_args()
    base=f"http://127.0.0.1:{args.port}"
    report={"time":datetime.now().astimezone().isoformat(),"checks":[]}
    with sync_playwright() as runner:
        browser=runner.chromium.launch(executable_path=str(Path(os.environ["ProgramFiles"])/"Google/Chrome/Application/chrome.exe"))
        page=browser.new_page()
        page.goto(base+"/#quota")
        expect(page.locator("#connection")).to_have_text("本機已連線")
        for provider in ("antigravity","grok"):
            for op in ("install","login","relogin","refresh"):
                expect(page.locator(f'[data-action="cli-{op}"][data-ref="{provider}"]')).to_be_visible()
            for op in (["install","refresh","login"] if args.login else ["install","refresh"]):
                with page.expect_response(lambda r:r.url==f"{base}/api/providers/{provider}/{op}",timeout=95000) as response:
                    page.locator(f'[data-action="cli-{op}"][data-ref="{provider}"]').click()
                assert response.value.ok,response.value.status
                report["checks"].append({"provider":provider,"action":op,"result":response.value.json()})
        browser.close()
    (ROOT/"evidence/account-buttons.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    print(report)
