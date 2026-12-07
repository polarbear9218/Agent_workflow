# mutate.py：執行改壞清單

尚未納入 `mp-tdd` 技能；先在 agent-workflow 以測試驗證（`python3 -m unittest discover -s tests`）。

把 JSON 清單放在本票的 `.scratch/`，在受測 repo 根目錄執行：

```bash
python3 ~/project/agent-workflow/tools/mutate.py .scratch/<feature>/mutations.json --repo .
```

每則只替換一個檔案內恰好出現一次的舊字串。`check` 是 argv 陣列，直接執行、不經 shell；
`{tmp}` 換成每輪獨立的暫存目錄，用來把報告寫到 repo 的 `reports/` 以外：

```json
[
  {
    "name": "拿掉 Title 欄",
    "file": "src/athena/report.py",
    "old": "cells.insert(2, f'<td class=\"col-caseTitle\">{escape(title)}</td>')",
    "new": "pass",
    "check": [".venv/bin/pytest", "-q", "-p", "no:cacheprovider", "--selfcheck-report-dir", "{tmp}/reports",
              "tests/athena/test_html_report.py::test_html_report_lists_passed_case"],
    "expected_failure": "Test Case ID",
    "timeout": 120
  }
]
```

結果欄：

- **抓到**：退出碼 1，輸出含 `expected_failure`（填可辨識該斷言的文字，不只填 `AssertionError`）。
- **漏掉**：自檢通過。要補斷言，或寫明這是等價改動。
- **無效**：舊字串不唯一（跳過，繼續下一則）、逾時、收集錯誤、失敗原因不是預期的斷言、改動了 `reports/`。
  修正這一則後重跑；不算抓到也不算漏掉。

原因欄只寫一句；完整輸出在清單旁的 `<清單名>-logs/`。每則跑完一定還原來源與 `reports/`；
自檢改動了其他來源時立即停止（退出碼 2），交由人工檢查。
