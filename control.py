# SPDX-License-Identifier: Apache-2.0
"""Windows entry point for a single loopback instance and recoverable local releases."""
import argparse
import json
import msvcrt
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parent
LOCAL=ROOT/".local"
STATE=LOCAL/"state"
RUNTIME=LOCAL/"service.json"


def request(path,body=None):
    data=json.loads(RUNTIME.read_text(encoding="utf8"))
    port=data["port"]
    if not isinstance(port,int) or not 8776<=port<=8825:
        raise ValueError("無效的服務埠號")
    req=urllib.request.Request(f"http://127.0.0.1:{port}/api/{path}",
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type":"application/json","X-Egg-Request":"dashboard"})
    with urllib.request.urlopen(req,timeout=2) as res:
        return json.load(res)


def active():
    try:
        return request("health").get("service")=="EGG AI OS"
    except (OSError,ValueError,KeyError):
        return False


def serve():
    import uvicorn
    from egg import providers,skills
    from egg.engine import Engine
    from egg.server import create_app
    LOCAL.mkdir(exist_ok=True)
    with (LOCAL/"service.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            raise SystemExit("EGG service is already starting or running")
        sock=socket.socket()
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        for port in range(8776,8826):
            try:
                sock.bind(("127.0.0.1",port))
                break
            except OSError:
                continue
        else:
            raise SystemExit("No available loopback port")
        token=secrets.token_urlsafe(32)
        engine=Engine(STATE,providers,skills)
        if not engine.store.rows("SELECT id FROM memory LIMIT 1"):
            engine.store.remember("專案需求","以官方 CLI 和現有會員授權在 Windows A 電腦協作。B 電腦僅規劃。")
            engine.store.remember("架構決策","會員狀態由 CLI 驗證。每個 Agent 使用獨立 Git 工作樹，開發提案經檢閱再合併。")
            engine.store.remember("開發規則",(ROOT/"AGENTS.md").read_text(encoding="utf8"))
        app=create_app(engine,port,token,lambda:setattr(server,"should_exit",True))
        server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=port,access_log=False,log_level="warning"))
        engine.store.export("../service.json",{"pid":os.getpid(),"port":port,"token":token})
        try:
            server.run(sockets=[sock])
        finally:
            engine.close()
            sock.close()
            RUNTIME.unlink(missing_ok=True)


def start():
    if not active():
        LOCAL.mkdir(exist_ok=True)
        with (LOCAL/"service.log").open("ab") as log:
            proc=subprocess.Popen([sys.executable,str(ROOT/"control.py"),"serve"],cwd=ROOT,
                stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(120):
            if active():
                break
            if proc.poll() not in (None,0) and not RUNTIME.exists():
                raise SystemExit("Startup failed; see .local/service.log")
            time.sleep(.5)
        else:
            raise SystemExit("Startup timed out; see .local/service.log")
    print("http://127.0.0.1:"+str(request("health")["port"]))


def stop():
    if not active():
        print("EGG service is stopped.")
        return
    data=json.loads(RUNTIME.read_text(encoding="utf8"))
    request("shutdown",{"token":data["token"]})
    for _ in range(120):
        if not RUNTIME.exists():
            print("EGG service stopped.")
            return
        time.sleep(.25)
    raise SystemExit("Shutdown pending; see .local/service.log")


def git(*args):
    from egg.workspace import clean_git_env
    if not (ROOT/".git").exists():
        raise SystemExit("backup/update/rollback need a Git checkout (git clone); this folder is a plain ZIP extract.")
    return subprocess.check_output(["git","-c","core.hooksPath=NUL","-C",str(ROOT),*args],encoding="utf8",
        env=clean_git_env()).strip()


def backup():
    folder=LOCAL/"backups"/(datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    folder.mkdir(parents=True,exist_ok=False)
    git("bundle","create",str(folder/"EggAIOS.bundle"),"HEAD","--tags")
    git("bundle","verify",str(folder/"EggAIOS.bundle"))
    git("archive","--format=zip","-o",str(folder/"source.zip"),"HEAD")
    if (STATE/"egg.db").exists():
        with sqlite3.connect(STATE/"egg.db") as src, sqlite3.connect(folder/"memory.sqlite") as dst:
            src.backup(dst)
    (folder/"commit.txt").write_text(git("rev-parse","HEAD")+"\n",encoding="utf8")
    print(folder)
    return folder


def switch(tag,rollback=False):
    history=LOCAL/"previous-release.txt"
    if git("status","--porcelain"):
        raise SystemExit("Working tree is dirty; commit local changes before switching releases.")
    current=git("rev-parse","HEAD")
    if rollback and history.exists():
        target=history.read_text().strip()
    else:
        tags=git("tag","--list","v*","--sort=-version:refname").splitlines()
        if not tags:
            raise SystemExit("No local release tag.")
        if tag and tag not in tags:
            raise SystemExit("Unknown local release tag.")
        distinct=[t for t in tags if git("rev-parse",t+"^{commit}")!=current]
        if rollback and not distinct:
            folder=backup()
            restore=folder/"restored"
            subprocess.run(["git","clone","--no-local",str(folder/"EggAIOS.bundle"),str(restore)],check=True)
            print("Independent recovery checkout:",restore)
            return
        target=git("rev-parse",(tag or (distinct[0] if rollback else tags[0]))+"^{commit}")
    if current==target:
        print("Already on the selected release:",current)
        return
    backup()
    running=active()
    if running:
        stop()
    git("switch","--detach",target)
    try:
        subprocess.run([sys.executable,str(ROOT/"control.py"),"verify"],cwd=ROOT,check=True)
        if running:
            start()
    except BaseException:
        if running and active():
            stop()
        git("switch","--detach",current)
        if running:
            start()
        raise
    history.write_text(current,encoding="ascii")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["start","serve","stop","backup","update","rollback","verify"])
    parser.add_argument("tag",nargs="?")
    args=parser.parse_args()
    if args.action=="verify":
        from tools.verify import verify_project
        report=verify_project()
        target=STATE/"verification.json"
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
        print(report["status"],report["summary"])
        for item in report["checks"]:
            if item["status"]=="FAIL":
                print(item)
        sys.exit(0 if report["status"]=="PASS" else 1)
    elif args.action in ("update","rollback"):
        switch(args.tag,args.action=="rollback")
    else:
        globals()[args.action]()

