# SPDX-License-Identifier: Apache-2.0
import io
import unittest
from datetime import datetime
from pathlib import Path


class Results(unittest.TextTestResult):
    def __init__(self,*args):
        super().__init__(*args)
        self.items=[]

    def addSuccess(self,test):
        super().addSuccess(test)
        self.items.append({"name":test.id(),"status":"PASS"})

    def addSkip(self,test,reason):
        super().addSkip(test,reason)
        self.items.append({"name":test.id(),"status":"SKIPPED","reason":reason})

    def addFailure(self,test,err):
        super().addFailure(test,err)
        self.items.append({"name":test.id(),"status":"FAIL","reason":self.failures[-1][1][-3000:]})

    def addError(self,test,err):
        super().addError(test,err)
        self.items.append({"name":test.id(),"status":"FAIL","reason":self.errors[-1][1][-3000:]})

    def addSubTest(self,test,subtest,err):
        super().addSubTest(test,subtest,err)
        if err:
            self.items.append({"name":subtest.id(),"status":"FAIL","reason":str(err[1])})


def verify_project():
    root=Path(__file__).resolve().parents[1]
    suite=unittest.TestLoader().discover(str(root/"tests"),pattern="test_*.py")
    result=unittest.TextTestRunner(stream=io.StringIO(),resultclass=Results).run(suite)
    return {"status":"PASS" if result.wasSuccessful() and result.testsRun else "FAIL",
            "created":datetime.now().astimezone().isoformat(timespec="seconds"),
            "summary":f"{result.testsRun} tests, {len(result.failures)+len(result.errors)} failed, {len(result.skipped)} skipped",
            "checks":result.items}


if __name__=="__main__":
    import json
    import sys
    report=verify_project()
    sys.stdout.buffer.write(json.dumps(report,ensure_ascii=True).encode("utf8"))
    sys.exit(0 if report["status"]=="PASS" else 1)

