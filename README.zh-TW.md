# EggAIOS CLI Console（AI CLI 統一監控台）

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

> **狀態：Alpha 發布候選 `v0.1.3-oss-rc2`** · Windows 10/11 x64 · 僅本機執行 · [English](README.md)

**一個本機儀表板，統一管理你已登入的官方 AI CLI。** 把 OpenAI Codex CLI、Anthropic Claude Code、Google Antigravity（`agy`）、xAI Grok CLI
接到 `127.0.0.1` 的單一網頁介面：看各 CLI 是否就緒與剩餘額度、同一任務同時交給多個 AI、由「第二個 AI」審查第一個 AI 的程式提案、
共用專案記憶，不必在多個終端機之間複製貼上，也減少重複說明造成的 Token 浪費。

![dashboard](docs/screenshots/dashboard-desktop.png)

## 目前已可用（以離線測試 `VERIFY.cmd` 驗證）

- **CLI 狀態與額度總覽**：偵測安裝、登入與官方額度視窗；廠商未提供時顯示 `unknown`，不臆測。
- **多模型平行比較／辯論／融合**。
- **隔離 Git 工作樹程式提案**：僅限白名單相對文字檔、語法檢查、第二個 AI 獨立審查、合併前檢視 diff、一鍵回復。
- **Skill Center**：13 個內建文件技能、GitHub 目錄搜尋、SHA-256 固定、授權檢查、未審查腳本隔離。
- **本機 SQLite 專案記憶**、任務紀錄與交接檔。
- **本機安全模型**：僅綁定 loopback、Host/Origin 檢查、僅 JSON 變更請求、CSP、無遙測。見 [SECURITY.md](SECURITY.md)。
- **Windows 一鍵腳本**：`CHECK_ENV`、`INSTALL`、`START`、`STOP`、`VERIFY`、`BACKUP`、`UPDATE`、`ROLLBACK`、`UNINSTALL`。

## 尚未完成（誠實揭露）

- 「三 AI 自主協作」**不在**本專案內，另於 [EggAIOS](https://github.com/jay7749/EggAIOS)（Alpha）開發。
- Ollama／OpenRouter 轉接：未實作。
- Gemini CLI 個人帳號路徑：上游已終止，介面會明示停用。
- `BACKUP/UPDATE/ROLLBACK` 需 `git clone` 的目錄；純 ZIP 解壓只能啟動／停止／驗證。
- 真實推論需要**你自己**登入的 CLI；測試套件使用離線替身，未呼叫廠商服務。
- 僅支援 Windows。

## 安裝與使用（Windows）

需求：Windows 10/11 x64、[Python 3.12 x64](https://www.python.org/downloads/)（含 `py` 啟動器）、[Git](https://git-scm.com/download/win)、[Node.js](https://nodejs.org/)（釘選版 Gemini CLI npm 套件），首次安裝需連網。

```bat
CHECK_ENV.cmd   REM 選用：環境檢查
INSTALL.cmd     REM 建立 .local\venv、安裝雜湊鎖定套件、下載已簽章的 agy/grok CLI 與釘選版 npm Gemini CLI（需 Node.js）
VERIFY.cmd      REM 執行離線測試
START.cmd       REM 顯示 http://127.0.0.1:8776（被占用時順延至 8825）
STOP.cmd        REM 正常關閉
```

請自行登入各廠商 CLI（`codex login`、`claude`、`agy`、`grok`），本專案不轉送、不共用任何帳號。
所有資料都在本資料夾 `.local\`；`UNINSTALL.cmd` 移除 venv，刪除整個資料夾即完全移除。

## 故障排除

| 症狀 | 處理 |
|---|---|
| 找不到 `py -3.12` | 安裝 Python 3.12 x64 並勾選 py launcher。 |
| `START.cmd` 顯示 Startup timed out | 查看 `.local\service.log`，先 `STOP.cmd` 再 `START.cmd`。 |
| 顯示 already starting or running | 另一個實例持有 `.local\service.lock`，執行 `STOP.cmd`。 |
| 埠號被占用 | 自動使用 8776–8825 下一個可用埠；以 `START.cmd` 印出的網址為準。 |
| Git 面板顯示錯誤 | 0.1.3 已修復：繼承的 `GIT_DIR`/`GIT_WORK_TREE` 不再使 `/api/state` 回 400。請確認 `git` 在 PATH。 |
| CLI 顯示未就緒 | 先用廠商 CLI 登入，再按「重新偵測」。 |
| `BACKUP/UPDATE` 拒絕執行 | ZIP 解壓不是 Git 目錄，請改用 `git clone`。 |

## 授權

採用 **Apache License 2.0**，見 [LICENSE](LICENSE)、[NOTICE](NOTICE)；第三方套件見 [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)。
廠商名稱為其所有人之商標；本專案為獨立專案，與各廠商無隸屬或背書關係。
