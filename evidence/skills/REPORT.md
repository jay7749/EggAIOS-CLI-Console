# 第三階段實機紀錄

2026-11-24，Windows 11，Python 3.12.10，在 feature/skills 獨立 worktree 執行。測試命令中的 Python 指專案 venv。

| 項目 | 結果 | 可重現證據 |
|---|---|---|
| 13 份本地技能 | PASS | 每個 `skills/egg-*` 執行 `python -X utf8 <skill-creator>/scripts/quick_validate.py <目錄>`，均回傳 0。來源 commit 與 LF 標準化 SHA-256 收於根目錄 SKILLS_REGISTRY.json。 |
| 停用、啟用、隔離、雜湊篡改、不可覆蓋內建技能、回復、解除安裝、隱私與任務匹配 | PASS | `python -X utf8 -m unittest discover -s tests -p test_skills.py -v`，8 個案例，逐項紀錄見 unit-tests.txt。兩個審核版本的回復使用合成資料。 |
| Codex 官方清單 | PASS | 以已安裝的 skill-installer 的 list-skills.py --format json 得到 39 筆，見 curated-list.json。 |
| Codex 官方安裝程式隔離下載 | PASS | 以 --repo obra/superpowers --path skills/verification-before-completion --ref 22f0b463e7a5e579904dd6211a520321035526f7 --method download --dest .local/tool-test/quarantine 下載至專用目錄，SKILL.md 的 SHA-256 與核准清單一致。 |
| Vercel Skills 1.9.0 | PASS | 固定 npm 套件版本，停用安裝腳本與遙測，在隔離測試目錄直接調用與 npx 相同的 bin/cli.mjs。find 取得真實技能，use 輸出本地 Skill，add --copy -a codex -y 實際安裝，list 找到該技能，見 vercel-cli.txt。 |
| Vercel CLI 遠端更新 | SKIPPED | check --project 與 update --project -y 已執行。測試使用本地技能，CLI 回報無可更新項目。 |
| 三個公開搜尋源 | PASS | search 的 verification 關鍵字取得 GitHub 與 Skills.sh 結果，OpenAI 目錄無符合名稱。 |
| 外部低風險文件審查及自動啟用 | PASS | 實際從 GitHub 取 tree、blob 與 LICENSE，逐一比對 Git blob、SHA-256、來源 commit，輸出見 live-review.json。已閱讀該版本完整指令及 MIT 條款。 |
| 含腳本技能的動態執行 | SKIPPED | 目前僅支援文件型 Skill 執行。含執行碼、依賴、連結或未釘選內容留存隔離清單。 |
| 外部 Skill 授權擴張測試 | PASS | 合成候選加入其他腳本和提示覆寫、變更授權，檔案只以 opaque .bin 保留，無工作程式啟動，也無法被 select 取到。 |

## 查核與實作決定

Vercel Skills 的 1.9.0 發布包對應 GitHub 入口檔 bin/cli.mjs，命令配送位於 src/cli.ts。find 的公開搜索 API 位於 src/find.ts，use 的預設模式輸出提示，而指定 agent 時會啟動互動式程序。本專案共用 Markdown 載入器讓所有已整合 Adapter 使用同一份已驗證技能。外部搜尋只傳明示搜尋詞或白名單中的通用技術用語。MIT 授權允許商用、修改與再發布，散布程式副本時需保留版權與授權文字。[Vercel Skills 原始碼](https://github.com/vercel-labs/skills/tree/57217cf86ba38148a57af9e90d14a4c049558330) · [Agent Skills 規格](https://agentskills.io/specification)

Skill Center 使用 Codex 本機 skill-installer 查公開官方目錄，限制其子程序可見環境。正式下載流程逐一取材於固定 commit 的 Git blob，維持大小上限並拒絕截斷的清單。含有 scripts、assets、references 或未知相依的技能會列出檔案和警示，再留待審查。授權檔原文保存在每次隔離紀錄的 license.bin。新增允許的外部版本需更新版本控制內 reviewed_external 清單。首次明確觸發已核准外部技能時，會自動取得固定版本並載入。新任務查無匹配時，依分類產生專案技能並以雜湊識別，SQLite 不保存任務原文。未分類的任務套用通用驗收模板。[核准外部版本](https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7/skills/verification-before-completion) · [MIT 授權](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/LICENSE) · [OpenAI 官方清單](https://github.com/openai/skills/tree/main/skills/.curated)

早期網路測試發現 Python 在此主機連往 raw.githubusercontent.com 時，會依序等待不同位址的連線。現行版本改由 api.github.com 的 git/blobs 取回並核對相同內容，已重跑 live-review。作業系統隔離任意第三方程式、辨識所有語言的提示注入、雲端模型能力獨立測量皆不在上述 PASS 的範圍內。
