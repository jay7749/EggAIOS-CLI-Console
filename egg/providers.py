# SPDX-License-Identifier: Apache-2.0
"""Subscription-first CLI adapters. Only sanitized provider events leave the process boundary."""
from __future__ import annotations

import json
import hashlib
from functools import lru_cache
from contextvars import ContextVar
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
from datetime import datetime
from pathlib import Path

IDS = ["codex", "claude", "antigravity", "gemini", "grok"]
ROOT = Path(__file__).resolve().parents[1]
# Managed development worktrees share only the project's pinned executables.
PROJECT = ROOT.parent.parent if ROOT.parent.name == ".local" else ROOT
BIN = PROJECT / ".local" / "bin"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
OBSERVED_MODELS: dict[str, set[str]] = {}
OBSERVATION_LOCK = threading.Lock()
QUOTA_READINGS = {}
RUN_BUDGET = ContextVar("provider_run_budget", default=None)


class _Stopped(Exception):
    pass


def _check_budget():
    budget = RUN_BUDGET.get()
    if budget and (budget[0].is_set() or time.monotonic() >= budget[1]):
        raise _Stopped("cancelled" if budget[0].is_set() else "timeout")


def child_env():
    names = {
        "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PROGRAMFILES",
        "PROGRAMFILES(X86)", "PROGRAMDATA", "USERPROFILE", "HOME", "HOMEDRIVE",
        "HOMEPATH", "LOCALAPPDATA", "APPDATA", "TEMP", "TMP", "PATH", "PATHEXT",
        "PROCESSOR_ARCHITECTURE", "USERNAME", "LANG", "LC_ALL", "NUMBER_OF_PROCESSORS",
    }
    env = {k: v for k, v in os.environ.items() if k.upper() in names}
    env.update(CI="1", NO_COLOR="1", DISABLE_AUTOUPDATER="1")
    return env


@lru_cache(maxsize=16)
def _verified_native(path,name,size,mtime):
    from tools.install_clis import PACKAGES,validate,validate_publisher
    publisher,_,digest=PACKAGES[name]
    try:
        if Path(path)==BIN/name:
            validate(Path(path),publisher,digest)
        else:
            validate_publisher(Path(path),publisher)
        return True
    except (OSError,ValueError,subprocess.SubprocessError):
        return False


def executable(provider):
    if provider not in IDS:
        raise ValueError("未知的 CLI")
    if provider == "gemini":
        js = BIN / "gemini/node_modules/@google/gemini-cli/bundle/gemini.js"
        node = shutil.which("node.exe" if os.name == "nt" else "node")
        return [node, str(js)] if js.is_file() and node else []
    name = {"antigravity": "agy"}.get(provider, provider)
    name += ".exe" if os.name == "nt" else ""
    pinned = BIN / name
    if provider in ("antigravity","grok") and os.name=="nt":
        from tools.windows_path import cmd_path
        actual=pinned if pinned.is_file() else Path(cmd_path(name.removesuffix(".exe")) or ".")
        if actual.suffix.lower()!=".exe" or not actual.is_file():
            return []
        stat=actual.stat()
        return [str(actual)] if _verified_native(str(actual),name,stat.st_size,stat.st_mtime_ns) else []
    found = str(pinned) if pinned.is_file() else shutil.which(name)
    return [found] if found else []


def _check(argv, timeout=7, cwd=None):
    process = None
    try:
        _check_budget()
        process = subprocess.Popen(argv, cwd=cwd or (BIN.parent if BIN.parent.exists() else ROOT),
                                   env=child_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, creationflags=FLAGS, start_new_session=os.name != "nt")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            _check_budget()
            try:
                out, _ = process.communicate(timeout=0.12)
                return process.returncode, out.decode("utf-8", "replace")
            except subprocess.TimeoutExpired:
                continue
        return 124, ""
    except OSError:
        return 127, ""
    finally:
        if process:
            _terminate(process)
            process.communicate()


def _classify(message, code=1):
    patterns = (
        ("quota", r"quota.{0,28}(exceed|exhaust|limit|deplet)|usage.limit|out of credits|hit your limit|weekly limit|session limit reached"),
        ("auth", r"unauthori[sz]ed|authenticat|not logged in|please sign in|login required|invalid_grant|401\b"),
        ("permission", r"permission|forbidden|access.denied|not permitted|403\b"),
        ("network", r"econn|dns|network|timed out|connection (?:reset|refused)|service unavailable|bad gateway|failed to connect"),
        ("crash", r"\bpanic\b|segmentation fault|unhandled exception"),
    )
    for category, pattern in patterns:
        if re.search(pattern, message, re.I):
            return category
    return "crash" if code < 0 or code >= 0xC0000000 else "execution"


def _json(raw, default=None):
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return default


def _membership(provider, cmd):
    """Return auth, reason, catalog. All status checks are non-inference commands."""
    if provider == "codex":
        rc, raw = _check(cmd + ["login", "status"])
        catalog = []
        cached = Path.home() / ".codex/models_cache.json"
        if cached.is_file() and cached.stat().st_size < 8_000_000:
            obj = _json(cached.read_text(encoding="utf-8"), {}) or {}
            catalog = [m["slug"] for m in obj.get("models", []) if m.get("visibility") == "list" and m.get("slug")]
        if rc == 0 and "logged in using chatgpt" in raw.lower():
            return "subscription", "已驗證 ChatGPT 登入；模型目錄來自 CLI 快取", catalog
        return "login_required", "需要使用 ChatGPT 登入 Codex CLI", []
    if provider == "claude":
        rc, raw = _check(cmd + ["--safe-mode", "--restricted", "auth", "status"])
        info = _json(raw, {}) or {}
        if (not rc and info.get("loggedIn") and info.get("authMethod") == "claude.ai"
                and info.get("apiProvider") == "firstParty" and info.get("subscriptionType")):
            with OBSERVATION_LOCK:
                catalog = sorted(OBSERVED_MODELS.get(provider, ()))
            return "subscription", "已驗證 Claude 會員；模型列表記錄本次啟動後實際使用的模型", catalog
        return "login_required", "需要使用 Claude 會員登入", []
    if provider == "gemini":
        rc, raw = _check(cmd + ["models", "-o", "json"])
        catalog = _json(raw, []) if not rc else []
        return ("unsupported_subscription", "Gemini CLI 已停止服務個人、Pro 與 Ultra 會員。Google 會員請使用 Antigravity。",
                [v["id"] for v in (catalog or []) if isinstance(v, dict) and v.get("id")])
    if provider=="antigravity" and google_auth_type() not in ("","oauth-personal"):
        return "unverified","Google 設定的授權來源非個人 OAuth 或無法驗證；會員推論未啟用",[]
    if provider == "grok" and _custom_grok_config():
        return "unverified", "偵測到 Grok 自訂或受管理設定，尚未能驗證會員計費來源", []
    rc, raw = _check(cmd + ["models"])
    if re.search(r"not authenticated|please sign in|no auth credentials|authentication required", raw, re.I):
        return "login_required", "請先在本機 CLI 完成官方會員登入", []
    if rc != 0 or re.search(r"failed to fetch|refresh failed|cached models|offline mode",raw,re.I):
        return "unknown", "模型清單無法由官方服務驗證，請檢查網路並重新偵測", []
    if provider == "grok":
        catalog = re.findall(r"^\s*[*-]\s+(grok-[\w.-]+)", raw, re.M)
    else:
        catalog = re.findall(r"^\s*((?:gemini|claude|gpt)-[\w.-]+)(?:\s|$)", raw, re.M)
    if catalog:
        return "account_available", "官方 CLI 已回傳帳號模型目錄", list(dict.fromkeys(catalog))
    return "unknown", "未取得可辨識的登入及模型資料", []


def _custom_grok_config():
    folder = Path.home() / ".grok"
    for name in ("config.toml", "managed_config.toml", "requirements.toml"):
        path = folder / name
        if not path.is_file():
            continue
        try:
            if path.stat().st_size > 65536:
                return True
            cfg = tomllib.loads(path.read_text(encoding="utf-8-sig"))
            marketplace = cfg.get("marketplace", {})
            if set(cfg) - {"marketplace"} or not isinstance(marketplace, dict):
                return True
            if set(marketplace) - {"default_skills_installs_purged", "official_marketplace_auto_installed", "sources"}:
                return True
            official = {"name": "xAI Official", "git": "https://github.com/xai-org/plugin-marketplace.git"}
            if marketplace.get("sources", []) not in ([], [official]):
                return True
        except (TypeError, ValueError, OSError):
            return True
    return False


def _consent_stamp(provider, cmd):
    """Bind the operator's declaration to the CLI build and observable profile/config changes."""
    profile = Path.home()
    files = ([profile / ".gemini/antigravity-cli/settings.json"]
             if provider == "antigravity" else [profile / ".grok/config.toml"])
    marks = []
    for path in [Path(cmd[0]), *files]:
        if path.exists():
            stat = path.stat()
            marks.append((str(path), stat.st_size, stat.st_mtime_ns))
    return hashlib.sha256(json.dumps(marks).encode()).hexdigest()


def _consent_path(provider):
    return PROJECT / ".local" / "membership" / (provider + ".json")


def _has_consent(provider, cmd):
    try:
        document = json.loads(_consent_path(provider).read_text(encoding="utf-8"))
        return (0 <= time.time() - document["at"] < 12 * 3600
                and document["binding"] == _consent_stamp(provider, cmd))
    except (OSError, KeyError, TypeError, ValueError):
        return False


def remember_oauth(provider,cmd):
    """Save evidence of a completed official login, never its tokens or browser URL."""
    target=_consent_path(provider)
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile("w",encoding="utf8",dir=target.parent,delete=False) as f:
        json.dump(dict(method="official_oauth",binding=_consent_stamp(provider,cmd)),f)
    os.replace(f.name,target)


def google_auth_type():
    directory = Path.home()/".gemini/antigravity-cli"
    path = directory/"settings.json"
    try:
        settings=json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
        if settings.get("modelProvider"):
            return "custom"
        configured = str((settings.get("auth") or {}).get("type") or "")
        if configured and configured != "oauth-personal":
            return configured
        active = directory/"cache/acp-auth-state.json"
        if active.is_file():
            return str(json.loads(active.read_bytes()).get("methodId") or "unknown")
        return configured
    except (OSError,ValueError,AttributeError):
        return "unknown"


def oauth_verified(provider,cmd):
    if provider=="antigravity":
        kind=google_auth_type()
        if kind:
            return kind=="oauth-personal"
    elif provider == "grok":
        # The CLI stores several sign-in methods. Read only the method associated
        # with the official host, never return account identifiers or credentials.
        if not grok_personal_login():
            return False
    try:
        record=json.loads(_consent_path(provider).read_text(encoding="utf8"))
        return record.get("method")=="official_oauth" and record["binding"]==_consent_stamp(provider,cmd)
    except (OSError,ValueError,KeyError,TypeError):
        return False


def grok_personal_login():
    path = Path.home() / ".grok/auth.json"
    try:
        if path.stat().st_size > 512_000:
            return False
        data = json.loads(path.read_bytes())
        from urllib.parse import urlsplit
        if not isinstance(data, dict) or len(data) != 1:
            return False
        address, profile = next(iter(data.items()))
        issuer, _, client_id = address.partition("::")
        parsed = urlsplit(issuer)
        return (parsed.scheme == "https" and parsed.netloc == "auth.x.ai"
                and isinstance(profile, dict) and profile.get("auth_mode") == "oidc"
                and issuer == profile.get("oidc_issuer") and client_id == profile.get("oidc_client_id"))
    except (ValueError, OSError, TypeError):
        return False


def confirm_membership(provider):
    if provider not in ("antigravity", "grok") or not sys.stdin.isatty():
        raise SystemExit("請在本機互動終端執行 confirm antigravity 或 confirm grok")
    cmd = executable(provider)
    if not cmd or _membership(provider, cmd)[0] != "account_available":
        raise SystemExit("請先完成個人會員登入。來源無法檢查時不開放推論。")
    print("請在官方帳號頁確認目前 CLI 使用既有個人會員，關閉超額付費、額外點數及自動儲值。")
    print("Google Cloud 專案、企業代付、ADC 或 API 金鑰不能使用此確認。切換帳號前請執行 revoke。")
    if input("完成確認後輸入 MEMBERSHIP ONLY，有效時間 12 小時：") != "MEMBERSHIP ONLY":
        raise SystemExit("未建立確認紀錄")
    target = _consent_path(provider)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=target.parent, delete=False) as f:
        json.dump(dict(at=time.time(), binding=_consent_stamp(provider, cmd)), f)
    os.replace(f.name, target)
    print("已記錄人工會員來源確認。")


def _codex_quota(cmd):
    """Ask the installed CLI for its own rate-limit windows, without a model turn."""
    proc = subprocess.Popen(cmd + ["--no-daemon", "app-server", "--stdio"], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=child_env(),
                            cwd=BIN.parent if BIN.parent.exists() else ROOT,
                            creationflags=FLAGS, start_new_session=os.name != "nt")
    inbox = queue.SimpleQueue()
    def receive():
        for line in proc.stdout:
            inbox.put(_json(line))
        inbox.put(None)
    thread = threading.Thread(target=receive, daemon=True)
    thread.start()
    def send(obj):
        proc.stdin.write(json.dumps(obj).encode() + b"\n")
        proc.stdin.flush()
    def reply(expected, deadline):
        while time.monotonic() < deadline:
            _check_budget()
            try:
                obj = inbox.get(timeout=0.1)
            except queue.Empty:
                continue
            if obj is None:
                break
            if obj.get("id") == expected:
                return obj.get("result") or {}
        return {}
    try:
        deadline = time.monotonic() + 5
        send({"id": 1, "method": "initialize", "params": {"clientInfo": {
            "name": "egg_ai_os", "title": "EGG AI OS", "version": "1"}}})
        if not reply(1, deadline):
            return {}
        send({"method": "initialized"})
        send({"id": 2, "method": "account/rateLimits/read", "params": {}})
        snapshot = reply(2, deadline).get("rateLimits") or {}
        windows = {}
        for key in ("primary", "secondary"):
            window = snapshot.get(key) or {}
            used = window.get("usedPercent")
            if type(used) is int and 0 <= used <= 100:
                windows[key] = dict(remaining=100-used, reset=window.get("resetsAt"),
                                    minutes=window.get("windowDurationMins"))
        return windows
    except (OSError, ValueError, queue.Empty):
        return {}
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            _terminate(proc)
        thread.join(timeout=2)
        proc.stdout.close()


def google_settings(**overrides):
    return json.dumps({**overrides, "modelProvider": "", "useG1Credits": False})


def google_tier(cmd):
    """Observe the official TUI status line without sending a prompt or altering the profile."""
    if os.name != "nt":
        return None
    try:
        with tempfile.TemporaryDirectory(prefix="egg-tier-", ignore_cleanup_errors=True) as scratch:
            folder = Path(scratch)
            result = folder/"tier.txt"
            wrapper = folder/"read-tier.cmd"
            wrapper.write_text('@echo off\n"%EGG_TIER_PYTHON%" -I "%EGG_TIER_HELPER%"\n', encoding="ascii")
            env = child_env()
            env.pop("CI", None)
            env.update(EGG_TIER_PYTHON=sys.executable, EGG_TIER_RESULT=str(result),
                       EGG_TIER_HELPER=str(ROOT/"tools/antigravity_tier.py"))
            settings = google_settings(statusLine={"type":"command","command":"call read-tier.cmd","enabled":True},
                                       title={"enabled": False})
            hidden = subprocess.STARTUPINFO()
            hidden.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            hidden.wShowWindow = 0
            proc = subprocess.Popen(cmd + ["--settings", settings], env=env, cwd=folder, close_fds=True,
                                    creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=hidden)
            try:
                deadline = time.monotonic() + 12
                while proc.poll() is None and time.monotonic() < deadline:
                    if result.is_file():
                        return result.read_text(encoding="utf8")
                    time.sleep(.15)
            finally:
                _terminate(proc)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def official_quota(provider,cmd):
    args=(["usage","--json"] if provider=="grok" else
          ["--settings",google_settings(disableSlashCommands=False, statusLine={"enabled":False}),"--print","/usage"])
    code,raw=_check(cmd+args,timeout=15)
    if code:
        return {}
    windows={}
    def number(value):
        return type(value) in (int,float) and 0<=value<=100
    def read(obj,label):
        if isinstance(obj,list):
            for i,item in enumerate(obj):
                read(item,f"{label} {i+1}")
        if not isinstance(obj,dict):
            return
        for field in ("remainingPercent","remaining_percent","remainingPercentage","remaining_percentage"):
            if number(obj.get(field)):
                windows[label]={"remaining":obj[field]}
                break
        for key,item in obj.items():
            if isinstance(item,(dict,list)) and re.fullmatch(r"[\w -]{1,48}",key):
                read(item,key if label=="plan" else label+" "+key)
    read(_json(raw), "plan")
    if provider=="antigravity" and not windows:
        for line in raw.splitlines():
            fields = line.split("\t")
            if (len(fields) in (3, 4) and re.fullmatch(r"[\w &()-]{1,64}", fields[0])
                    and re.fullmatch(r"[\w -]{1,48} Remaining", fields[1], re.I)
                    and re.fullmatch(r"\d+(?:\.\d+)?%", fields[2])):
                remaining = float(fields[2][:-1])
                if number(remaining):
                    window = {"remaining": remaining, "group":fields[0], "period":fields[1],
                              "label": f"{fields[0]} · {fields[1]}"}
                    try:
                        reset = datetime.fromisoformat(fields[3] if len(fields)==4 else "")
                        if reset.tzinfo:
                            window["reset"] = int(reset.timestamp())
                    except (ValueError, OverflowError, OSError):
                        pass
                    windows[window["label"]] = window
                continue
            match=re.search(r"(?<![-\d.])(\d+(?:\.\d+)?)\s*%\s*(?:remaining|left)\b|\bremaining\s*[:=]?\s*(\d+(?:\.\d+)?)\s*%",line,re.I)
            if match:
                remaining=float(match.group(1) or match.group(2))
                if number(remaining):
                    windows[f"quota {len(windows)+1}"]={"remaining":remaining}
    return windows


def _quota(provider, cmd):
    now = time.time()
    with OBSERVATION_LOCK:
        when, windows = QUOTA_READINGS.get(provider, (0, {}))
    if provider in ("codex","grok","antigravity") and now - when >= 120:
        windows = _codex_quota(cmd) if provider=="codex" else official_quota(provider,cmd)
        when = now
        with OBSERVATION_LOCK:
            QUOTA_READINGS[provider] = (when, windows)
    return {k: v for k, v in windows.items()
            if (v.get("reset") or now + 1) > now and now - when < 300}


def probe(provider, include_tier=True):
    cmd = executable(provider)
    status = dict(id=provider, installed=bool(cmd), version=None, auth="unavailable",
                  ready=False, models=[], quota=None, detail="尚未安裝")
    if provider in ("antigravity","grok"):
        from tools.windows_path import cmd_path
        name="agy" if provider=="antigravity" else "grok"
        resolved=cmd_path(name)
        selected=Path(cmd[0]).resolve() if cmd else None
        status.update(command=name,exe_path=str(selected) if selected else None,cmd_path=resolved,
                      path_matches=bool(selected and resolved and Path(resolved)==selected))
    if cmd:
        rc, version = _check(cmd + ["--version"])
        if rc or not version.strip():
            status.update(installed=False,detail="執行檔存在，但 CLI 版本查詢失敗", auth="unknown")
            return status
        if provider in ("antigravity","grok") and not re.search(r"\b\d+\.\d+\.\d+\b",version):
            status.update(installed=False,detail="官方執行檔未回傳可辨識的版本",auth="unknown")
            return status
        auth, detail, models = _membership(provider, cmd)
        if auth == "account_available":
            if oauth_verified(provider,cmd):
                auth,detail="official_oauth","官方會員 OAuth 已驗證；實際方案與額度依帳戶回報"
            elif _has_consent(provider, cmd):
                auth, detail = "subscription_attested", "官方帳號可用；會員來源由操作者於近 12 小時內確認"
            else:
                auth, detail = "unverified", "帳號可用；請點選會員登入，以官方 OAuth 確認使用來源"
        if auth=="login_required" and provider in ("antigravity","grok"):
            with OBSERVATION_LOCK:
                QUOTA_READINGS.pop(provider,None)
        status.update(version=version.strip().splitlines()[-1], auth=auth, ready=auth in ("subscription", "subscription_attested","official_oauth"),
                      detail=detail, models=models)
        if status["ready"]:
            if provider == "antigravity":
                tier = google_tier(cmd) if include_tier else None
                status["plan_tier"] = tier
                status["google_ai_plan"] = tier if tier and re.fullmatch(r"Google AI (Plus|Pro|Ultra)(?: \([^()]+\))?", tier, re.I) else None
                windows = official_quota(provider, cmd)
                status["checked_at"] = int(time.time())
            else:
                windows = _quota(provider, cmd)
            status["quota_windows"] = windows
            status["quota"] = min((w["remaining"] for w in windows.values()), default=None)
    return status


def latest(state):
    """Expose only observed quota windows, including events received after the last probe."""
    snap=dict(state)
    provider=state["id"]
    now=time.time()
    if provider == "antigravity":
        # Keep the model catalog, tier and quota from this account's same probe.
        valid = {k:v for k,v in state.get("quota_windows",{}).items()
                 if now - state.get("checked_at",0) < 300 and (v.get("reset") or now+1) > now}
        snap.update(quota_windows=valid, quota=min((w["remaining"] for w in valid.values()), default=None))
        return snap
    with OBSERVATION_LOCK:
        sampled,reading=QUOTA_READINGS.get(provider,(0,{}))
        observed=sorted(OBSERVED_MODELS.get(provider,()))
    if state["ready"]:
        valid={k:v for k,v in reading.items() if now-sampled<300 and (v.get("reset") or now+1)>now}
        snap.update(quota_windows=valid,quota=min((w["remaining"] for w in valid.values()),default=None))
        if observed:
            snap["models"]=list(dict.fromkeys([*state["models"],*observed]))
    return snap


def _base():
    return dict(ok=False, error=None, text="", session=None, usage={}, model=None, detail="")


def _parse(provider, evt, result):
    """Consume one JSON event. Avoid streaming init records, account fields, or tool arguments."""
    kind = evt.get("type") or evt.get("event")
    if not isinstance(kind, str):
        return None
    if kind == "rate_limit_event" and provider == "claude":
        info = evt.get("rate_limit_info") or {}
        windows = {}
        for key, window in (info.get("unifiedWindows") or {}).items():
            utilization = window.get("utilization")
            if type(utilization) in (int, float) and 0 <= utilization <= 1:
                windows[key] = dict(remaining=round(100 * (1 - utilization), 3), reset=window.get("resetsAt"))
        with OBSERVATION_LOCK:
            QUOTA_READINGS[provider] = (time.time(), windows)
    sid = evt.get("session_id") or evt.get("thread_id")
    if isinstance(sid, str) and re.fullmatch(r"[\w.-]{1,128}", sid):
        result["session"] = sid
    if isinstance(evt.get("model"), str):
        result["model"] = evt["model"][:120]
    body = evt
    if provider == "antigravity" and kind == "result":
        body = evt.get("result") or {}
    if not isinstance(body, dict):
        return None
    if provider == "antigravity":
        sid = body.get("conversation_id")
        if isinstance(sid, str) and re.fullmatch(r"[\w.-]{1,128}", sid):
            result["session"] = sid
    usage = body.get("usage") or body.get("stats") or {}
    if isinstance(usage, dict):
        result["usage"].update({k: v for k, v in usage.items()
                                if type(v) in (int, float) and v >= 0})
    if kind in ("error", "turn.failed") or body.get("is_error") or str(body.get("status")).lower() == "error":
        message = json.dumps(body.get("error") or body.get("result") or body.get("message") or body.get("subtype") or "", ensure_ascii=False)
        result["error"] = _classify(message)
        if provider == "antigravity" and result["error"] == "permission":
            result["detail"] = "Antigravity 回報權限不足，請檢查此任務是否要求操作工具或存取工作區"
        return kind
    answer = None
    if kind == "item.completed" and evt.get("item", {}).get("type") == "agent_message":
        answer = evt["item"].get("text")
    elif kind == "result":
        if provider == "antigravity":
            answer = body.get("response")
        elif isinstance(body.get("result"), str):
            answer = body["result"]
    elif kind == "message" and evt.get("role") == "assistant":
        chunk = evt.get("content")
        if isinstance(chunk, str):
            result["text"] += chunk
            return chunk
    elif kind == "assistant":
        content = (evt.get("message") or {}).get("content", [])
        if isinstance(content, list):
            answer = "".join(v.get("text", "") for v in content if isinstance(v, dict) and v.get("type") == "text")
    if isinstance(answer, str) and answer:
        previous = result["text"]
        result["text"] = answer
        return answer if answer != previous else None
    return kind


def _command(provider, cmd, prompt, scratch):
    if provider == "codex":
        return cmd + ["--no-daemon", "-a", "never", "exec", "--ignore-user-config", "--ignore-rules",
                      "--disable", "apps", "--disable", "plugins", "--disable", "hooks",
                      "--disable", "shell_tool", "--disable", "multi_agent", "-c", 'web_search="disabled"',
                      "-s", "read-only", "--ephemeral", "--json", "-"], prompt
    if provider == "claude":
        return cmd + ["-p", "--safe-mode", "--restricted", "--tools", "", "--strict-mcp-config",
                      "--no-session-persistence", "--output-format", "stream-json", "--verbose"], prompt
    if provider == "antigravity":
        settings = google_settings(toolPermission="strict", statusLine={"enabled": False}, title={"enabled": False})
        user = {"event": "user", "message": {"content": prompt}}
        return cmd + ["--mode", "plan", "--sandbox", "--settings", settings, "--disable-slash-commands",
                      "--input-format", "stream-json", "--output-format", "stream-json"], json.dumps(user) + "\n"
    if provider == "grok":
        path = Path(scratch) / "prompt.txt"
        path.write_text(prompt, encoding="utf-8")
        return cmd + ["--prompt-file", str(path), "--permission-mode", "plan", "--tools", "",
                      "--no-memory", "--no-subagents", "--disable-web-search",
                      "--output-format", "streaming-json"], ""
    return cmd + ["--approval-mode", "plan", "-p", "Answer the input on stdin.",
                  "--output-format", "stream-json"], prompt


def _terminate(process):
    if process.poll() is not None:
        return
    if os.name == "nt":
        system = Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"
        subprocess.run([str(system), "/PID", str(process.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=FLAGS)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if process.poll() is None:
        process.kill()
    process.wait(timeout=5)


def _stream(argv, payload, cwd, cancel, deadline, provider, on_line):
    result = _base()
    stderr = ""
    events = queue.Queue(maxsize=32)
    stopped = threading.Event()
    def enqueue(event):
        while not stopped.is_set():
            try:
                events.put(event, timeout=0.1)
                return
            except queue.Full:
                pass

    def reader(pipe, name):
        try:
            while not stopped.is_set():
                chunk = pipe.readline(1024 * 1024)
                if not chunk:
                    break
                enqueue((name, chunk.decode("utf-8", "replace")))
        finally:
            enqueue((name, None))
            pipe.close()

    def writer(pipe):
        try:
            pipe.write(payload.encode("utf-8"))
        except (BrokenPipeError, OSError):
            pass
        finally:
            pipe.close()

    process = subprocess.Popen(argv, cwd=cwd, env=child_env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, creationflags=FLAGS, start_new_session=os.name != "nt")
    threads = [threading.Thread(target=reader, args=(process.stdout, "out"), daemon=True),
               threading.Thread(target=reader, args=(process.stderr, "err"), daemon=True),
               threading.Thread(target=writer, args=(process.stdin,), daemon=True)]
    for thread in threads:
        thread.start()
    closed = 0
    bytes_seen = 0
    try:
        while closed < 2 or process.poll() is None:
            if cancel.is_set() or time.monotonic() >= deadline:
                result["error"] = "cancelled" if cancel.is_set() else "timeout"
                break
            try:
                name, line = events.get(timeout=0.08)
            except queue.Empty:
                continue
            if line is None:
                closed += 1
                continue
            bytes_seen += len(line)
            if bytes_seen > 12_000_000:
                result.update(error="execution", detail="CLI 輸出超過 12 MB")
                break
            if name == "err":
                stderr = (stderr + line)[-12000:]
                continue
            event = _json(line)
            if isinstance(event, dict):
                message = _parse(provider, event, result)
                if message:
                    on_line(message)
            else:
                stderr = (stderr + line)[-12000:]
        code = process.poll()
        if not result["error"] and (code != 0 or not result["text"]):
            result["error"] = _classify(stderr, code or 0)
        result["ok"] = not result["error"]
        if result["ok"] and result["model"]:
            with OBSERVATION_LOCK:
                OBSERVED_MODELS.setdefault(provider, set()).add(result["model"])
        return result
    finally:
        stopped.set()
        _terminate(process)
        for thread in threads:
            thread.join(timeout=2)


def run(provider, prompt, cwd, cancel, timeout, on_line):
    result = _base()
    deadline = time.monotonic() + timeout
    if cancel.is_set():
        return {**result, "error": "cancelled"}
    budget_token = RUN_BUDGET.set((cancel, deadline))
    try:
        state = probe(provider, include_tier=False)
        if cancel.is_set() or time.monotonic() >= deadline:
            return {**result, "error": "cancelled" if cancel.is_set() else "timeout"}
        if not state["ready"]:
            error = "auth" if state["auth"] == "login_required" else "unavailable"
            return {**result, "error": error, "detail": state["detail"]}
        if state.get("quota") == 0:
            return {**result, "error": "quota", "detail": "會員額度視窗已耗盡"}
        if provider == "grok":
            rc, raw = _check(executable(provider) + ["inspect", "--json"], cwd=cwd)
            cfg = _json(raw, {}) or {}
            if rc or not cfg or any(cfg.get(field) for field in ("plugins", "hooks", "mcpServers", "lspServers")):
                return {**result, "error": "permission", "detail": "Grok 工作區包含尚未審查的工具或設定"}
        if cancel.is_set() or time.monotonic() >= deadline:
            return {**result, "error": "cancelled" if cancel.is_set() else "timeout"}
        with tempfile.TemporaryDirectory(prefix="egg-cli-") as scratch:
            argv, payload = _command(provider, executable(provider), prompt, scratch)
            return _stream(argv, payload, cwd, cancel, deadline, provider, on_line)
    except _Stopped as exc:
        return {**result, "error": str(exc)}
    except PermissionError:
        return {**result, "error": "permission"}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {**result, "error": "execution", "detail": "CLI 無法完成啟動或執行"}
    finally:
        RUN_BUDGET.reset(budget_token)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("confirm", "revoke", "status"))
    parser.add_argument("provider", choices=IDS)
    args = parser.parse_args()
    if args.action == "confirm":
        confirm_membership(args.provider)
    elif args.action == "revoke":
        _consent_path(args.provider).unlink(missing_ok=True)
        print("會員來源確認已撤銷")
    else:
        print(json.dumps(probe(args.provider), ensure_ascii=False, indent=2))

