# Security Policy / 安全政策

## Reporting a vulnerability / 通報
Please **do not open a public issue** for security problems. Use GitHub → *Security* → *Report a vulnerability*
(private advisory) on https://github.com/jay7749/EggAIOS-CLI-Console. 請勿公開 issue，請使用 GitHub 私人安全通報。
Expected first response: best effort, typically within 7 days. Supported: the latest release only.

## Security model (summary) / 安全模型摘要
- The service trusts the Windows user who runs it. It binds to `127.0.0.1` only (ports 8776–8825).
- Host and Origin checks, JSON-only mutating requests with a custom header, 128 KiB body limit, CSP, `no-store`. Shutdown requires a random token kept only in `.local/service.json`.
- Treat `.local/` as private: it holds task history, memory and the runtime token. Any program running as your Windows user can read it.
- Official CLIs own their OAuth; this project never stores, forwards or logs tokens. Child processes inherit only an allow-listed environment.
- Whatever you send to a provider (task, scoped files, skills, part of the shared memory) leaves your machine under that vendor's terms. Only put in the workspace what you may share.
- Skill Center: only pinned versions with matching full-file hashes and reviewed licenses can auto-enable; everything else stays quarantined and is never executed. Frontmatter is parsed in a separate, resource-limited process.
- Code proposals: relative text files only; Windows reserved names, links, drive paths and `.git` are rejected; generated code is only syntax-checked, never run by the console.
- Git calls ignore inherited `GIT_*` variables and use `safe.directory` for the managed project only.
- No telemetry. The only outbound calls are the vendor CLIs you run, GitHub search (user-initiated) and the first-time CLI download in `INSTALL.cmd` (SHA-256 + Authenticode verified).

## Limits / 限制
Text-signature scans and public advisory queries (`evidence/source-audit.json`) cannot prove absence of vulnerabilities.
詳細的中文安全模型見下方原文。

---
## 安全模型（原文）

本機服務信任登入 A 電腦的 Windows 使用者。瀏覽器必須使用啟動器印出的 127.0.0.1 位址。Host 與 Origin 檢查、固定 JSON 請求、自訂標頭及 CSP 保護控制介面。停止指令另外比對僅儲存在 .local/service.json 的隨機權杖。請將 .local 視為私人資料；具有同一 Windows 帳戶權限的程式可以讀取本機檔案。

每次推論前查核 CLI 所提供的登入證據。子程序只繼承列入清單的環境變數。官方 CLI 管理 OAuth；控制中心保存精簡狀態與事件。任何已連接的 AI 都會收到任務、指定檔案、載入的技能與部分共用記憶。請只把允許交給該廠商的專案內容放入工作區。任務輸出與工作樹保留在磁碟，可含使用者輸入的敏感資料。

Skill Center 的自動安裝以不可變版本、完整檔案指紋、授權及預先審查紀錄為準。其他來源即使沒有掃描警告，仍留在隔離目錄。腳本與額外依賴需獨立評估，隔離內容不直接執行。GitHub 搜尋與來源比較不會授予 MCP 或外掛系統權限。

外部 Markdown 的 frontmatter 在獨立 Python 程序解析。工作程序採用臨時目錄、最少環境變數、五秒截止與 Windows Job Object（128 MiB、最多一個程序）。解析階段另外攔截檔案、網路與程序操作；主程序只接收受限的中繼資料。此機制針對文件型技能驗證。

開發提案只允許已指定的相對文字檔名；保護 Windows 保留名稱、連結、磁碟路徑與 Git 內部檔案。CLI 返回後會再次核對工作樹與 HEAD。控制中心僅對產生的程式執行語法檢查。合併前查看 diff、測試等級與獨立審查。自行啟動生成程式屬於另一項操作。B 電腦部署、高權限設定及付費 API 保留獨立授權。

公開 advisory 查詢涵蓋查詢當時 GitHub 已公開公告，結果在 evidence/source-audit.json。此資料及文字特徵掃描均無法證明軟體無漏洞。
