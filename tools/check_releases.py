# SPDX-License-Identifier: Apache-2.0
"""Exercise release changes and recovery in a disposable local clone."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    tmp=Path(tempfile.mkdtemp(prefix="release-check-",dir=ROOT/".local"))
    folder=tmp/"checkout"
    def call(*args):
        out=subprocess.run(args,cwd=folder,encoding="utf8",errors="replace",capture_output=True,timeout=240)
        if out.returncode:
            raise RuntimeError(out.stderr[-2500:]+out.stdout[-2500:])
        return out.stdout.strip()
    subprocess.run(["git","clone","-q","--no-local","--no-tags",str(ROOT),str(folder)],check=True)
    call("git","config","user.name","EGG release test")
    call("git","config","user.email","egg@localhost")
    head=call("git","rev-parse","HEAD")
    call("git","tag","v0.1.0")
    call(sys.executable,"control.py","rollback")
    restored=next((folder/".local/backups").glob("*/restored"))
    assert subprocess.check_output(["git","-C",str(restored),"rev-parse","HEAD"],text=True).strip()==head
    (folder/"release-fixture.txt").write_text("release fixture\n",encoding="utf8")
    call("git","add","release-fixture.txt")
    call("git","commit","-qm","Synthetic candidate for local release verification")
    new=call("git","rev-parse","HEAD")
    call("git","tag","v0.1.1")
    call("git","switch","-q","--detach",head)
    call(sys.executable,"control.py","update","v0.1.1")
    assert call("git","rev-parse","HEAD")==new
    call(sys.executable,"control.py","rollback")
    assert call("git","rev-parse","HEAD")==head
    (folder/"tests/test_rejected_candidate.py").write_text(
        "import unittest\nclass RejectedCandidate(unittest.TestCase):\n    def test_candidate(self):\n        self.fail('release verification fixture')\n",
        encoding="utf8")
    call("git","add","tests/test_rejected_candidate.py")
    call("git","commit","-qm","Synthetic failing release gate")
    call("git","tag","v0.1.2")
    call("git","switch","-q","--detach",head)
    rejected=subprocess.run([sys.executable,"control.py","update","v0.1.2"],cwd=folder,capture_output=True,timeout=240)
    assert rejected.returncode and call("git","rev-parse","HEAD")==head
    report={"status":"PASS","baseline":head,"candidate":new,
            "checks":["bundle verify","independent restored HEAD matches","local tagged update + full verification","rollback + full verification","deliberate validation failure restores prior commit"],
            "scope":"isolated local clone; synthetic release tag"}
    (ROOT/"evidence/release-check.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print(report)


if __name__=="__main__":
    main()

