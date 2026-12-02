#!/usr/bin/env python3
"""在隔離環境中執行審查 Agent。

整個檔案系統以唯讀掛載；只有本次審查的拋棄式 clone 與 Agent 自己的狀態目錄可寫，
並遮蔽 SSH 金鑰與 git／gh 帳密。審查者可以在 clone 裡執行任何指令，
都不會影響被審查的 repo。

用法：
  python3 review_sandbox.py --agent grok --rev <commit> --brief <說明檔> --out <報告>

結束代碼：0 審查完成；3 審查者改了 clone 中被追蹤的檔案或移動了 HEAD（報告無效）；
其他值為 Agent 或環境失敗。
"""

import argparse
import json
import os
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


def git(*args: str, cwd: Path) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", required=True)
    parser.add_argument("--rev", required=True)
    parser.add_argument("--brief", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--keep", action="store_true", help="結束後保留隔離工作區")
    args = parser.parse_args()

    config = json.loads((HERE / "cli-agents.json").read_text(encoding="utf-8"))
    agent = config["agents"][args.agent]
    repo = Path(git("rev-parse", "--show-toplevel", cwd=Path.cwd()))
    rev = git("rev-parse", args.rev, cwd=repo)

    base = SANDBOX_ROOT / f"{repo.name}-{rev[:7]}-{int(time.time())}"
    work = base / "repo"
    base.mkdir(parents=True)
    subprocess.run(["git", "clone", "-q", "--no-local", str(repo), str(work)], check=True)
    git("checkout", "-q", "--detach", rev, cwd=work)
    git("remote", "remove", "origin", cwd=work)
    brief = base / "brief.md"
    shutil.copyfile(args.brief, brief)

    setup = config.get("sandbox", {}).get("setup")
    if setup:
        log = base / "setup.log"
        with log.open("w") as handle:
            result = subprocess.run(setup, shell=True, cwd=work, stdout=handle, stderr=subprocess.STDOUT)
        if result.returncode != 0:
            print(f"review-sandbox: 環境準備失敗，見 {log}", file=sys.stderr)
            return 4

    command = [part.replace("{brief}", str(brief)).replace("{model}", agent.get("model") or "")
               for part in agent["command"]]
    bwrap = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
             "--bind", str(base), str(base), "--die-with-parent", "--chdir", str(work)]
    for state in agent.get("state_dirs", []):
        path = Path(os.path.expanduser(state))
        path.mkdir(parents=True, exist_ok=True)
        bwrap += ["--bind", str(path), str(path)]
    for hidden in HIDDEN_DIRS:
        if hidden.exists():
            bwrap += ["--tmpfs", str(hidden)]
    for hidden in HIDDEN_FILES:
        if hidden.exists():
            bwrap += ["--ro-bind", "/dev/null", str(hidden)]

    env = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN", "CLAUDECODE")}
    env["PATH"] = f"{work / '.venv' / 'bin'}:{env.get('PATH', '')}"
    args.out.parent.mkdir(parents=True, exist_ok=True)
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
