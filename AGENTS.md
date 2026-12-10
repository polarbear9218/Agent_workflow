# Agent 指引

用繁體中文（臺灣用語）溝通；程式識別字、指令與路徑維持原文。

- 產品需求：`docs/requirements.md`；用語：`GLOSSARY.md`；架構決策：`docs/adr/`。
- 開發流程：`.claude/skills/WORKFLOW.md`。工作票與紀錄放在本機 `.scratch/`，不 commit。
- 未經指示不 push、不 merge 到 main。
- 前端測試與真瀏覽器的差異：jsdom 的版面訊號見 `frontend/src/test-setup.ts`，全域樣式見 `frontend/src/App.tsx` 的註解；通過的 Vitest 測試不顯示 console 輸出，除錯時加 `--silent=false`。

## 必要檢查

以 git config 的 `workflow.check` 為準（`git config --get-all workflow.check`）：每一筆都要在 repo 根目錄跑過、全部通過。審查隔離環境跑的也是同一組；環境準備見 `workflow.setup`。目前包含根目錄、`backend/`、`frontend/` 的測試、型別與 lint 檢查。
