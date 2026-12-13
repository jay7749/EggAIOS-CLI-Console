# EGG AI OS 架構 · 0.1

## 從指令到可審查的變更

1. 瀏覽器送出任務、模式、AI、前置任務與可寫檔名。FastAPI 僅接受對實際 loopback 埠號發出的同源寫入請求。
2. Engine 寫入 SQLite WAL。依相依狀態排隊，最多三項任務同時執行。每次模型呼叫建立獨立 Git 分支和 worktree；分支共用已確認的基準 commit。
3. Router 預設從可用的會員 CLI 選擇，審查類任務優先 Claude。使用者選擇的順序決定主責與備援。比較模式平行執行，辯論模式再做反方檢驗與融合。文字審查模式有初稿及獨立審查兩個階段。
4. Skill Center 以專案註冊表及任務關鍵字選取技能。載入經驗證的 Markdown 正文給各 CLI，格式相容由共用 prompt 層處理。模型取得範圍內的文字快照、Git 初始狀態、最近的測試與專案記憶。
5. CLI Adapter 使用 argv 啟動官方程序。stdout 轉為結構化事件，記錄模型、回答、session、供應商提供的用量。單一回答及開發提案失去服務時保存 attempt 與 checkpoint，嘗試下一個選定 Agent。明確指定單一 AI 會保留該限制。
6. 開發模式接收完整文字檔提案，由控制中心逐一驗證路徑後寫入工作樹。保存實際 staged diff；Python、JSON、JavaScript 各有語法檢查，其他格式留下 SKIPPED。有第二位可用候選者時，獨立審查 diff 和測試紀錄。人工檢閱後快速前轉合併；回復最新合併採 Git revert。
7. 每次完成、失敗、暫停與合併都保存 SQLite 明細與 Markdown / JSON 交接。服務重新啟動，尚在執行的任務標示暫停，重新執行建立新任務並指向舊紀錄。

## 儲存位置

| 相對路徑 | 內容 |
|---|---|
| egg/providers.py | 安裝、會員資格、CLI 命令與事件解析 |
| egg/engine.py、egg/workspace.py | 路由、協作、Git 範圍、測試與合併 |
| egg/skills.py、egg/skill_catalog.py | 技能選取、來源查詢、審核與版本管理 |
| egg/server.py、web/ | FastAPI、靜態繁中 Dashboard、增量查看輸出 |
| .local/state/egg.db | 任務、attempt、輸出、記憶與設定 |
| .local/state/runs/ | 各任務的 diff、交接與切換檢查點 |
| .local/state/project、worktrees | 開發專案與隔離分支 |
| .local/skill-center | 隔離審查檔案與技能狀態 |
| .local/bin、.local/venv | 本專案使用的 CLI 與 Python 依賴 |
| .local/backups | 版本 Git bundle、原始碼封存、記憶資料庫快照 |
| evidence/ | 可分享的開發驗證、來源調查與瀏覽器證據 |

## 選型

原生 HTML/CSS/JavaScript 免除前端建置與 CDN 依賴；前端定時讀取任務狀態與 CLI 事件。Windows Git、SQLite、Python 3.12、FastAPI、Uvicorn 是本機執行路徑。Node 用於 Gemini 與 JavaScript 語法檢查。Git worktree 提供版本隔離；程序能力限制另由各 CLI 設定及控制中心的寫入驗證執行。
