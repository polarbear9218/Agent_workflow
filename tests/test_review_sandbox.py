"""review_sandbox.py 讀取工作票「### 局部驗證」一節的指令。

執行：python3 -m unittest discover -s tests
"""

import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "mp-code-review" / "review_sandbox.py"
spec = importlib.util.spec_from_file_location("review_sandbox", SCRIPT)
assert spec is not None and spec.loader is not None
review_sandbox = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review_sandbox)

TICKET = """# 05x：範例

## 驗收結果

### 行為案例

```sh
echo 這不是局部驗證
```

### 局部驗證

本票的案例與直接受影響的測試；改到共用的 fixture，所以擴大到整個 tests/athena/test_upload.py。

```bash
# 本票的案例
.venv/bin/pytest -q tests/athena/test_upload.py

npm --prefix frontend run typecheck
```

結果：全部通過。

### 審查

```sh
echo 也不是
```
"""


class LocalChecks(unittest.TestCase):
    def test_reads_commands_from_the_local_verification_section(self) -> None:
        self.assertEqual(review_sandbox.local_checks(TICKET), [
            ".venv/bin/pytest -q tests/athena/test_upload.py",
            "npm --prefix frontend run typecheck",
        ])

    def test_no_section_means_no_commands(self) -> None:
        self.assertEqual(review_sandbox.local_checks("# 票\n\n## 驗收結果\n\n（未開始）\n"), [])

    def test_section_without_a_block_does_not_borrow_the_next_section(self) -> None:
        ticket = "### 局部驗證\n\n只有說明，沒有指令。\n\n### 審查\n\n```sh\necho x\n```\n"
        self.assertEqual(review_sandbox.local_checks(ticket), [])


if __name__ == "__main__":
    unittest.main()
