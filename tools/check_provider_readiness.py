# SPDX-License-Identifier: Apache-2.0
"""Record public operational status for the current machine, excluding account details."""
import argparse
import json
from datetime import datetime
from pathlib import Path
from urllib.request import Request,urlopen

ROOT=Path(__file__).resolve().parents[1]
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--port",type=int,required=True)
    base=f"http://127.0.0.1:{p.parse_args().port}/api/"
    headers={"X-Egg-Request":"dashboard","Content-Type":"application/json"}
    with urlopen(Request(base+"refresh",data=b"{}",headers=headers),timeout=90) as stream:
        providers=json.load(stream)["providers"]
    items=[{k:r.get(k) for k in ("id","version","installed","ready","auth","quota","quota_windows")} for r in providers]
    report={"observed":datetime.now().astimezone().isoformat(),"providers":items}
    (ROOT/"evidence/final-readiness.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print([(r["id"],r["auth"]) for r in items])

