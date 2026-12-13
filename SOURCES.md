# 技術來源與採用決策

2026-11-24 在 A 電腦將下列九個 repo 的淺層快照放入 .local/research。evidence/source-audit.json 逐一記錄完整 commit SHA、維護時間、授權檔摘要、入口檔摘要與候選 Adapter 檔名。evidence/source-smoke.json 列出 Windows 實際測試的範圍。已查 GitHub 公開 repository security advisories，當次查詢九個 repo 均回空陣列；此結果不涵蓋未揭露、傳遞相依或其他安全通報。

| 快照與程式入口 | 廠商／平台觀察 | 採用與限制 |
|---|---|---|
| [Augani](https://github.com/Augani/agent-orchestrator) · cli_agent_job.py | Python，Codex、Claude、Google、Grok；模組頂層 import fcntl 在原生 Windows 無法解析 | MIT。參考任務合約及審查關卡 |
| [pragmatic-orchestration](https://github.com/CodeAlive-AI/pragmatic-orchestration) · steer/adapters/grok.py | Python ACP，包含 Codex、Claude、agy、Grok，另有 Gemini 委派；UI 另需 Node/Electron | MIT。檢查 ACK 分層及 queue，未引入 POSIX launcher |
| [mco](https://github.com/mco-org/mco) · runtime/adapters 與 answer_transport.py | Python/Node，五項目標 CLI 與 Ollama；agy 原始碼列 macOS 為 tested_os | MIT。以其純 Python decoder 實際驗證 JSONL，控制中心另加原生 Windows 與會員前置查核 |
| [multiagents](https://github.com/zetbrush/multiagents) · server.ts | Bun 1.1+、MCP SDK，dispatcher 有 Claude/Codex/Gemini。npm 有安裝後腳本 | package 宣告 MIT，快照根目錄缺 LICENSE。未重發程式碼 |
| [orka](https://github.com/ugorur/orka) · skills/orka/scripts/workers | Bash、jq，含 Codex/Claude/Gemini/Grok。Windows Git Bash 語法檢查通過 | MIT。參考每次執行的報告。Codex 與 Grok worker 有自動核准選項，未採用這些指令 |
| [Orchestrator](https://github.com/OrchestratorInc/agent-orchestrator) · backend/cmd/ao-mcp、activitydispatch | Go、Node、桌面服務；dispatcher 含 Codex/Claude/Gemini/agy/Grok 的事件 | Apache-2.0。MCP 連 daemon 的模型可供未來 B 電腦整合。此機未建置整套 Go 應用 |
| [Vercel Skills](https://github.com/vercel-labs/skills) · src/cli.ts、find.ts、use.ts | Node CLI，跨 Agent，use 可輸出或啟動外部 Agent；add 可改變發現範圍 | MIT。採用搜尋介面，隔離樣本實測六種指令。詳見 evidence/skills |
| [superpowers](https://github.com/obra/superpowers) · skills/systematic-debugging、verification-before-completion | 標準 Markdown，另有 provider plugin、hook | MIT。重用固定版本 verification-before-completion 文件型技能，保留授權並驗證完整摘要 |
| [OpenAI plugins](https://github.com/openai/plugins) · .agents/plugins/marketplace.json | 官方索引連到各外掛的 manifest 與 MCP，依套件有不同依賴 | 按 plugin 審核。實測索引所指本地目錄存在；未批次安裝外掛 |

MIT 授權的快照可商用、修改、再發布，散布副本或實質部分必須保留著作權及授權聲明。Apache-2.0 允許商用、修改、再發布，散布時應附授權、保留適用聲明與 NOTICE，標示修改。各套件仍須依自身版本與隨附第三方條款處理。[MIT 條文](https://opensource.org/license/mit) · [Apache 2.0 條文](https://www.apache.org/licenses/LICENSE-2.0)

## 官方介面

- Codex 的非互動模式、ChatGPT 登入及本機說明已比對。完整 CLI flags 位於 evidence/codex-help.txt。[Codex 非互動執行](https://developers.openai.com/codex/noninteractive/)
- Claude Code 的 print、stream-json 與會員身分由本機官方 CLI 驗證。[Claude Code CLI](https://code.claude.com/docs/en/cli-reference)
- Antigravity 使用 agy 的串流格式、工作模式及會員登入。[Google headless 文件](https://antigravity.google/docs/cli/headless/)
- Antigravity CLI 1.5.16 的帳戶面板使用官方狀態列欄位 `plan_tier`、`agy models` 和 `/usage`；工作階段透過 `useG1Credits=false` 關閉額外點數。[狀態列欄位](https://antigravity.google/docs/cli/statusline/) · [模型額度](https://antigravity.google/docs/cli/commands/usage/) · [AI Credits](https://antigravity.google/docs/cli/credits/)
- Gemini CLI 個人授權已於 2026-06-18 終止。本版以會員政策停用 Gemini 個人推論。[Google 官方異動說明](https://developers.google.com/gemini-code-assist/docs/deprecations/code-assist-individuals)
- Grok Build 使用 headless 或 ACP。各平台權限及模型命令仍依本機版本查核。[xAI CLI 文件](https://docs.x.ai/build/cli/headless-scripting)
- Skills 以名稱、適用條件及 YAML frontmatter 建立。本機使用 Codex skill-creator 驗證及 skill-installer 官方清單。版本／內容證據見 SKILLS_REGISTRY.json、evidence/skills。[Agent Skills 規格](https://agentskills.io/specification) · [Skills.sh](https://skills.sh/) · [OpenAI 技能來源](https://github.com/openai/skills)

鎖定的 Python wheels（含測試工具）以 requirements.lock 記錄版本與 SHA-256，完整套件授權見 THIRD_PARTY_NOTICES。

