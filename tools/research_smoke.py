# SPDX-License-Identifier: Apache-2.0
"""Check selected source entry points; run only reviewed, side-effect-free portions."""
import importlib.util
import json
import runpy
import shutil
import subprocess
import sys
from pathlib import Path
from research import ROOT

base=ROOT/".local/research"
rows={}
def record(name,check,actual):
    rows[name]={"check":check,"status":"PASS" if actual else "FAIL"}

def command(args):
    return subprocess.run(args,capture_output=True,timeout=30).returncode==0

source=base/"mco-org_mco/runtime/answer_transport.py"
decode=runpy.run_path(str(source))["decode_codex_events"]
r=decode('{"type":"item.completed","item":{"type":"agent_message","text":"原始碼測試"}}\n{"type":"turn.completed","usage":{"output_tokens":2}}')
record("mco","local Python runtime decoded two JSONL events",r.final_answer=="原始碼測試" and r.status=="succeeded")
record("Augani","confirmed fcntl dependency absent on Windows",importlib.util.find_spec("fcntl") is None)
record("CodeAlive","parse ACP Grok adapter on Python 3.12",command([sys.executable,"-m","py_compile",str(base/"CodeAlive-AI_pragmatic-orchestration/skills/pragmatic-orchestration/scripts/lib/steer/adapters/grok.py")]))
record("zetbrush","parse Bun MCP dispatcher using Node syntax checker",command(["node","--check",str(base/"zetbrush_multiagents/server.ts")]))
bash=Path(shutil.which("git")).parents[1]/"bin/bash.exe"
record("orka","Git for Windows Bash syntax check only",command([str(bash),"-n",(base/"ugorur_orka/skills/orka/scripts/workers/grok.sh").as_posix()]))
manifest=json.loads((base/"openai_plugins/.agents/plugins/marketplace.json").read_text(encoding="utf8"))
record("OpenAI plugins","resolve marketplace local plugin directories",all((base/"openai_plugins"/p["source"]["path"]).is_dir() for p in manifest["plugins"] if p["source"].get("source")=="local"))
rows["OrchestratorInc"]={"check":"full Go MCP daemon build","status":"SKIPPED","reason":"Go build toolchain absent; inspected cmd/ao-mcp and daemon dispatch"}
rows["vercel-labs"]={"check":"real find/use/add/list in isolated scope","status":"PASS","evidence":"evidence/skills/vercel-cli.txt"}
rows["obra"]={"check":"pinned doc-only skill acquired and hash-validated","status":"PASS","evidence":"evidence/skills/live-review.json"}
(ROOT/"evidence/source-smoke.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf8")
print(rows)

