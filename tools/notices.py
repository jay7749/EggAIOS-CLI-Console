# SPDX-License-Identifier: Apache-2.0
"""Record the installed wheel metadata and bundled license texts."""
import importlib.metadata as md
from pathlib import Path

root=Path(__file__).resolve().parents[1]
lines=["EGG AI OS — 第三方授權記錄", "",
       "專案自製程式與原創技能由專案持有人保留權利。CLI 由使用者依各廠商條款安裝。",
       "研究 clone 與官方 CLI 執行檔位於未納入散布的 .local。外部 Skill 完整授權保留在審查紀錄的 license.bin。",
       "本檔含 Windows x64 Python 鎖定相依套件的發行資訊與套件提供的授權文字。", ""]
for line in (root/"requirements.lock").read_text().splitlines():
    name=line.split("==")[0]
    d=md.distribution(name)
    meta=d.metadata
    lines.extend(["="*64,f"{meta['Name']} {d.version}",f"https://pypi.org/project/{meta['Name']}/{d.version}/",
                  str(meta.get("License-Expression") or meta.get("License") or "See distribution licenses / classifiers")])
    lines.extend(meta.get_all("Project-URL") or [])
    lines.extend(s for s in (meta.get_all("Classifier") or []) if s.startswith("License"))
    for rel in d.files or ():
        if ".dist-info/" not in str(rel).replace("\\","/"):
            continue
        p=d.locate_file(rel)
        if p.is_file() and ("/licenses/" in rel.as_posix().lower() or p.name.upper().startswith(("LICENSE","COPYING","NOTICE"))):
            lines.extend([str(rel),p.read_text(encoding="utf8",errors="replace")])
(root/"THIRD_PARTY_NOTICES").write_text("\n".join(lines),encoding="utf8")

