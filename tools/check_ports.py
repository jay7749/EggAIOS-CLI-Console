# SPDX-License-Identifier: Apache-2.0
"""Run a second independent checkout next to the active A service, then stop only the second."""
import json
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    first=json.loads((ROOT/".local/service.json").read_text(encoding="utf8"))
    checkout=Path(tempfile.mkdtemp(prefix="port-check-",dir=ROOT/".local"))/"copy"
    subprocess.run(["git","clone","-q","--no-local",str(ROOT),str(checkout)],check=True)
    def child(action):
        return subprocess.check_output([sys.executable,str(checkout/"control.py"),action],cwd=checkout,text=True,timeout=120).strip()
    def health(url):
        with urllib.request.urlopen(url+"/api/health",timeout=5) as response:
            return json.load(response)
    main_url=f"http://127.0.0.1:{first['port']}"
    url=child("start")
    try:
        second=health(url)
        assert url!=main_url and second["service"]=="EGG AI OS"
        assert child("start")==url
    finally:
        child("stop")
    assert health(main_url)["port"]==first["port"]
    assert not (checkout/".local/service.json").exists()
    report=dict(status="PASS",primary=main_url,alternate=url,repeat_start="same port",original_after_stop="healthy")
    (ROOT/"evidence/loopback.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print(report)


if __name__=="__main__":
    main()

