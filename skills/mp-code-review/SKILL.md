---
name: mp-code-review
description: "請一個選定的非開發 Agent CLI 唯讀審查一張工作票的 diff，依固定的擋關條件分出擋關問題與 backlog。工作票完成實作、mp-implement 送審或使用者要求審查分支時使用。"
---

# mp-code-review

擋關條件與輪次上限見 `../WORKFLOW.md`。

## 選審查 Agent

依 `cli-agents.json` 的 `default_reviewers` 順序，選第一個和開發 Agent 不同 `family` 的 Agent；
同家族換模型或新會話不算獨立審查。一張票的各輪都用同一個。

## 一輪審查

1. **寫說明檔**：用 [brief.md](brief.md)，存成 `.scratch/<feature>/reviews/NN-R<n>-brief.md`。
   第 1 輪附工作票與本票完整 diff；第 2 輪只附擋關問題清單與修正 diff。
2. **在隔離環境執行**：

   ```bash
   python3 .claude/skills/mp-code-review/review_sandbox.py --agent <名稱> --rev <送審 commit> \
     --brief <說明檔> --out .scratch/<feature>/reviews/NN-R<n>.md
   ```

   它建立該 commit 的拋棄式 clone 與 `.venv`，整個檔案系統唯讀，只有 clone 可寫，
   並遮蔽 SSH 與 git／gh 帳密。審查者在 clone 裡可以執行任何指令，改不到被審查的 repo。
3. **確認報告有效**：exit code 為 0，且報告含說明檔要求的三段結果。exit 3 表示審查者改了 clone 中
   被追蹤的檔案，報告無效。失敗就重跑一次；仍失敗就回報使用者，不當成沒有問題。
4. **分類**：擋關問題補測試修正後跑第 2 輪；其他問題寫進 backlog。
   不同意審查 Agent 的擋關判定時，不自行推翻，列給使用者裁決。
