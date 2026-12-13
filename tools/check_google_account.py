# SPDX-License-Identifier: Apache-2.0
"""Refresh the live Agent connection card and compare it with the local backend."""
import json
import os
from pathlib import Path
from datetime import datetime
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    port = json.loads((ROOT/".local/service.json").read_bytes())["port"]
    base = f"http://127.0.0.1:{int(port)}"
    output = ROOT/"evidence/antigravity-account"
    output.mkdir(exist_ok=True)
    with sync_playwright() as runner:
        chrome = Path(os.environ["ProgramFiles"])/"Google/Chrome/Application/chrome.exe"
        browser = runner.chromium.launch(executable_path=str(chrome))
        page = browser.new_page(viewport={"width":1440,"height":960}, locale="zh-TW")
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base+"/#chat")
        card = page.locator("#providers [data-google-account]")
        expect(card).to_be_visible()
        def current():
            return next(p for p in page.request.get(base+"/api/state").json()["providers"] if p["id"]=="antigravity")
        before = current()
        with page.expect_response(lambda res: res.url==base+"/api/providers/antigravity/refresh", timeout=90000) as event:
            page.locator('#providers [data-action="cli-refresh"][data-ref="antigravity"]').click()
        assert event.value.ok and not event.value.json()["busy"]
        state = current()
        assert state["auth"]=="official_oauth" and state["checked_at"]>before["checked_at"]
        assert state["models"] and state["quota_windows"]
        label = card.locator("dt", has_text="Google AI 會員方案").locator("xpath=following-sibling::dd[1]")
        expect(label).to_have_text(state.get("google_ai_plan") or "無法取得")
        expect(card).to_contain_text(state.get("plan_tier") or "無法取得")
        for model in state["models"]:
            expect(card).to_contain_text(model)
        for window in state["quota_windows"].values():
            expect(card).to_contain_text(f"剩餘 {window['remaining']:g}%")
            if window.get("reset"):
                text = page.evaluate("(t)=>new Date(t*1000).toLocaleString('zh-TW',{timeZone:'Asia/Taipei',hour12:false})",window["reset"])
                expect(card).to_contain_text(text,timeout=15000)
        expect(card).to_contain_text("禁止購買或使用")
        for width in [1440,390]:
            page.set_viewport_size({"width":width,"height":900})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            card.evaluate("el => el.scrollIntoView({block:'start'})")
            card.screenshot(path=output/f"connection-{width}.png")
        assert not errors
        report = {k:state.get(k) for k in ("version","auth","plan_tier","google_ai_plan","models","quota_windows","checked_at")}
        report.update(result="PASS",browser=browser.version,widths=[1440,390],verified_refresh=True,
                      captured=datetime.now().astimezone().isoformat(timespec="seconds"))
        (output/"live.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
        browser.close()
        print("PASS real account card, scoped refresh, desktop and mobile")


if __name__=="__main__":
    main()
