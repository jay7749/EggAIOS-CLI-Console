# SPDX-License-Identifier: Apache-2.0
"""Check all dashboard pages against a running EGG service without creating a task."""
import argparse
import json
import os
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

from check_dashboard import ROOT, ROUTES


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("url", help="Running service, e.g. http://127.0.0.1:8765")
    parser.add_argument("--out", type=Path, default=ROOT / ".local" / "browser-live")
    args = parser.parse_args()
    if urlparse(args.url).hostname != "127.0.0.1" or urlparse(args.url).scheme != "http":
        parser.error("A loopback HTTP endpoint is required.")
    args.out.mkdir(parents=True, exist_ok=True)
    report = {"url": args.url, "created": datetime.now().astimezone().isoformat(), "checks": [], "status": "FAIL"}
    browsers = [Path(os.environ.get(key, ".")) / rel for key, rel in (
        ("PROGRAMFILES", "Google/Chrome/Application/chrome.exe"),
        ("PROGRAMFILES(X86)", "Microsoft/Edge/Application/msedge.exe"))]
    executable = next((str(p) for p in browsers if p.is_file()), None)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=executable)
            page = browser.new_page(viewport={"width": 1440, "height": 930}, locale="zh-TW")
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            health = page.request.get(args.url.rstrip("/") + "/api/health")
            assert health.ok and health.json()["service"] == "EGG AI OS"
            report["version"] = health.json()["version"]
            page.goto(args.url)
            expect(page.locator("#connection")).to_have_text("本機已連線", timeout=60_000)
            report["browser"] = browser.version
            for slug in ROUTES:
                page.locator('#nav a[href="#' + slug + '"]').click()
                expect(page.locator("#nav a[aria-current=page]")).to_have_attribute("href", "#" + slug)
                expect(page.locator("#title")).not_to_be_empty()
                assert page.locator("#page").inner_text().strip()
                assert not page.locator("#notice.error:visible").count()
                report["checks"].append({"page": slug, "status": "PASS"})
            page.locator('#nav a[href="#machines"]').click()
            expect(page.locator("#machine")).to_contain_text("127.0.0.1:")
            page.screenshot(path=args.out / "desktop-live.png")
            page.locator("#theme").click()
            page.set_viewport_size({"width": 390, "height": 844})
            for slug in ROUTES:
                page.locator("#menu").click()
                page.locator('#nav a[href="#' + slug + '"]').click()
                expect(page.locator("#nav a[aria-current=page]")).to_have_attribute("href", "#" + slug)
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), slug
            report["mobile_width"] = 390
            report["mobile_routes"] = len(ROUTES)
            page.locator("#menu").click()
            page.locator('#nav a[href="#quota"]').click()
            expect(page.locator("#quota")).to_contain_text("Codex")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.screenshot(path=args.out / "mobile-live.png")
            assert not errors, errors
            report["status"] = "PASS"
            browser.close()
    finally:
        (args.out / "live-browser.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
        print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()

