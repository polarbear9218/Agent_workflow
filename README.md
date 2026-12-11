# agent-workflow

個人的 Agent 開發流程與 skills，不放進公司 repo。

| 路徑 | 內容 |
|---|---|
| `skills/WORKFLOW.md` | 流程、擋關條件、停損與實作規範 |
| `skills/mp-implement`、`mp-tdd`、`mp-code-review` | 三個 skill |
| `skills/lessons.md` | 前一版 Athena 的歷史失敗模式 |
| `AGENTS.md` | 給目標 repo 的 Agent 指引 |
| `hooks/` | pre-commit（執行 repo 宣告的檢查）、pre-push（拒絕 push 到 main） |
| `tools/` | `mutate.py`：執行改壞清單（依風險做錯誤實作時可用，見 `mp-tdd`、`tools/mutations.md`；測試在 `tests/`） |

## 安裝到專案

```bash
./install.sh /path/to/Athena
```

會建立 `.claude/skills` 與 `AGENTS.md` 的 symlink，把它們和 `.scratch/` 寫進目標 repo 的
`.git/info/exclude`，並把 `core.hooksPath` 指到本 repo 的 `hooks/`。目標 repo 的 git 看不到這些檔案。

## 宣告檢查

各 repo 在自己的 `.git/config` 宣告要跑的檢查，不進 repo 的 git。未宣告 `workflow.precommit` 時
pre-commit 拒絕 commit；未宣告 `workflow.check` 時，審查 sandbox 的 `--full` 拒絕執行；工作票沒有局部驗證指令時，預設模式拒絕執行。

| 鍵 | 用途 |
|---|---|
| `workflow.precommit`（可多筆） | pre-commit 要跑的快速檢查 |
| `workflow.check`（可多筆） | 完整檢查：目標 repo 的 CI 在 PR 上跑同一組（兩邊一起改）；審查 sandbox 預設跑工作票的局部驗證，加 `--full` 時跑這一組 |
| `workflow.setup` | sandbox 中建立環境的指令 |

Athena 的設定：

```bash
git config workflow.setup 'python3.12 -m venv .venv && .venv/bin/pip install -q -e . -r requirements-dev.txt'
git config --add workflow.check '.venv/bin/pytest -q -p no:cacheprovider'
git config --add workflow.check '.venv/bin/python -m mypy'
git config --add workflow.check '.venv/bin/python -m ruff check .'
git config --add workflow.precommit '.venv/bin/python -m ruff check .'
git config --add workflow.precommit '.venv/bin/python -m mypy'
```
