# SPDX-License-Identifier: Apache-2.0
"""Project-local skill selection, review and version activation."""
import hashlib
import json
import re
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import os
import subprocess
import sys

from . import skill_catalog

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".local" / "skill-center"

FLAGS = {
    "提示注入": r"ignore (?:all |previous |prior )?(?:instructions|rules)|忽略.{0,8}(?:指令|規則)|system prompt|override.{0,12}policy",
    "憑證讀取": r"\.ssh[/\\]|\.aws[/\\]|credentials\.json|access[_ -]?token|api[_ -]?key|私鑰|讀取憑證",
    "外部傳輸或下載": r"\bcurl\b|\bwget\b|invoke-webrequest|invoke-restmethod|webhook|上傳.{0,8}(?:檔案|資料)",
    "權限或破壞性動作": r"invoke-expression|set-executionpolicy|\bsudo\b|remove-item|rm\s+-rf|dangerously-skip|停用防毒",
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def registry():
    return json.loads((ROOT / "SKILLS_REGISTRY.json").read_text("utf-8"))


@contextmanager
def db():
    STATE.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(STATE / "registry.sqlite3", timeout=15)
    con.row_factory = sqlite3.Row
    try:
        with con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS versions(
                    name TEXT NOT NULL, digest TEXT NOT NULL, record TEXT NOT NULL, body TEXT NOT NULL,
                    PRIMARY KEY(name,digest));
                CREATE TABLE IF NOT EXISTS active(name TEXT PRIMARY KEY,digest TEXT,enabled INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY,record TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY,name TEXT,digest TEXT);
            """)
            yield con
    finally:
        con.close()


def _entries():
    result = {}
    for entry in registry()["skills"]:
        raw = (ROOT / entry["path"] / "SKILL.md").read_text("utf-8")
        valid = digest(raw.encode()) == entry["sha256"]
        data = dict(entry, origin="core", enabled=valid, body=raw if valid else "", test="PASS" if valid else "FAIL")
        result[entry["name"]] = data
    with db() as con:
        for row in con.execute("SELECT a.*,v.record,v.body FROM active a LEFT JOIN versions v USING(name,digest)"):
            if row["record"]:
                item = json.loads(row["record"])
                body = row["body"]
                valid = digest(body.encode()) == item["body_sha256"]
                result[row["name"]] = dict(item, body=body if valid else "",
                                           enabled=bool(row["enabled"]) and valid, test="PASS" if valid else "FAIL")
            elif row["name"] in result:
                result[row["name"]]["enabled"] &= bool(row["enabled"])
    return list(result.values())


def snapshot():
    return [{k: v for k, v in item.items() if k != "body"} for item in _entries()]


def _store(con, record, body):
    if not con.in_transaction:
        con.execute("BEGIN IMMEDIATE")
    name, sha = record["name"], record["sha256"]
    if name in {s["name"] for s in registry()["skills"]}:
        raise ValueError("不能覆蓋內建技能")
    row = con.execute("SELECT digest FROM active WHERE name=?", (name,)).fetchone()
    versions = con.execute("SELECT record FROM versions WHERE name=? LIMIT 1", (name,)).fetchone()
    if versions and json.loads(versions[0])["source"] != record["source"]:
        raise ValueError("此技能名稱已由另一來源使用")
    con.execute("INSERT OR IGNORE INTO versions VALUES(?,?,?,?)", (name, sha, json.dumps(record), body))
    if row and row["digest"] == sha:
        return
    if row:
        con.execute("INSERT INTO history(name,digest) VALUES(?,?)", (name, row["digest"]))
    con.execute("""INSERT INTO active VALUES(?,?,1) ON CONFLICT(name)
                   DO UPDATE SET digest=excluded.digest""", (name, sha))


# Only these public search terms may leave the host during implicit discovery.
DOMAINS = (
    (("無障礙", "accessibility", "wcag"), "accessibility", "無障礙檢查",
     "用鍵盤操作指定流程，檢查焦點順序、控制項名稱與對比，記錄元素及重現條件。"),
    (("翻譯", "translate", "translation"), "translation", "翻譯校對",
     "按原段落建立對照，保留專有名詞、連結與佔位符；對照來源確認省略和新增資訊。"),
    (("csv", "試算表", "spreadsheet"), "spreadsheet", "表格分析",
     "確認欄位型別、空值與主鍵，抽樣比對輸入列與輸出總計，記錄異常值的處理。"),
    (("網站", "網頁", "frontend", "website"), "frontend", "網頁實作",
     "從主要頁面的真實操作路徑驗證畫面與資料更新，保留可重現的視窗大小和輸入。"),
    (("排序", "sort", "arrange"), "sorting", "排序任務",
     "確認排序鍵、方向與同值時的次序，使用重複值與邊界值驗證輸出順序。"),
)


def domain(task):
    return next(((q, label, workflow) for terms, q, label, workflow in DOMAINS
                 if any(t in task.casefold() for t in terms)), (None, "專案任務", "列出輸入與驗收條件，核對實際產物。"))


def discover(task, entries=None):
    entries = _entries() if entries is None else entries
    query = task.strip().casefold()
    if not query:
        raise ValueError("請輸入要分析的任務")
    for pin in registry()["reviewed_external"]:
        if any(trigger.casefold() in query for trigger in pin["triggers"]):
            if any(i.get("repo") == pin["repo"] and i.get("path") == pin["path"] for i in entries):
                return {"source": "local", "name": pin["path"].rsplit("/",1)[-1]}
            return review(dict(repo=pin["repo"], path=pin["path"], ref=pin["commit"]))
    keyword, _, _ = domain(task)
    catalog = skill_catalog.search(keyword, entries) if keyword else {"results": [], "errors": {}}
    # Unsigned directory search results are shown for review, never passed as instructions.
    return dict(create(task), query=keyword, **catalog)



def create(task):
    task = task.strip()
    if not task or len(task) > 24000:
        raise ValueError("請輸入有效的任務說明")
    fingerprint = digest(task.casefold().encode())
    name = "project-" + fingerprint[:16]
    # Keep the user's text out of discoverable metadata and durable skill instructions.
    _, label, workflow = domain(task)
    caption = f"當同一項{label}再次執行時，依已登錄任務套用驗收步驟。"
    body = f"---\nname: {name}\ndescription: {caption}\n---\n\n"
    body += workflow + "將結果附在目前任務，保存可重現的輸入條件。\n"
    sha = digest(body.encode())
    record = dict(name=name, description=caption, origin="generated", source="project://generated/" + name,
                  url="project://generated/" + name, commit=None, sha256=sha, body_sha256=sha,
                  license="Project-private", installed_at=now(), test="PASS", triggers=[], task_hash=fingerprint)
    with db() as con:
        _store(con, record, body)
    return {"name": name, "created": True}


def select(prompt):
    """Returns plain reviewed Markdown for any adapter, independent of native discovery conventions."""
    query = prompt.strip().casefold()
    if not query:
        return []
    key = digest(query.encode())
    candidates = []
    matching = False
    entries = _entries()
    for item in entries:
        score = sum(len(t) for t in item["triggers"] if t.casefold() in query)
        if item["name"] in query or item.get("task_hash") == key:
            score += 200
        if score:
            matching = True
            if item["enabled"]:
                candidates.append((score, item["name"], item))
    if not matching:
        try:
            found = discover(prompt, entries)
        except (OSError, ValueError):
            # An unavailable catalog must not prevent an otherwise local task.
            found = create(prompt)
        name = found.get("name") or found.get("review", {}).get("name")
        return [dict(name=i["name"], body=i["body"]) for i in _entries() if i["name"] == name and i["enabled"]]
    return [dict(name=i["name"], body=i["body"]) for _, _, i in sorted(candidates, key=lambda x: (-x[0], x[1]))[:4]]


def _metadata(text):
    worker=Path(__file__).with_name("skill_validation.py").resolve()
    with tempfile.TemporaryDirectory(prefix="egg-skill-validation-") as tmp:
        env={"SystemRoot":os.environ["SystemRoot"],"TEMP":tmp,"TMP":tmp}
        try:
            proc=subprocess.run([sys.executable,"-I","-B",str(worker)],input=text.encode("utf8"),
                                cwd=tmp,env=env,timeout=5,capture_output=True,
                                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            reply=json.loads(proc.stdout) if not proc.returncode else {}
        except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
            raise ValueError("技能驗證程序未能完成隔離檢查") from exc
    if not reply.get("metadata"):
        raise ValueError(reply.get("error","隔離驗證失敗"))
    return reply["metadata"]


def review(data):
    repo, path = data.get("repo", ""), data.get("path", "")
    remote = skill_catalog.source_files(repo, path, data.get("ref") or "HEAD")
    return _review(remote)


def _review(remote):
    files, license_raw = remote["files"], remote["license_bytes"]
    findings = list(remote["findings"])
    package = {p: digest(raw) for p, raw in sorted(files.items())}
    license_hash = digest(license_raw)
    sha = digest(json.dumps([package, license_hash], sort_keys=True).encode())
    quarantine = STATE / "quarantine"
    quarantine.mkdir(parents=True, exist_ok=True)
    # Opaque file names prevent agent discovery, path traversal and shell associations.
    folder = Path(tempfile.mkdtemp(prefix="review-", dir=quarantine))
    (folder / "license.bin").write_bytes(license_raw)
    (folder / "manifest.json").write_text(json.dumps(package, ensure_ascii=False), "utf-8")
    for p, raw in files.items():
        (folder / (package[p] + ".bin")).write_bytes(raw)
        if p != "SKILL.md":
            findings.append("需人工審查資源或依賴：" + p)
        if len(raw) <= 100_000:
            text = raw.decode("utf-8", "replace")
            for label, pattern in FLAGS.items():
                if re.search(pattern, text, re.I):
                    findings.append(f"{p}：{label}")
        else:
            findings.append("大型檔案需逐一審查：" + p)
    try:
        body = files.get("SKILL.md", b"").decode("utf-8")
        meta = _metadata(body)
        if meta["name"] != remote["path"].split("/")[-1]:
            findings.append("目錄與技能名稱不同")
        if meta.get("allowed-tools"):
            findings.append("包含工具權限宣告")
    except (ValueError, UnicodeError) as exc:
        body, meta = "", {}
        findings.append(str(exc))
    pin = next((p for p in registry()["reviewed_external"]
                if all(p[k] == remote[k] for k in ("repo", "path", "commit"))
                and p["files"] == package and p["license_sha256"] == license_hash), None)
    if not pin:
        findings.append("來源版本、完整檔案摘要與授權尚未列入核准清單")
    status = "QUARANTINED" if findings else "APPROVED"
    record = {k: remote[k] for k in ("repo", "path", "commit", "url", "updated")}
    record.update(name=meta.get("name", remote["path"].split("/")[-1]), sha256=sha, files=package,
                  license=pin["license"] if pin else "未驗證", license_sha256=license_hash,
                  reviewed_at=now(), status=status, findings=findings, review_folder=folder.name)
    with db() as con:
        con.execute("INSERT INTO reviews(record) VALUES(?)", (json.dumps(record),))
        if not findings:
            version = dict(record, origin="external", source=f"https://github.com/{remote['repo']}/{remote['path']}",
                           body_sha256=digest(body.encode()), description=meta["description"], triggers=pin["triggers"],
                           installed_at=now(), test="PASS")
            _store(con, version, body)
    return {"review": record, "installed": not findings}


def action(data):
    op = data.get("op")
    if op == "search":
        return skill_catalog.search(data.get("query", ""), snapshot())
    if op in {"review", "update"}:
        return review(data)
    if op == "discover":
        return discover(data.get("task", ""))
    if op == "create":
        return create(data.get("task", ""))
    with db() as con:
        if op == "reviews":
            return {"reviews": [json.loads(r[0]) for r in con.execute("SELECT record FROM reviews ORDER BY id DESC LIMIT 100")]}
        name = data.get("name")
        core = {s["name"] for s in registry()["skills"]}
        con.execute("BEGIN IMMEDIATE")
        exists = con.execute("SELECT 1 FROM active WHERE name=?", (name,)).fetchone()
        if name not in core and not exists:
            raise ValueError("找不到已安裝的技能")
        if op in {"enable", "disable"}:
            con.execute("INSERT INTO active VALUES(?,NULL,?) ON CONFLICT(name) DO UPDATE SET enabled=excluded.enabled",
                        (name, int(op == "enable")))
        elif op == "rollback":
            prev = con.execute("SELECT id,digest FROM history WHERE name=? ORDER BY id DESC LIMIT 1", (name,)).fetchone()
            if not prev:
                raise ValueError("沒有可回復的舊版本")
            con.execute("UPDATE active SET digest=? WHERE name=?", (prev["digest"], name))
            con.execute("DELETE FROM history WHERE id=?", (prev["id"],))
        elif op == "uninstall" and name not in core:
            for table in ("versions", "active", "history"):
                con.execute(f"DELETE FROM {table} WHERE name=?", (name,))
        else:
            raise ValueError("此技能不支援該操作")
    return {"name": name, "op": op}
