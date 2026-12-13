# SPDX-License-Identifier: Apache-2.0
"""Interactive vendor authentication runs in its own console. Only status crosses into the UI."""
import ctypes

import subprocess
import sys
import threading
import time

from . import providers
from tools import install_clis

COMMANDS={"antigravity":"agy.exe","grok":"grok.exe"}
AUTH_ARGS={"antigravity":["acp","--login"],"grok":["login","--oauth"]}


def trusted_cli(provider):
    cmd=providers.executable(provider)
    if not cmd:
        raise ValueError("找不到已驗證的官方 CLI；請先點選安裝 CLI")
    return cmd[0]


def interactive_login(provider,action):
    ctypes.windll.kernel32.SetConsoleTitleW(("Google Antigravity" if provider=="antigravity" else "xAI Grok Build")+" | EGG AI OS")
    exe=trusted_cli(provider)
    env=providers.child_env()
    env.pop("CI",None)
    directory=providers.PROJECT/".local"/"account-console"/provider
    directory.mkdir(parents=True,exist_ok=True)
    # The background service has no stdin. Explicit console devices also work when
    # it was started by double-clicking START.cmd with all standard handles redirected.
    with open("CONIN$","rb",buffering=0) as keyboard, open("CONOUT$","wb",buffering=0) as screen:
        def vendor(args):
            return subprocess.run([exe,*args],cwd=directory,env=env,stdin=keyboard,
                                  stdout=screen,stderr=screen).returncode
        if provider=="grok" and action=="relogin":
            state,_,_=providers._membership(provider,[exe])
            if state=="account_available" and vendor(["logout"]):
                return 1
        if vendor(AUTH_ARGS[provider]):
            return 1
    # A successful login command attests to the route, not to an account tier.
    # The backend still requires a live, authenticated model catalog before routing.
    providers.remember_oauth(provider,[exe])
    return 0


def open_console(provider,action):
    trusted_cli(provider)
    return subprocess.Popen([sys.executable,"-m","egg.cli_accounts",provider,action],
                            cwd=providers.ROOT,env=providers.child_env(),close_fds=True,
                            creationflags=subprocess.CREATE_NEW_CONSOLE)


class AccountActions:
    def __init__(self,engine):
        self.engine=engine
        self.lock=threading.RLock()
        self.ops={}
        self.next_poll={}

    def mark(self,provider,busy,message):
        with self.lock:
            self.ops[provider]={"busy":busy,"message":message}
            self.next_poll[provider]=time.monotonic()+90

    def action(self,provider,action):
        if provider not in COMMANDS or action not in {"install","login","relogin","refresh"}:
            raise ValueError("不支援的 CLI 操作")
        with self.lock:
            if self.ops.get(provider,{}).get("busy"):
                return dict(self.ops[provider])
            self.mark(provider,True,"正在處理 CLI 操作")
        try:
            if action in ("login","relogin"):
                child=open_console(provider,action)
                message = ("請在 Google 頁面複製授權碼，貼到「Google Antigravity | EGG AI OS」終端的游標處並按 Enter。"
                           if provider == "antigravity" else "請在 xAI 開啟的瀏覽器完成帳戶授權。")
                self.mark(provider,True,message+"控制中心會自動更新。")
                threading.Thread(target=self.watch,args=(provider,child),daemon=True).start()
            else:
                if action=="install":
                    install_clis.install_native([COMMANDS[provider]])
                state=self.engine.refresh_provider(provider)
                message=state["detail"] if action=="refresh" else "已驗證官方 CLI 並檢查使用者 PATH；請從開始功能表重新開啟 CMD"
                self.mark(provider,False,message)
        except (OSError,subprocess.SubprocessError,ValueError) as exc:
            self.mark(provider,False,"操作失敗，請檢查安裝位置與官方發行版本")
            raise ValueError(self.ops[provider]["message"]+"（"+type(exc).__name__+"）") from exc
        return dict(self.ops[provider])

    def watch(self,provider,child):
        try:
            rc=child.wait()
            with providers.OBSERVATION_LOCK:
                providers.QUOTA_READINGS.pop(provider,None)
            state=self.engine.refresh_provider(provider)
            if rc:
                message="官方登入已取消或失敗；已重新查詢目前登入狀態"
            elif state["ready"]:
                message="已完成會員登入並重新查詢模型與額度"
            else:
                message="官方登入視窗已結束；"+state["detail"]
        except Exception:
            message="登入後狀態查詢失敗，可點選重新偵測"
        self.mark(provider,False,message)

    def snapshot(self):
        # Also notice sign-in/out performed outside the dashboard. Only these two
        # providers are polled, and opening the page never launches a login.
        with self.lock:
            for key in COMMANDS:
                due=self.next_poll.setdefault(key,time.monotonic()+90)
                if not self.ops.get(key,{}).get("busy") and time.monotonic()>=due:
                    self.next_poll[key]=time.monotonic()+90
                    threading.Thread(target=self.engine.refresh_provider,args=(key,),daemon=True).start()
            return {k:dict(v) for k,v in self.ops.items()}


if __name__=="__main__":
    if len(sys.argv)!=3 or sys.argv[1] not in COMMANDS or sys.argv[2] not in ("login","relogin"):
        raise SystemExit(2)
    raise SystemExit(interactive_login(*sys.argv[1:]))
