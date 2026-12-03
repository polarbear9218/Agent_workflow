---
name: mp-code-review
description: "請一個選定的非開發 Agent CLI 在隔離環境審查一張工作票的 diff（Spec 與 Standards），依固定的擋關條件分出擋關問題與 backlog。工作票完成實作、mp-implement 送審或使用者要求審查分支時使用。"
---

# mp-code-review

擋關條件與輪次上限見 `../WORKFLOW.md`。

## 選審查 Agent

依 `cli-agents.json` 的 `default_reviewers` 順序，選第一個和開發 Agent 不同 `family` 的 Agent；
同家族換模型或新會話不算獨立審查。一張票的各輪都用同一個。

## 兩個階段

| 階段 | 時機 | `--stage` | 報告 | 範本 |
|---|---|---|---|---|
| 自檢審查 | 自檢寫完、實作前 | `selfcheck` | `NN-S<n>.md` | [brief-selfcheck.md](brief-selfcheck.md) |
| 程式審查 | 實作與必要檢查完成後 | `code` | `NN-R<n>.md` | [brief.md](brief.md) |

## 一輪審查

1. **在隔離環境執行**：

   ```bash
   python3 .claude/skills/mp-code-review/review_sandbox.py --agent <名稱> --stage <selfcheck|code> \
     --ticket .scratch/<feature>/issues/NN-<slug>.md --base <比較基準> --rev <送審 commit> \
     --round <n> --out .scratch/<feature>/reviews/<報告>
   ```

   比較基準：第 1 輪是本票開工前的 commit；第 2 輪是第 1 輪送審的 commit，並加上
   `--blocking <清單檔>`（程式審查放擋關問題，自檢審查放無效的自檢）。腳本建立該 commit 的拋棄式
   clone 與 `.venv`，先跑 repo 宣告的必要檢查，再用範本組成說明檔（另存為 `<報告>-brief.md`）交給審查者。
   整個檔案系統唯讀，只有 clone 與工作區可寫，並遮蔽 SSH 與 git／gh 帳密。
2. **確認報告有效**：exit code 為 0，且報告符合範本的輸出格式：自檢審查每個自檢一行「有效／無效」；
   程式審查含 Spec 與 Standards 兩節，各有檢查結果、擋關問題、建議。
   - 只有 exit 0 才會寫出報告；其他結果不會覆蓋既有報告。
   - exit 3：審查者改了 clone 中被追蹤的檔案，結果無效。
   - 逾時（124）或其他失敗：查核紀錄存在 `<報告>-incomplete.md`，標為未完成。用同一組參數重跑一次，
     腳本會把紀錄交給審查者，查完剩餘範圍才算完成。仍失敗就回報使用者，不當成沒有問題。
   - 每次執行的耗時與結果記在 `reviews/review-log.tsv`，用來評估之後是否需要自動續跑。
3. **分類**：
   - 自檢審查：無效的自檢修正後跑第 2 輪；全部有效才開始實作。
   - 程式審查：擋關問題補測試修正後跑第 2 輪；其他問題寫進 backlog。
   - 不同意審查 Agent 的判定時，不自行推翻，列給使用者裁決。
