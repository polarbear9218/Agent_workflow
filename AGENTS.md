# Agent 指引

用繁體中文（臺灣用語）溝通；程式識別字、指令與路徑維持原文。

- 產品需求：`docs/requirements.md`；用語：`GLOSSARY.md`；架構決策：`docs/adr/`。
- 開發流程：`.claude/skills/WORKFLOW.md`。工作票與紀錄放在本機 `.scratch/`，不 commit。
- 未經指示不 push、不 merge 到 main。
- 前端測試與真瀏覽器的差異：jsdom 的版面訊號見 `frontend/src/test-setup.ts`，全域樣式見 `frontend/src/App.tsx` 的註解；通過的 Vitest 測試不顯示 console 輸出，除錯時加 `--silent=false`。

## 檢查

- **局部驗證**（commit 前）：本票的 Test Case、直接受影響的既有測試，以及相關的型別與 lint；範圍規則見 `.claude/skills/WORKFLOW.md`「驗證範圍」。
- **完整檢查**：git config 的 `workflow.check`（`git config --get-all workflow.check`），目前包含根目錄、`backend/`、`frontend/` 的測試、型別與 lint。審查隔離環境在送審時只跑工作票的局部驗證（加 `--full` 時跑這一組；環境準備見 `workflow.setup`）；GitHub Actions（`.github/workflows/checks.yml`）在 PR 上跑同一組，另加以 PR 版本建置的容器檢查。修改其中一邊時，另一邊一起改。
- 只有最新 PR 版本的完整檢查全部通過，才能交使用者驗收。
