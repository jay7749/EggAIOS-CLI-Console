---
name: egg-git-worktree
description: 當建立平行分支、整合修改或處理 Git worktree 時，隔離工作範圍。
metadata:
  triggers: "worktree|工作樹|合併衝突"
---

核對 repo 根目錄、目前分支與基底 commit。每位可寫入工作者取得獨立 worktree，合併前對照檔案範圍、實際 diff 與測試證據。保留原有工作樹。

