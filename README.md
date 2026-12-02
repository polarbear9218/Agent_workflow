# agent-workflow

個人的 Agent 開發流程與 skills，不放進公司 repo。

| 路徑 | 內容 |
|---|---|
| `skills/WORKFLOW.md` | 流程、擋關條件、停損與實作規範 |
| `skills/mp-implement`、`mp-tdd`、`mp-code-review` | 三個 skill |
| `skills/lessons.md` | 前一版 Athena 的歷史失敗模式 |
| `AGENTS.md` | 給目標 repo 的 Agent 指引 |
| `hooks/` | pre-commit（ruff）、pre-push（拒絕 push 到 main） |

## 安裝到專案

```bash
./install.sh /path/to/Athena
```

會建立 `.claude/skills` 與 `AGENTS.md` 的 symlink，把它們和 `.scratch/` 寫進目標 repo 的
`.git/info/exclude`，並把 `core.hooksPath` 指到本 repo 的 `hooks/`。目標 repo 的 git 看不到這些檔案。
