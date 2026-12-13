# SPDX-License-Identifier: Apache-2.0
"""Record immutable source observations without loading repository modules."""
import ast
import concurrent.futures
import hashlib
import json
import subprocess
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKS = {
    "Augani/agent-orchestrator": ("plugins/agent-orchestrator/scripts/cli_agent_job.py", "fcntl", "Python job runner imports POSIX fcntl at module scope; native Windows cannot import the entry point."),
    "CodeAlive-AI/pragmatic-orchestration": ("skills/pragmatic-orchestration/scripts/lib/steer/adapters/grok.py", "AdapterEvent", "Python ACP steering and completion acknowledgements; shell launchers and optional Electron UI need separate testing."),
    "mco-org/mco": ("runtime/adapters/agy.py", "class ", "Python adapter suite includes agy, Codex, Claude, Gemini, Grok, Ollama. Individual transports have independent permissions."),
    "zetbrush/multiagents": ("server.ts", "ClaudeAdapter", "Bun MCP dispatcher for Claude, Codex and Gemini. npm lifecycle scripts modify integration state. Root license file absent."),
    "ugorur/orka": ("skills/orka/scripts/workers/grok.sh", "--always-approve", "Bash workers with jq and Unix redirection. Grok auto-approval unsuitable for this application."),
    "OrchestratorInc/agent-orchestrator": ("backend/cmd/ao-mcp/main.go", "mcpserver.Serve", "Go stdio MCP connected to a daemon; separate desktop frontend, native Windows release is a larger integration."),
    "vercel-labs/skills": ("src/cli.ts", "case 'use':", "Node/TypeScript; add and use have separate parsers, check performs update in check mode. Review layer needed before activation."),
    "obra/superpowers": ("skills/systematic-debugging/SKILL.md", "root cause", "Markdown debugging workflow; optional hooks/plugins have their own execution surface."),
    "openai/plugins": (".agents/plugins/marketplace.json", "authentication", "JSON marketplace plus separate plugin manifests, MCP bundles and per-plugin terms. No blanket root license."),
}

def inspect(item):
    repo, (entry, marker, note) = item
    base = ROOT / ".local/research" / repo.replace("/", "_")
    def git(*args):
        return subprocess.check_output(["git", "-C", str(base), *args], encoding="utf8").strip()
    raw = (base / entry).read_bytes()
    src = raw.decode("utf-8-sig")
    assert marker in src, entry
    if entry.endswith(".py"):
        ast.parse(src)
    if entry.endswith(".json"):
        json.loads(src)
    license_file = base / "LICENSE"
    license_text = license_file.read_text(encoding="utf8") if license_file.exists() else ""
    paths = git("ls-tree", "-r", "--name-only", "HEAD").splitlines()
    row = dict(repo=repo, sha=git("rev-parse","HEAD"), updated=git("log","-1","--format=%cI"), entry=entry,
               entry_sha256=hashlib.sha256(raw).hexdigest(), license=license_text.strip().splitlines()[0] if license_text else "per-package/unclear",
               license_sha256=hashlib.sha256(license_text.encode()).hexdigest() if license_text else None,
               adapter_path_hints={key:[p for p in paths if key in p.lower() and p.endswith((".ts",".py",".sh",".go",".json"))][:3] for key in ["codex","claude","gemini","agy","grok"]},
               static_check="PASS", runtime="SKIPPED", note=note)
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/security-advisories?state=published&per_page=100", headers={"User-Agent":"EGG-research"})
        with urllib.request.urlopen(req,timeout=12) as response:
            row["published_advisories_first_page"] = [a["ghsa_id"] for a in json.load(response)]
    except Exception as exc:
        row["advisories_unknown"] = str(exc)
    return row

if __name__ == "__main__":
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(inspect,CHECKS.items()))
    (ROOT/"evidence/source-audit.json").write_text(json.dumps(rows,indent=2,ensure_ascii=False),encoding="utf8")

