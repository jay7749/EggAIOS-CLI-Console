# SPDX-License-Identifier: Apache-2.0
"""Validate a specific reviewed acceptance fixture in the active Dashboard using Chrome."""
import argparse
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,required=True)
    parser.add_argument("--task",required=True,help="Awaiting review for acceptance/workflow.json")
    args=parser.parse_args()
    base=f"http://127.0.0.1:{args.port}"
    report={"status":"FAIL","checks":[],"task":args.task,"created":datetime.now().astimezone().isoformat()}
    out=ROOT/"evidence/browser-actions.json"
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=str(Path(os.environ["ProgramFiles"])/"Google/Chrome/Application/chrome.exe"))
        page=browser.new_page(locale="zh-TW")
        errors=[]
        page.on("pageerror",lambda err:errors.append(str(err)))
        page.on("dialog",lambda dialog:dialog.accept())
        def api(path):
            res=page.request.get(base+"/api/"+path)
            assert res.ok
            return res.json()
        def nav(name):
            page.locator(f'#nav a[href="#{name}"]').click()
        def check(name):
            report["checks"].append({"name":name,"status":"PASS"})
            out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
        try:
            page.goto(base)
            expect(page.locator("#connection")).to_have_text("本機已連線")
            detail=api("task/"+args.task)
            assert detail["task"]["scope"]==["acceptance/workflow.json"] and detail["task"]["status"]=="awaiting_review"
            reviewed=next(a for a in detail["attempts"] if a["phase"]=="diff-review" and a["ok"])
            proposal=next(a for a in detail["attempts"] if a["phase"]=="proposal")
            repo=Path(api("state")["git"]["directory"])
            def git(*argv):
                return subprocess.check_output(["git","-C",str(repo),*argv],encoding="utf8").strip()
            assert git("rev-parse","HEAD")==proposal["base"]
            assert git("diff","--name-only",proposal["base"],proposal["commit"])=="acceptance/workflow.json"
            assert json.loads(git("show",proposal["commit"]+":acceptance/workflow.json"))=={"verified":True}
            report.update(proposal=proposal["commit"],source_task=proposal.get("source_task"),reviewer=reviewed["agent"])
            check("reverified saved commit, allowed path and exact expected JSON")
            nav("tasks")
            page.locator(f'#all-tasks [data-ref="{args.task}"]').click()
            expect(page.locator("#dialog-content")).to_contain_text("verified")
            page.locator('#dialog-content [data-action="merge"]').click()
            expect(page.locator('#dialog-content [data-action="revert"]')).to_be_visible(timeout=15000)
            assert git("rev-parse","HEAD")==proposal["commit"]
            check("browser merge after independent review")
            page.locator('#dialog-content [data-action="revert"]').click()
            expect(page.locator("#dialog-content")).to_contain_text("已回復",timeout=15000)
            assert api("task/"+args.task)["task"]["status"]=="reverted"
            assert not git("diff","--name-only",proposal["base"],"HEAD")
            report["revert_commit"]=git("rev-parse","HEAD")
            check("browser revert and matching baseline tree")
            page.locator("#close-detail").click()
            nav("search")
            page.locator('[name="github_query"]').fill("repo:vercel-labs/skills")
            page.locator("#github-search button").click()
            expect(page.locator("#github-hits")).to_contain_text("vercel-labs/skills",timeout=25000)
            check("browser public GitHub repository search")
            nav("skills")
            pin=json.loads((ROOT/"SKILLS_REGISTRY.json").read_text(encoding="utf8"))["reviewed_external"][0]
            for name in ("repo","path","ref"):
                page.locator(f'#skill-review [name="{name}"]').fill(pin["commit" if name=="ref" else name])
            page.locator("#skill-review button").click()
            expect(page.locator("#skill-review-result")).to_contain_text("APPROVED",timeout=60000)
            expect(page.locator("#installed")).to_contain_text(pin["path"].split("/")[-1])
            check("browser quarantine review and installation of pinned documentation skill")
            nav("tests")
            with page.expect_response(lambda r:r.url.endswith("/api/verify"),timeout=240000) as verification:
                page.locator('[data-action="verify"]').click()
            results=verification.value.json()
            assert results["status"]=="PASS",results["summary"]
            report["verification"]=results["summary"]
            check("browser verification ran isolated real test suite")
            assert not errors,errors
            report["status"]="PASS"
        finally:
            browser.close()
            out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    print(report)


if __name__=="__main__":
    main()

