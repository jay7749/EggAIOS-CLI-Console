# SPDX-License-Identifier: Apache-2.0
"""Read-only public catalog clients. Requests never use developer credentials."""
import base64
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

HOSTS = {"api.github.com", "raw.githubusercontent.com", "skills.sh", "www.skills.sh"}
REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9._-]{0,99}")
SHA = re.compile(r"[a-f0-9]{40}")
LIMIT = 4_000_000


def safe_url(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc not in HOSTS:
        raise ValueError("來源網址不在公開目錄範圍內")
    return url


class PublicRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, safe_url(newurl))


def fetch(url, limit=LIMIT):
    req = Request(safe_url(url), headers={"User-Agent": "EggAIOS-SkillCenter/1"})
    with build_opener(PublicRedirect()).open(req, timeout=12) as response:
        result = response.read(limit + 1)
    if len(result) > limit:
        raise ValueError("回應超過隔離審查大小上限")
    return result


def get_json(url):
    return json.loads(fetch(url))


def _github(query):
    args = urlencode({"q": query, "per_page": 12})
    data = get_json("https://api.github.com/search/repositories?" + args)
    return [dict(name=i["full_name"], repo=i["full_name"], url=i["html_url"],
                 source="GitHub", description=i.get("description") or "",
                 license=(i.get("license") or {}).get("spdx_id"), updated=i["pushed_at"])
            for i in data["items"]]


def _vercel(query):
    data = get_json("https://skills.sh/api/search?" + urlencode({"q": query}))
    return [dict(name=i["name"], repo=i.get("source"), source="Skills.sh",
                 url="https://skills.sh/" + quote(i["id"], safe="/"))
            for i in data["skills"][:20]]


def _official(query):
    repo, path = "openai/skills", "skills/.curated"
    base = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    helper = base / "skills/.system/skill-installer/scripts/list-skills.py"
    if helper.is_file():
        env = {k: v for k, v in os.environ.items()
               if k.upper() in {"SYSTEMROOT", "TEMP", "TMP", "USERPROFILE", "PATH", "CODEX_HOME"}}
        result = subprocess.run([sys.executable, "-E", str(helper), "--format", "json"],
                                capture_output=True, timeout=18, env=env)
        if result.returncode:
            raise ValueError("Codex 官方技能目錄查詢失敗")
        names = [i["name"] for i in json.loads(result.stdout)]
    else:
        names = [i["name"] for i in get_json(f"https://api.github.com/repos/{repo}/contents/{path}")
                 if i["type"] == "dir"]
    return [dict(name=n, repo=repo, path=f"{path}/{n}", source="OpenAI",
                 url=f"https://github.com/{repo}/tree/main/{path}/{n}") for n in names if query in n]


def search(query, local):
    if not 1 <= len(query.strip()) <= 100:
        raise ValueError("公開搜尋詞長度須介於 1 至 100 字")
    query = query.strip().lower()
    results = [dict(name=i["name"], description=i["description"], source="本機")
               for i in local if query in (i["name"] + i["description"]).lower()]
    base = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    roots = [base / "skills", base / "skills/.system", Path.home() / ".agents/skills",
             Path.home() / ".claude/skills", Path.home() / ".gemini/skills"]
    for folder in roots:
        if folder.is_dir():
            for skill in folder.iterdir():
                if query in skill.name.casefold() and (skill / "SKILL.md").is_file():
                    results.append(dict(name=skill.name, source="使用者已安裝", description=str(folder)))
    errors = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures = {label: pool.submit(fn, query)
                   for label, fn in [("Skills.sh", _vercel), ("GitHub", _github), ("OpenAI", _official)]}
        for label, future in futures.items():
            try:
                results.extend(future.result())
            except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
                errors[label] = str(e)[:300]
    return {"results": results, "errors": errors}


def _path(path):
    if not isinstance(path, str) or len(path) > 220 or any(
        not re.fullmatch(r"[A-Za-z0-9_.-]+", p) or p in {".", ".."}
        for p in path.split("/")
    ):
        raise ValueError("請填入 GitHub 內相對於儲存庫的技能目錄")
    return path


def source_files(repo, path, ref):
    if not REPO.fullmatch(repo) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,140}", ref):
        raise ValueError("無效的 GitHub repo 或版本")
    path = _path(path)
    api = f"https://api.github.com/repos/{repo}"
    revision = get_json(f"{api}/commits/{quote(ref, safe='')}")
    sha = revision["sha"]
    if not SHA.fullmatch(sha):
        raise ValueError("GitHub 未提供有效 commit SHA")
    tree = get_json(f"{api}/git/trees/{sha}?recursive=1")
    if tree.get("truncated"):
        raise ValueError("上游檔案清單不完整，無法安全審查")
    records, license_entry = [], None
    for item in tree["tree"]:
        key = item["path"]
        if key in ("LICENSE", "LICENSE.md", "LICENSE.txt") and item["mode"] == "100644":
            license_entry = item
        if key.startswith(path + "/") and item["type"] != "tree":
            records.append(item)
    if not records or len(records) > 60:
        raise ValueError("技能目錄不存在或超過審查上限 60 個檔案")
    included = records + ([license_entry] if license_entry else [])
    if sum(i.get("size", 0) for i in included) > 1_000_000:
        raise ValueError("技能與授權檔總大小超過 1 MB")
    files, findings = {}, []
    def blob(item):
        if not SHA.fullmatch(item["sha"]):
            raise ValueError("無效的 Git blob 版本")
        record = get_json(f"{api}/git/blobs/{item['sha']}")
        if record.get("encoding") != "base64":
            raise ValueError("不支援的 GitHub 檔案編碼")
        body = base64.b64decode("".join(record["content"].split()), validate=True)
        if len(body) != item["size"]:
            raise ValueError("Git blob 大小與清單不符")
        actual = hashlib.sha1(b"blob " + str(len(body)).encode() + b"\0" + body).hexdigest()
        if actual != item["sha"]:
            raise ValueError("下載內容與 Git tree 的 blob 不一致")
        return body
    for item in records:
        rel = str(PurePosixPath(item["path"]).relative_to(path))
        if item["mode"] not in {"100644", "100755"}:
            findings.append(f"不支援連結或子模組：{rel}")
            continue
        if item["mode"] == "100755":
            findings.append(f"含可執行檔：{rel}")
        files[rel] = blob(item)
    return {
        "repo": repo, "path": path, "commit": sha, "files": files, "findings": findings,
        "updated": revision["commit"]["committer"]["date"],
        "license_bytes": blob(license_entry) if license_entry else b"",
        "url": f"https://github.com/{repo}/tree/{sha}/{quote(path)}",
    }
