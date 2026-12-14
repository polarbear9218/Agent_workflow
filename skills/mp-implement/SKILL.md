---
name: mp-implement
description: "依照使用者核准的工作票實作功能，通過局部驗證後交由 mp-code-review 審查，PR 的完整檢查通過後交驗收。"
disable-model-invocation: true
---

依 `../WORKFLOW.md` 實作使用者指定的工作票。

1. 讀工作票並說明標題。驗收標準還沒經使用者核准時，先擬好給使用者核准，不要開工。
2. 在 `## 驗收結果` 列出要新增或修改的 Test Case（編號與標題、輸入、預期結果、測試邊界）與其他驗證。
3. 透過 Skill 工具呼叫 `mp-tdd`：逐一對每個 Test Case 做 Red → Green →（需要時）Refactor；依風險做錯誤實作。
4. 跑本票的局部驗證（`../WORKFLOW.md`「驗證範圍」），通過後把本票做成一個 commit（步驟 4），再呼叫 `mp-code-review`。
5. 依使用者指示 push 並開啟或更新 PR；等最新 PR 版本的完整檢查（GitHub Actions）全部通過，在 `## 驗收結果` 補上結果與
   CI 連結，交使用者驗收。
