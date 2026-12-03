#!/usr/bin/env python3
"""在隔離環境中執行審查 Agent。

整個檔案系統以唯讀掛載；只有本次審查的拋棄式 clone 與 Agent 自己的狀態目錄可寫，
並遮蔽 SSH 金鑰與 git／gh 帳密。審查者可以在 clone 裡執行任何指令，
都不會影響被審查的 repo。

用法：
  python3 review_sandbox.py --agent grok --ticket <工作票> --base <比較基準> --rev <送審 commit> \
    --round <n> --out <報告> [--blocking <擋關問題清單>]

說明檔由 brief.md 範本自動組成：票文、WORKFLOW.md 的擋關條件、diff，以及在 clone 中先跑好的
必要檢查（cli-agents.json 的 sandbox.checks）結果。說明檔另存在報告旁的 <報告>-brief.md。

結束代碼：0 審查完成；3 審查者改了 clone 中被追蹤的檔案或移動了 HEAD（報告無效）；
其他值為 Agent 或環境失敗。
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path.home()
SANDBOX_ROOT = HOME / ".cache" / "review-sandbox"
HIDDEN_DIRS = [HOME / ".ssh", HOME / ".config" / "gh", HOME / ".gnupg"]
HIDDEN_FILES = [HOME / ".git-credentials"]
CHECK_TAIL_LINES = 20


def git(*args: str, cwd: Path) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def isolation(base: Path, work: Path) -> list[str]:
    """bwrap 參數：整個檔案系統唯讀，只有 base 可寫，帳密遮蔽。"""
    args = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
            "--bind", str(base), str(base), "--die-with-parent", "--chdir", str(work)]
    for hidden in HIDDEN_DIRS:
        if hidden.exists():
            args += ["--tmpfs", str(hidden)]
    for hidden in HIDDEN_FILES:
        if hidden.exists():
            args += ["--ro-bind", "/dev/null", str(hidden)]
    return args


def run_checks(checks: list[str], bwrap: list[str], env: dict[str, str]) -> str:
    """在隔離環境中跑必要檢查，回傳給說明檔的摘要（結束代碼與輸出末段）。"""
    if not checks:
        return "（本 repo 未宣告必要檢查）"
    parts = []
    for check in checks:
        try:
            result = subprocess.run([*bwrap, "--", "sh", "-c", check], env=env, capture_output=True,
                                    text=True, timeout=600)
            status, output = f"結束代碼 {result.returncode}", result.stdout + result.stderr
        except subprocess.TimeoutExpired:
            status, output = "逾時（600 秒）", ""
        tail = "\n".join(output.rstrip().splitlines()[-CHECK_TAIL_LINES:])
        parts.append(f"- `{check}`：{status}\n\n```text\n{tail}\n```")
    return "\n\n".join(parts)


def blocking_rules() -> str:
    workflow = (HERE.parent / "WORKFLOW.md").read_text(encoding="utf-8")
    match = re.search(r"^## 擋關條件\n(.*?)(?=^## )", workflow, re.S | re.M)
    if match is None:
        raise SystemExit("review-sandbox: WORKFLOW.md 找不到「擋關條件」一節")
    # 只取說明與表格；之後寫 backlog 的指示是給實作者的，審查者只需列為建議。
    return "\n\n".join(match.group(1).strip().split("\n\n")[:2])


def compose_brief(values: dict[str, str]) -> str:
    template = (HERE / "brief.md").read_text(encoding="utf-8")
    # 一次替換，避免 diff 或票文中的文字又被當成欄位。
    return re.sub(r"<<(\w+)>>", lambda m: values[m.group(1)], template)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", required=True)
    parser.add_argument("--ticket", required=True, type=Path)
    parser.add_argument("--base", required=True, help="比較基準：第 1 輪為本票開工前的 commit，第 2 輪為第 1 輪送審的 commit")
    parser.add_argument("--rev", required=True)
    parser.add_argument("--round", required=True, type=int, choices=[1, 2])
    parser.add_argument("--blocking", type=Path, help="第 2 輪必填：第 1 輪的擋關問題清單")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--keep", action="store_true", help="結束後保留隔離工作區")
    parser.add_argument("--brief-only", action="store_true", help="只組說明檔，不執行審查者")
    args = parser.parse_args()
    if args.round == 2 and args.blocking is None:
        parser.error("第 2 輪需要 --blocking")

    config = json.loads((HERE / "cli-agents.json").read_text(encoding="utf-8"))
    agent = config["agents"][args.agent]
    repo = Path(git("rev-parse", "--show-toplevel", cwd=Path.cwd()))
    rev = git("rev-parse", args.rev, cwd=repo)
    base_rev = git("rev-parse", args.base, cwd=repo)
    diff = git("diff", f"{base_rev}..{rev}", cwd=repo)
    if not diff:
        raise SystemExit(f"review-sandbox: {args.base}..{args.rev} 沒有差異")

    base = SANDBOX_ROOT / f"{repo.name}-{rev[:7]}-{int(time.time())}"
    work = base / "repo"
    base.mkdir(parents=True)
    subprocess.run(["git", "clone", "-q", "--no-local", str(repo), str(work)], check=True)
    git("checkout", "-q", "--detach", rev, cwd=work)
    git("remote", "remove", "origin", cwd=work)

    setup = config.get("sandbox", {}).get("setup")
    if setup:
        log = base / "setup.log"
        with log.open("w") as handle:
            result = subprocess.run(setup, shell=True, cwd=work, stdout=handle, stderr=subprocess.STDOUT)
        if result.returncode != 0:
            print(f"review-sandbox: 環境準備失敗，見 {log}", file=sys.stderr)
            return 4

    env = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN", "CLAUDECODE")}
    env["PATH"] = f"{work / '.venv' / 'bin'}:{env.get('PATH', '')}"
    bwrap = isolation(base, work)
    checks = run_checks(config.get("sandbox", {}).get("checks", []), bwrap, env)
    if git("status", "--porcelain", "--untracked-files=no", cwd=work):
        print(f"review-sandbox: 必要檢查改了被追蹤的檔案，工作區保留在 {base}", file=sys.stderr)
        return 4
    text = compose_brief({
        "TICKET_ID": args.ticket.name.split("-", 1)[0],
        "ROUND": str(args.round),
        "REV": rev, "REV_SHORT": rev[:7], "BASE": base_rev, "BASE_SHORT": base_rev[:7],
        "CHECKS": checks,
        "TICKET": args.ticket.read_text(encoding="utf-8").strip(),
        "BLOCKING_RULES": blocking_rules(),
        "BLOCKING_ISSUES": args.blocking.read_text(encoding="utf-8").strip() if args.blocking else "（第 1 輪不適用）",
        "DIFF": diff,
    })
    brief = base / "brief.md"
    brief.write_text(text, encoding="utf-8")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.with_name(args.out.stem + "-brief.md").write_text(text, encoding="utf-8")
    if args.brief_only:
        shutil.rmtree(base, ignore_errors=True)
        return 0

    command = [part.replace("{brief}", str(brief)).replace("{model}", agent.get("model") or "")
               for part in agent["command"]]
    for state in agent.get("state_dirs", []):
        path = Path(os.path.expanduser(state))
        path.mkdir(parents=True, exist_ok=True)
        bwrap += ["--bind", str(path), str(path)]
    stdin = brief.open() if agent.get("stdin") == "brief" else subprocess.DEVNULL
    with args.out.open("w") as out, args.out.with_suffix(".stderr").open("w") as err:
        try:
            result = subprocess.run([*bwrap, "--", *command], stdin=stdin, stdout=out, stderr=err,
                                    env=env, timeout=args.timeout)
            code = result.returncode
        except subprocess.TimeoutExpired:
            print(f"review-sandbox: 逾時（{args.timeout} 秒）", file=sys.stderr)
            code = 124

    changed = git("status", "--porcelain", "--untracked-files=no", cwd=work)
    moved = git("rev-parse", "HEAD", cwd=work) != rev
    if changed or moved:
        print(f"review-sandbox: 審查者改了被追蹤的檔案或 HEAD，報告無效。工作區保留在 {base}", file=sys.stderr)
        if changed:
            print(changed, file=sys.stderr)
        return 3
    if not args.keep:
        shutil.rmtree(base, ignore_errors=True)
    if code == 0 and args.out.stat().st_size == 0:
        print("review-sandbox: 報告是空的", file=sys.stderr)
        return 5
    return code


if __name__ == "__main__":
    sys.exit(main())
