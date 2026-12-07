---
name: mp-implement
description: "依照使用者核准的工作票實作功能，通過必要檢查後交由 mp-code-review 審查。"
disable-model-invocation: true
---

依 `../WORKFLOW.md` 實作使用者指定的工作票。

1. 讀工作票並說明標題。驗收標準還沒經使用者核准時，先擬好給使用者核准，不要開工。
2. 透過 Skill 工具呼叫 `mp-tdd`：紅燈、假實作綠燈、實作、錯誤實作，證據寫進 `## 驗收結果`。
3. 跑 `AGENTS.md` 的必要檢查，全過後把本票做成一個 commit（見 `../WORKFLOW.md` 步驟 3），再呼叫 `mp-code-review`。
4. 在工作票的 `## 驗收結果` 寫下結果，交使用者驗收。
