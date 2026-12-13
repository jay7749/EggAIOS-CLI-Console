# SPDX-License-Identifier: Apache-2.0
"""Regression tests for the RC1 defect: /api/state returned HTTP 400 when GIT_* variables leaked in."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from egg.workspace import Workspace, clean_git_env


class WorkspaceEnvTests(unittest.TestCase):
    def test_clean_env_drops_all_git_variables(self):
        with mock.patch.dict(os.environ,{"GIT_DIR":"X","git_work_tree":"Y","GIT_INDEX_FILE":"Z","KEEP_ME":"1"}):
            env=clean_git_env()
        self.assertEqual("1",env.get("KEEP_ME"))
        self.assertFalse([k for k in env if k.upper().startswith("GIT_")])

    def test_polluted_git_dir_does_not_break_workspace(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ,{"GIT_DIR":str(Path(tmp)/"missing")}):
            work=Workspace(Path(tmp)/"state")
            status=work.status()
            self.assertEqual(40,len(status["head"]))
            self.assertNotIn("error",work.status_or_error())

    def test_status_or_error_reports_instead_of_raising(self):
        with tempfile.TemporaryDirectory() as tmp:
            work=Workspace(Path(tmp)/"state")
            with mock.patch("egg.workspace.git",side_effect=ValueError("boom")):
                result=work.status_or_error()
            self.assertIsNone(result["head"])
            self.assertEqual("boom",result["error"])


if __name__=="__main__":
    unittest.main()
