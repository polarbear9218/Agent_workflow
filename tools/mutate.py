#!/usr/bin/env python3
"""依 JSON 清單逐一套用改壞版本、執行自檢、還原，輸出可貼入證據表的 Markdown。

結果分三種：
- 抓到：自檢退出碼 1，輸出含 expected_failure。
- 漏掉：自檢通過（退出碼 0）。
- 無效：其他一切（舊字串不唯一、檔案不在 repo、逾時、退出碼不是 0／1、失敗原因不是預期的斷言、
  改動了 reports/ 或其他來源）。無效的版本要修正後重跑，不能當成抓到或漏掉。

check 是 argv 陣列，直接執行、不經 shell；其中的 {tmp} 換成每輪獨立的暫存目錄，用來指定報告輸出位置。
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

CAUGHT, MISSED, INVALID = "抓到", "漏掉", "無效"


def snapshot(root: Path) -> dict[str, bytes] | None:
    if not root.exists():
        return None
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def restore(root: Path, before: dict[str, bytes] | None) -> None:
    for path in sorted(root.rglob("*"), reverse=True) if root.exists() else []:
        if path.is_file() and (before is None or str(path.relative_to(root)) not in before):
            path.unlink()
    for name, data in (before or {}).items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    if root.exists():
        for path in sorted(root.rglob("*"), reverse=True):
            if path.is_dir() and not any(path.iterdir()):
                path.rmdir()
        if before is None and not any(root.iterdir()):
            root.rmdir()


def git_diff(root: Path) -> bytes:
    return subprocess.check_output(["git", "diff", "--binary", "HEAD", "--"], cwd=root)


def _stop(signum: int, frame: object) -> None:
    raise KeyboardInterrupt


def run_case(case: dict, root: Path, reports: Path, log_dir: Path, index: int) -> tuple[str, int | None, str]:
    """回傳 (結果, 自檢退出碼, 短原因)。來源與 reports/ 一律還原。"""
    name = case.get("name", f"#{index}")
    path = (root / case.get("file", "")).resolve()
    if not path.is_file() or not path.is_relative_to(root) or path.is_relative_to(reports):
        return INVALID, None, "檔案不存在、不在 repo 內，或位於 reports/"
    command = case.get("check")
    if not isinstance(command, list) or not command:
        return INVALID, None, "check 必須是非空的 argv 陣列"
    original = path.read_bytes()
    old, new = case.get("old", "").encode(), case.get("new", "").encode()
    count = original.count(old) if old else 0
    if count != 1:
        return INVALID, None, f"舊字串出現 {count} 次（必須恰好 1 次），已跳過"
    expected = case.get("expected_failure", "").encode()
    if not expected:
        return INVALID, None, "缺少 expected_failure"

    before_reports = snapshot(reports)
    code: int | None = None
    output = b""
    reason = ""
    try:
        path.write_bytes(original.replace(old, new, 1))
        with tempfile.TemporaryDirectory(prefix="mutate-") as tmp:
            argv = [part.replace("{tmp}", tmp) for part in command]
            env = dict(os.environ, TMPDIR=tmp, PYTHONDONTWRITEBYTECODE="1")
            result = subprocess.run(argv, cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    timeout=case.get("timeout", 120))
            code, output = result.returncode, result.stdout
    except subprocess.TimeoutExpired:
        reason = "逾時"
    except OSError as error:
        reason = f"無法執行：{error.strerror or error}"
    finally:
        path.write_bytes(original)
        if snapshot(reports) != before_reports:
            restore(reports, before_reports)
            reason = reason or "改動了 reports/（已還原）"
    (log_dir / f"mutation-{index:02d}.log").write_bytes(output)

    if reason:
        return INVALID, code, reason
    if code == 0:
        return MISSED, code, "自檢通過"
    if code == 1 and expected in output:
        return CAUGHT, code, "出現預期的斷言"
    if code == 1:
        return INVALID, code, "失敗原因不是預期的斷言"
    return INVALID, code, f"退出碼 {code}（收集或執行錯誤）"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cases", type=Path, help="改壞清單（JSON 陣列）")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    root = args.repo.resolve()
    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    reports = root / "reports"
    log_dir = args.cases.resolve().parent / f"{args.cases.stem}-logs"
    log_dir.mkdir(exist_ok=True)
    baseline = git_diff(root)
    signal.signal(signal.SIGTERM, _stop)

    print("| 改壞版本 | 結果 | 退出碼 | 原因 |")
    print("|---|---|---|---|")
    results = []
    for index, case in enumerate(cases, 1):
        status, code, reason = run_case(case, root, reports, log_dir, index)
        results.append(status)
        name = str(case.get("name", f"#{index}")).replace("|", "\\|").replace("\n", " ")
        print(f"| {name} | {status} | {'—' if code is None else code} | {reason} |", flush=True)
        if git_diff(root) != baseline:
            print(f"停止：第 {index} 則之後 repo 的 diff 與開始前不同，請人工檢查。", file=sys.stderr)
            return 2
    print(f"\n{results.count(CAUGHT)} 抓到、{results.count(MISSED)} 漏掉、{results.count(INVALID)} 無效；"
          f"完整輸出在 {log_dir}/")
    return 0 if all(status == CAUGHT for status in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
