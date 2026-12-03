---
name: mp-implement
description: "依照使用者核准的工作票實作功能，通過必要檢查後交由 mp-code-review 審查。"
disable-model-invocation: true
---

依 `../WORKFLOW.md` 實作使用者指定的工作票。

1. 讀工作票並說明標題。驗收標準還沒經使用者核准時，先擬好給使用者核准，不要開工。
2. 透過 Skill 工具呼叫 `mp-tdd` 寫本票的自檢，commit 後呼叫 `mp-code-review` 做自檢審查。
3. 自檢全部有效後，用 `mp-tdd` 一次讓一條驗收標準通過。
4. 跑 `AGENTS.md` 的必要檢查，全過後 commit 到目前分支，再呼叫 `mp-code-review` 做程式審查。
5. 在工作票的 `## 驗收結果` 寫下結果，交使用者驗收。
