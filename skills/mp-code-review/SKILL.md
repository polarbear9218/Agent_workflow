---
name: mp-code-review
description: "請一個選定的非開發 Agent CLI 在隔離環境審查一張工作票的 diff（Spec 與 Standards），依固定的擋關條件分出擋關問題與 backlog。工作票完成實作、mp-implement 送審或使用者要求審查分支時使用。"
---

# mp-code-review

擋關條件與輪次上限見 `../WORKFLOW.md`。逐票審查本票的 diff；跨票整合與完整 CI 結果在 PR 檢查（`../WORKFLOW.md`「驗證範圍」）。

## 選審查 Agent

依 `cli-agents.json` 的 `default_reviewers` 順序，選第一個和開發 Agent 不同 `family` 的 Agent；
同家族換模型或新會話不算獨立審查。一張票的各輪都用同一個。

## 一輪審查

1. **在隔離環境執行**：

   ```bash
   python3 .claude/skills/mp-code-review/review_sandbox.py --agent <名稱> \
     --ticket .scratch/<feature>/issues/NN-<slug>.md --base <比較基準> --rev <送審 commit> \
     --round <n> --out .scratch/<feature>/reviews/NN-R<n>.md
   ```

   比較基準：第 1 輪是本票開工前的 commit；第 2 輪是第 1 輪送審的 commit（修正已 amend 進本票 commit，
   舊 commit 仍可用其 id 指定），並加上
   `--blocking <擋關問題清單檔>`。腳本建立該 commit 的拋棄式
   clone 與 `.venv`，先跑工作票「### 局部驗證」的指令（加 `--full` 時改跑 `workflow.check`），再用範本組成說明檔（另存為 `NN-R<n>-brief.md`）交給審查者。
   整個檔案系統唯讀，只有 clone 與工作區可寫，並遮蔽 SSH 與 git／gh 帳密。
2. **確認報告有效**：exit code 為 0，且報告含 Spec 與 Standards 兩節，各有檢查結果、擋關問題、建議。
   - 只有 exit 0 才會寫出報告；其他結果不會覆蓋既有報告。沒有報告時，先查 `NN-R<n>-incomplete.md`。
   - exit 6：審查完成、報告有效，但檢查有失敗。失敗本身是擋關問題（見擋關條件），修好或開票查明前不交驗收；重跑通過不算修好。
   - exit 3：審查者改了 clone 中被追蹤的檔案，結果無效。
   - 逾時（124）或其他失敗：查核紀錄存在 `NN-R<n>-incomplete.md`，標為未完成。用同一組參數重跑一次，
     腳本會把紀錄交給審查者，查完剩餘範圍才算完成。仍失敗就回報使用者，不當成沒有問題。
   - 每次執行的耗時與結果記在 `reviews/review-log.tsv`，用來評估之後是否需要自動續跑。
3. **分類**：
   - 擋關問題補測試修正後跑第 2 輪；其他問題寫進 backlog。
   - 不同意審查 Agent 的判定時，不自行推翻，列給使用者裁決。
