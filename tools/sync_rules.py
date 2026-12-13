# SPDX-License-Identifier: Apache-2.0
"""Generate vendor-recognized instruction files from the project source."""
from pathlib import Path

root=Path(__file__).resolve().parents[1]
canonical=(root/"AGENTS.md").read_text(encoding="utf8")
for name in ("CLAUDE.md","GEMINI.md"):
    (root/name).write_text("<!-- Generated from AGENTS.md by tools/sync_rules.py -->\n"+canonical,encoding="utf8")

