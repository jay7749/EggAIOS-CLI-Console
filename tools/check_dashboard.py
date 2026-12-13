# SPDX-License-Identifier: Apache-2.0
"""Browser-level contract checks. All requests use a loopback-only fixture server."""
import argparse
import json
import os
import threading
from contextlib import contextmanager
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ROUTES = [
    "chat", "develop", "compare", "tasks", "skills", "search", "memory", "quota",
    "output", "progress", "tests", "machines", "security", "settings",
]


@contextmanager
def fixture_server():
    state = {
        "providers": [{"id": x, "installed": True, "version": "test", "auth": "fixture",
                       "ready": True, "quota": None, "models": []} for x in ("codex", "claude")],
        "tasks": [], "skills": [], "reviews": [], "tests": {"status": "SKIPPED", "checks": []},
        "git": {"head": "test", "status": ""}, "memory": [], "settings": {"timeout": 180},
        "machine": {"name": "瀏覽器測試環境", "platform": "Windows", "port": None, "version": "test"},
    }
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, payload, mime="application/json"):
            body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            route = urlparse(self.path).path
            files = {"/": ("index.html", "text/html; charset=utf-8"), "/web/app.js": ("app.js", "text/javascript"),
                     "/web/style.css": ("style.css", "text/css")}
            if route in files:
                name, mime = files[route]
                self.send((ROOT / "web" / name).read_bytes(), mime)
            elif route == "/api/state":
                self.send(state)
            elif route.startswith("/api/task/"):
                task = next(t for t in state["tasks"] if t["id"] == route.rsplit("/", 1)[1])
                self.send({"task": task, "logs": [
                    {"line": "瀏覽器測試輸出", "agent": "codex", "created": "test"}],
                    "attempts": [], "diff": ""})
            else:
                self.send_error(404)

        def do_POST(self):
            if self.headers.get("X-Egg-Request") != "dashboard":
                self.send_error(403)
                return
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, payload))
            if self.path == "/api/tasks":
                task = {**payload, "id": "test-1", "status": "completed", "created": "test", "result": "fixture"}
                state["tasks"].insert(0, task)
                self.send(task)
            elif self.path == "/api/task/test-1/followup":
                task = {**state["tasks"][0], "id": "test-2", "parent": "test-1", "prompt": payload["prompt"]}
                state["tasks"].insert(0, task)
                self.send(task)
            elif self.path == "/api/settings":
                state["settings"].update(payload)
                self.send(state["settings"])
            elif self.path == "/api/search":
                self.send({"items": [{"full_name": "example/fixture", "description": "<b>保留原文</b>"}]})
            else:
                self.send_error(404)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield "http://127.0.0.1:" + str(server.server_port), requests
        finally:
            server.shutdown()
            thread.join()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / ".local" / "browser-evidence")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    report = {"type": "browser contract using synthetic API fixtures", "created": datetime.now().astimezone().isoformat(),
              "checks": [], "status": "FAIL"}
    candidates = [Path(os.environ[key]) / relative for key, relative in (
        ("PROGRAMFILES", "Google/Chrome/Application/chrome.exe"),
        ("PROGRAMFILES(X86)", "Microsoft/Edge/Application/msedge.exe"),
    ) if key in os.environ]
    executable = next((str(p) for p in candidates if p.is_file()), None)
    try:
        with fixture_server() as (url, requests), sync_playwright() as p:
            browser = p.chromium.launch(executable_path=executable, headless=True)
            report["browser"] = browser.version
            page = browser.new_page(viewport={"width": 1365, "height": 870}, locale="zh-TW")
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.goto(url)
            expect(page.locator("#connection")).to_have_text("本機已連線")
            page.screenshot(path=args.out / "desktop-fixture.png")
            for route in ROUTES:
                page.locator('#nav a[href="#' + route + '"]').click()
                expect(page.locator("#title")).not_to_be_empty()
                assert page.locator("#page").inner_text().strip()
                assert page.locator("#nav a[aria-current=page]").get_attribute("href") == "#" + route
            report["checks"].append("PASS · 14 routes with labelled navigation")
            page.locator("#timeout").fill("240")
            page.get_by_role("button", name="儲存設定").click()
            expect(page.locator("#notice")).to_contain_text("已儲存")
            assert ("/api/settings", {"timeout": 240}) in requests
            page.locator('#nav a[href="#chat"]').click()
            page.locator('[name="prompt"]').fill("繁體中文保留草稿")
            page.locator('#nav a[href="#search"]').click()
            page.locator('[name="github_query"]').fill("fixture")
            page.locator("form button").click()
            expect(page.locator("#github-hits")).to_contain_text("<b>保留原文</b>")
            page.locator('#nav a[href="#chat"]').click()
            expect(page.locator('[name="prompt"]')).to_have_value("繁體中文保留草稿")
            page.locator('[name="agents"][value="codex"]').check()
            page.get_by_role("button", name="送出任務").click()
            expect(page.locator("#detail")).to_be_visible()
            expect(page.locator("#dialog-content")).to_contain_text("瀏覽器測試輸出")
            assert ("/api/tasks", {"prompt": "繁體中文保留草稿", "mode": "chat", "agents": ["codex"],
                                   "scope": [], "depends": []}) in requests
            page.get_by_text("接續這段對話", exact=True).click()
            page.locator('[name="follow_prompt"]').fill("追問測試")
            page.get_by_role("button", name="送出追問").click()
            expect(page.locator("#dialog-content")).to_contain_text("test-2")
            assert ("/api/task/test-1/followup", {"prompt": "追問測試"}) in requests
            page.get_by_role("button", name="查看上一個任務").click()
            expect(page.locator("#dialog-content")).to_contain_text("繁體中文保留草稿")
            page.get_by_role("button", name="關閉", exact=True).click()
            report["checks"].append("PASS · settings, GitHub text rendering, draft, task creation, follow-up, parent history and streamed log view")
            page.locator("#theme").click()
            page.reload()
            expect(page.locator("html")).to_have_attribute("data-theme", "light")
            page.set_viewport_size({"width": 390, "height": 844})
            page.locator("#menu").click()
            page.locator('#nav a[href="#quota"]').click()
            expect(page.locator("#title")).to_have_text("額度管理")
            expect(page.locator("#quota")).to_contain_text("未知")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.screenshot(path=args.out / "mobile-light-fixture.png")
            report["checks"].append("PASS · persisted theme, 390px mobile navigation, quota fallback")
            assert not errors, errors
            report["checks"].append("PASS · no uncaught page errors")
            browser.close()
        report["status"] = "PASS"
    finally:
        (args.out / "dashboard-browser.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

