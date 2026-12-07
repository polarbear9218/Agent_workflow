"""tools/mutate.py 的測試：在暫存 git repo 中以小腳本當「自檢」，確認分類、還原與跳過。

執行：python3 -m unittest discover -s tests
"""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import mutate  # noqa: E402

# 「自檢」：讀 src.py 的 VALUE，VALUE == "good" 時通過，否則以指定訊息失敗。
CHECK = """
import sys
from pathlib import Path
value = Path("src.py").read_text().split('"')[1]
mode = sys.argv[1] if len(sys.argv) > 1 else "assert"
if mode == "report":
    Path("reports").mkdir(exist_ok=True)
    Path("reports/report.html").write_text("written by check")
if mode == "tmp-report":
    out = Path(sys.argv[2])
    out.mkdir(parents=True)
    (out / "report.html").write_text("ok")
if mode == "touch-other":
    Path("other.py").write_text("changed")
if mode == "sleep":
    import time; time.sleep(5)
if mode == "exit2":
    sys.exit(2)
if value != "good":
    print("AssertionError: wrong-message" if mode == "other-assert" else "AssertionError: value is not good")
    sys.exit(1)
"""


class MutateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "src.py").write_text('VALUE = "good"  # one\nOTHER = "x"\n')
        (self.root / "other.py").write_text("original")
        (self.root / "check.py").write_text(CHECK)
        (self.root / "reports").mkdir()
        (self.root / "reports" / "report.html").write_text("user report")
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run([*git, "add", "src.py", "other.py", "check.py"], cwd=self.root, check=True)
        subprocess.run([*git, "commit", "-q", "-m", "init"], cwd=self.root, check=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def case(self, name: str, new: str = '"bad"', mode: str = "assert", **extra: object) -> dict:
        check = [sys.executable, "check.py", mode, *extra.pop("args", [])]
        return {"name": name, "file": "src.py", "old": '"good"', "new": new, "check": check,
                "expected_failure": "value is not good", **extra}

    def run_cases(self, cases: list[dict]) -> tuple[int, str]:
        path = self.root / "mutations.json"
        path.write_text(json.dumps(cases))
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = mutate.main([str(path), "--repo", str(self.root)])
        return code, out.getvalue()

    def row(self, output: str, name: str) -> list[str]:
        [line] = [line for line in output.splitlines() if line.startswith(f"| {name} |")]
        return [cell.strip() for cell in line.strip("|").split("|")]

    def assert_restored(self) -> None:
        self.assertIn('"good"', (self.root / "src.py").read_text())
        self.assertEqual((self.root / "reports" / "report.html").read_text(), "user report")

    def test_classifies_caught_missed_and_invalid(self) -> None:
        code, output = self.run_cases([
            self.case("caught"),
            self.case("missed", new='"good"'),
            self.case("wrong-assert", mode="other-assert"),
            self.case("exit2", mode="exit2"),
        ])
        self.assertEqual(code, 1)
        self.assertEqual(self.row(output, "caught")[1], "抓到")
        self.assertEqual(self.row(output, "missed")[1], "漏掉")
        self.assertEqual(self.row(output, "wrong-assert")[1:], ["無效", "1", "失敗原因不是預期的斷言"])
        self.assertEqual(self.row(output, "exit2")[1], "無效")
        self.assert_restored()

    def test_all_caught_returns_zero(self) -> None:
        code, output = self.run_cases([self.case("caught")])
        self.assertEqual(code, 0, output)

    def test_non_unique_old_is_skipped_and_next_case_runs(self) -> None:
        duplicate = {**self.case("duplicate"), "old": '"'}
        code, output = self.run_cases([duplicate, self.case("after")])
        status, _, reason = self.row(output, "duplicate")[1:]
        self.assertEqual(status, "無效")
        self.assertIn("已跳過", reason)
        self.assertEqual(self.row(output, "after")[1], "抓到")

    def test_writing_repo_reports_is_invalid_and_restored(self) -> None:
        code, output = self.run_cases([self.case("writes-reports", mode="report")])
        self.assertEqual(self.row(output, "writes-reports")[1:], ["無效", "1", "改動了 reports/（已還原）"])
        self.assert_restored()

    def test_tmp_placeholder_gives_a_temporary_report_dir(self) -> None:
        code, output = self.run_cases([self.case("tmp", mode="tmp-report", args=["{tmp}/reports"])])
        self.assertEqual(self.row(output, "tmp")[1], "抓到", output)
        self.assert_restored()

    def test_timeout_is_invalid(self) -> None:
        code, output = self.run_cases([self.case("slow", mode="sleep", timeout=1)])
        self.assertEqual(self.row(output, "slow")[1:], ["無效", "—", "逾時"])
        self.assert_restored()

    def test_reason_column_is_short_and_full_output_goes_to_log(self) -> None:
        code, output = self.run_cases([self.case("caught")])
        self.assertNotIn("AssertionError", output)
        logs = list((self.root / "mutations-logs").iterdir())
        self.assertEqual(len(logs), 1)
        self.assertIn("value is not good", logs[0].read_text())

    def test_stops_when_check_changes_other_sources(self) -> None:
        code, output = self.run_cases([self.case("touches", mode="touch-other"), self.case("never-runs")])
        self.assertEqual(code, 2)
        self.assertNotIn("never-runs", output)


if __name__ == "__main__":
    unittest.main()
