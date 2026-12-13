# B 電腦部署草案 · 待授權

本輪僅在 A 電腦建立此文件。B 電腦將以獨立 Windows 帳號與本機磁碟持有自己的資料庫、worktree、CLI 及會員登入。

1. 先取得正式部署授權、維護時段、現有排程清單與可回復的備份。核對 B 的 CPU 架構、Python 3.12 x64、Git、Node、磁碟空間與埠號。
2. 從 A 的已驗證 Git bundle 複製到 B 的新目錄，用 git bundle verify 與 commit SHA 核對版本；使用 INSTALL.cmd 建立獨立 venv，依 CLI 文件重新安裝官方版本。
3. 如需遷移專案，停止寫入後移轉開發專案 Git 備份、SQLite backup 與必要的任務交接檔。逐一決定資料保留範圍。OAuth、service.json、A 的絕對 worktree 路徑與 venv 不可直接移植。
4. 在 B 本機人工登入，逐家執行小型回覆，再執行 VERIFY.cmd 和瀏覽器驗收。先以 127.0.0.1 啟動。驗證埠號被占用時會改用下一個埠號。
5. 排程經授權後再以一般帳戶設定「啟動時執行 START.cmd」，指定工作目錄及熄機前的 STOP.cmd。驗收重新啟動、SQLite 備份、任務暫停／重試、磁碟成長與失敗告警。
6. 切換前紀錄原服務與排程，保留原入口。回退時只停止新服務，檢查備份並按原排程恢復。A 和 B 不同時對同一 SQLite 檔案或 Git 工作目錄寫入。
