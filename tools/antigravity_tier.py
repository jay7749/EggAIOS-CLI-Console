# SPDX-License-Identifier: Apache-2.0
"""Status-line callback for a short-lived Antigravity session. Persist only plan_tier."""
import json
import os
from pathlib import Path
import re
import sys
import tempfile


def reported_tier(payload):
    if not isinstance(payload, dict) or payload.get("product") != "antigravity":
        return None
    tier = payload.get("plan_tier")
    if isinstance(tier, str) and re.fullmatch(r"[\w][\w .()+-]{0,79}", tier):
        return tier
    return None


if __name__ == "__main__":
    tier = reported_tier(json.load(sys.stdin))
    if tier:
        target = Path(os.environ["EGG_TIER_RESULT"])
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stage:
            stage.write(tier.encode("utf-8"))
        os.replace(stage.name, target)
    print("EGG AI OS")
