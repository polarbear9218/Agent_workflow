# Agent 指引

用繁體中文（臺灣用語）溝通；程式識別字、指令與路徑維持原文。

- 產品需求：`docs/requirements.md`；用語：`GLOSSARY.md`；架構決策：`docs/adr/`。
- 開發流程：`.claude/skills/WORKFLOW.md`。工作票與紀錄放在本機 `.scratch/`，不 commit。
- 未經指示不 push、不 merge 到 main。

## 必要檢查

```bash
.venv/bin/pytest -q
.venv/bin/python -m mypy
.venv/bin/python -m ruff check .
```
