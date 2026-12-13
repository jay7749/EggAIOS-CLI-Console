# SPDX-License-Identifier: Apache-2.0
import json
import os
import platform
import secrets
import threading
import urllib.parse
import urllib.request
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT=Path(__file__).resolve().parents[1]


def create_app(engine,port,stop_token,stop):
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    store=engine.store
    from .cli_accounts import AccountActions
    accounts=AccountActions(engine)
    verify_lock=threading.Lock()
    host=f"127.0.0.1:{port}"

    @app.middleware("http")
    async def local_only(request,call_next):
        if request.headers.get("host")!=host or request.headers.get("origin") not in (None,"http://"+host):
            return JSONResponse({"detail":"僅接受本機同源請求"},403)
        if request.method not in {"GET","HEAD"}:
            if request.headers.get("x-egg-request")!="dashboard" or request.headers.get("content-type","").split(";")[0]!="application/json":
                return JSONResponse({"detail":"需要 Dashboard 同源 JSON 請求"},403)
            try:
                if int(request.headers.get("content-length","0"))>131072:
                    return JSONResponse({"detail":"請求過大"},413)
            except ValueError:
                return JSONResponse({"detail":"無效的長度"},400)
            if request.headers.get("transfer-encoding"):
                return JSONResponse({"detail":"需要固定長度"},400)
        response=await call_next(request)
        response.headers.update({"Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
            "Referrer-Policy":"no-referrer","Content-Security-Policy":
            "default-src 'self'; connect-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
        return response

    @app.exception_handler(ValueError)
    async def invalid(request,exc):
        return JSONResponse({"detail":str(exc)},400)

    @app.get("/")
    def index():
        return FileResponse(ROOT/"web/index.html")

    @app.get("/api/health")
    def health():
        return {"service":"EGG AI OS","version":(ROOT/"VERSION").read_text().strip(),"port":port}

    def test_report():
        f=store.path/"verification.json"
        if not f.is_file():
            f=ROOT/"evidence/verification.json"
        return json.loads(f.read_text(encoding="utf8")) if f.exists() else {"status":"SKIPPED","checks":[]}

    @app.get("/api/state")
    def state():
        return {"providers":engine.provider_states(),"provider_ops":accounts.snapshot(),"tasks":store.tasks(),"skills":engine.skills.snapshot(),
            "memory":store.rows("SELECT * FROM memory ORDER BY id DESC LIMIT 150"),"machine":{
            "name":platform.node(),"platform":platform.platform(),"port":port,"version":health()["version"]},
            "settings":{"timeout":store.setting("timeout",180)},"tests":test_report(),"git":engine.work.status_or_error(),
            "reviews":engine.skills.action({"op":"reviews"}).get("reviews",[])}

    @app.post("/api/tasks")
    def submit(data:dict):
        return engine.submit(data)

    @app.get("/api/task/{ident}")
    def detail(ident:str):
        return store.detail(ident)

    @app.post("/api/task/{ident}/followup")
    def followup(ident:str,data:dict):
        parent=store.task(ident)
        if parent["status"] not in {"completed","merged","awaiting_review"}:
            raise ValueError("請等待上一個回覆完成")
        return engine.submit({"mode":"chat","prompt":data.get("prompt"),"agents":parent["agents"][:1]},parent=ident)

    @app.post("/api/task/{ident}/{op}")
    def task_op(ident:str,op:str):
        return engine.operation(ident,op)

    @app.post("/api/skills")
    def skills(data:dict):
        if any(not isinstance(v,str) for v in data.values()):
            raise ValueError("Skill Center 欄位需要文字")
        try:
            return engine.skills.action(data)
        except OSError as exc:
            raise ValueError(f"技能來源或儲存作業失敗：{exc}") from exc

    @app.post("/api/memory")
    def memory(data:dict):
        kind,body=data.get("kind"),data.get("body")
        if not isinstance(kind,str) or not 0<len(kind)<=64 or not isinstance(body,str) or not 0<len(body.strip())<=12000:
            raise ValueError("請填寫類別及紀錄內容")
        store.remember(kind,body.strip())
        return {"ok":True}

    @app.post("/api/settings")
    def settings(data:dict):
        value=data.get("timeout")
        if type(value)!=int or not 10<=value<=1800:
            raise ValueError("逾時時間需介於 10 與 1800 秒")
        store.configure("timeout",value)
        return {"timeout":value}

    @app.post("/api/providers/{provider}/{action}")
    def account_action(provider:str,action:str):
        return accounts.action(provider,action)

    @app.post("/api/refresh")
    def refresh():
        return {"providers":engine.refresh()}

    @app.post("/api/search")
    def search(data:dict):
        q=data.get("query")
        if not isinstance(q,str) or not 1<=len(q.strip())<=200:
            raise ValueError("請輸入 1–200 字的查詢")
        url="https://api.github.com/search/repositories?"+urllib.parse.urlencode({"q":q,"per_page":12})
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"EGG-AI-OS"}),timeout=12) as r:
                rows=json.load(r)["items"]
        except (OSError,KeyError) as exc:
            raise ValueError(f"GitHub 查詢失敗：{exc}") from exc
        return {"items":[{k:r.get(k) for k in ("full_name","html_url","description","license","stargazers_count","updated_at")} for r in rows]}

    @app.post("/api/verify")
    def verify():
        import subprocess
        import sys
        if not verify_lock.acquire(blocking=False):
            raise ValueError("驗證已在執行")
        try:
            run=subprocess.run([sys.executable,"-m","tools.verify"],cwd=ROOT,capture_output=True,timeout=240)
            if run.returncode not in (0,1) or not run.stdout:
                raise ValueError("驗證程序未產生報告")
            report=json.loads(run.stdout.decode("utf8"))
            store.export("verification.json",report)
            store.remember("測試",f"{report['status']} · {report['created']} · {report['summary']}")
            return report
        finally:
            verify_lock.release()

    @app.post("/api/shutdown")
    def shutdown(data:dict):
        token=data.get("token","")
        if not isinstance(token,str) or not secrets.compare_digest(token,stop_token):
            return JSONResponse({"detail":"無效的管理憑證"},403)
        stop()
        return {"ok":True}

    app.mount("/web",StaticFiles(directory=ROOT/"web"),name="web")
    return app

