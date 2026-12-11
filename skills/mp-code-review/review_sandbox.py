#!/usr/bin/env python3
"""在隔離環境中執行審查 Agent。

整個檔案系統以唯讀掛載；只有本次審查的拋棄式 clone 與 Agent 自己的狀態目錄可寫，
並遮蔽 SSH 金鑰與 git／gh 帳密。審查者可以在 clone 裡執行任何指令，
都不會影響被審查的 repo。

用法：
  python3 review_sandbox.py --agent codex --ticket <工作票> --base <比較基準> \
    --rev <送審 commit> --round <n> --out <報告> [--blocking <擋關問題清單>]

說明檔由 brief.md 範本自動組成：票文、WORKFLOW.md 的擋關條件、diff，以及在 clone 中先跑好的
檢查結果。

檢查預設是本票的局部驗證：工作票「### 局部驗證」一節的 sh／bash 區塊，每行一個指令，從 repo 根目錄執行
（`#` 開頭為註解）；工作票沒有這一節時拒絕執行。完整檢查由 PR 的 CI 負責；加 --full 時改跑 git config 的
workflow.check（可多筆）。環境準備由 workflow.setup（一筆）宣告。說明檔另存在報告旁的 <報告>-brief.md。

審查者每完成一項查核就寫進查核紀錄。只有審查成功才寫出報告，失敗不會覆蓋既有報告；
失敗或逾時則把查核紀錄存成 <報告>-incomplete.md，下次對同一 commit 與輪次重跑時自動帶入。
每次執行都在報告目錄的 review-log.tsv 記下耗時與結果。

結束代碼：0 審查完成；6 審查完成但檢查有失敗（報告有效；失敗本身就是擋關問題，不得交驗收）；
3 審查者改了 clone 中被追蹤的檔案或移動了 HEAD（報告無效）；5 報告是空的；124 逾時；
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
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path.home()
SANDBOX_ROOT = HOME / ".cache" / "review-sandbox"
HIDDEN_DIRS = [HOME / ".ssh", HOME / ".config" / "gh", HOME / ".gnupg"]
HIDDEN_FILES = [HOME / ".git-credentials"]
CHECK_TAIL_LINES = 20
PROGRESS_HEADING = "## 查核紀錄"


def git(*args: str, cwd: Path) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def repo_config(repo: Path, key: str) -> list[str]:
    result = subprocess.run(["git", "config", "--get-all", key], cwd=repo, capture_output=True, text=True)
    return [line for line in result.stdout.splitlines() if line.strip()]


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


CHECKS_FAILED = 6


LOCAL_HEADING = "### 局部驗證"


def local_checks(ticket: str) -> list[str]:
    """工作票「### 局部驗證」一節第一個 sh／bash 區塊中的指令（每行一個，略過空行與 # 註解）。

    逐行讀：程式碼區塊裡以 # 開頭的註解不是標題，不會讓這一節提早結束。
    """
    in_section, in_block, commands = False, False, []
    for line in ticket.splitlines():
        stripped = line.strip()
        if in_block:
            if stripped.startswith("```"):
                return commands
            if stripped and not stripped.startswith("#"):
                commands.append(stripped)
        elif in_section:
            if re.match(r"#{1,3} ", line):
                return []
            if re.fullmatch(r"```(?:sh|bash)?", stripped):
                in_block = True
        elif line.startswith(LOCAL_HEADING):
            in_section = True
    return commands


def run_checks(checks: list[str], bwrap: list[str], env: dict[str, str]) -> tuple[str, list[str]]:
    """在隔離環境中跑檢查，回傳給說明檔的摘要（結束代碼與輸出末段），以及失敗的檢查。"""
    parts, failed = [], []
    for check in checks:
        try:
            result = subprocess.run([*bwrap, "--", "sh", "-c", check], env=env, capture_output=True,
                                    text=True, timeout=600)
            status, output = f"結束代碼 {result.returncode}", result.stdout + result.stderr
            if result.returncode != 0:
                failed.append(check)
        except subprocess.TimeoutExpired:
            status, output = "逾時（600 秒）", ""
            failed.append(check)
        tail = "\n".join(output.rstrip().splitlines()[-CHECK_TAIL_LINES:])
        parts.append(f"- `{check}`：{status}\n\n```text\n{tail}\n```")
    return "\n\n".join(parts), failed


def workflow_section(heading: str, paragraphs: int | None = None) -> str:
    """WORKFLOW.md 中某一節的內容；paragraphs 指定只取前幾段。"""
    workflow = (HERE.parent / "WORKFLOW.md").read_text(encoding="utf-8")
    match = re.search(rf"^## {heading}\n(.*?)(?=^## )", workflow, re.S | re.M)
    if match is None:
        raise SystemExit(f"review-sandbox: WORKFLOW.md 找不到「{heading}」一節")
    return "\n\n".join(match.group(1).strip().split("\n\n")[:paragraphs])


def compose_brief(values: dict[str, str]) -> str:
    template = (HERE / "brief.md").read_text(encoding="utf-8")
    # 一次替換，避免 diff 或票文中的文字又被當成欄位。
    return re.sub(r"<<(\w+)>>", lambda m: values[m.group(1)], template)


def previous_progress(incomplete: Path, key: str) -> str:
    """前次未完成審查的查核紀錄；只沿用同一 commit 與輪次的紀錄。"""
    if not incomplete.exists():
        return ""
    text = incomplete.read_text(encoding="utf-8")
    if key not in text.splitlines()[0]:
        return ""
    section = text.split(PROGRESS_HEADING, 1)[-1].split("\n## ", 1)[0]
    return section.strip()


def save_incomplete(incomplete: Path, key: str, reason: str, progress: str, output: str) -> None:
    incomplete.write_text(
        f"<!-- review-incomplete {key} -->\n"
        f"# 未完成的審查：{reason}\n\n"
        "這不是有效報告。重跑同一 commit 與輪次時，下列紀錄會自動交給審查者參考。\n\n"
        f"{PROGRESS_HEADING}\n\n{progress.strip() or '（沒有紀錄）'}\n\n"
        f"## 審查者輸出（中斷前）\n\n{output.strip() or '（沒有輸出）'}\n",
        encoding="utf-8",
    )


def log_run(log: Path, fields: list[str]) -> None:
    header = "time\tticket\tround\tagent\trev\texit\tseconds\tresumed\n"
    with log.open("a", encoding="utf-8") as handle:
        if handle.tell() == 0:
            handle.write(header)
        handle.write("\t".join(fields) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", required=True)
    parser.add_argument("--ticket", required=True, type=Path)
    parser.add_argument("--base", required=True, help="比較基準：第 1 輪為本票開工前的 commit，第 2 輪為第 1 輪送審的 commit")
    parser.add_argument("--rev", required=True)
    # 停損（最多 2 輪）由 WORKFLOW.md 規範；使用者核准破例時可跑第 3 輪。
    parser.add_argument("--round", required=True, type=int)
    parser.add_argument("--blocking", type=Path, help="第 2 輪起必填：前一輪的擋關問題清單")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--keep", action="store_true", help="結束後保留隔離工作區")
    parser.add_argument("--brief-only", action="store_true", help="只組說明檔，不執行審查者")
    parser.add_argument("--full", action="store_true",
                        help="改跑完整檢查（git config 的 workflow.check），不跑工作票的局部驗證")
    args = parser.parse_args()
    if args.round < 1:
        parser.error("--round 從 1 開始")
    if args.round >= 2 and args.blocking is None:
        parser.error("第 2 輪起需要 --blocking")

    config = json.loads((HERE / "cli-agents.json").read_text(encoding="utf-8"))
    agent = config["agents"][args.agent]
    repo = Path(git("rev-parse", "--show-toplevel", cwd=Path.cwd()))
    if args.full:
        checks_declared = repo_config(repo, "workflow.check")
        if not checks_declared:
            raise SystemExit("review-sandbox: 本 repo 未宣告完整檢查，請以 git config --add workflow.check '<指令>' 設定")
        checks_kind = "完整檢查（workflow.check）"
    else:
        checks_declared = local_checks(args.ticket.read_text(encoding="utf-8"))
        if not checks_declared:
            raise SystemExit(f"review-sandbox: 工作票沒有「{LOCAL_HEADING}」一節的指令區塊；"
                             "請照 WORKFLOW.md「TDD 證據」記下本票的局部驗證指令，或加 --full 跑完整檢查")
        checks_kind = "本票的局部驗證（工作票「局部驗證」一節）"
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
    # 第 2 輪的比較基準可能是已被 amend 取代的 commit，clone 不會帶到，另外取回。
    git("fetch", "-q", str(repo), base_rev, cwd=work)
    git("remote", "remove", "origin", cwd=work)

    for setup in repo_config(repo, "workflow.setup"):
        log = base / "setup.log"
        with log.open("a") as handle:
            result = subprocess.run(setup, shell=True, cwd=work, stdout=handle, stderr=subprocess.STDOUT)
        if result.returncode != 0:
            print(f"review-sandbox: 環境準備失敗，見 {log}", file=sys.stderr)
            return 4

    env = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN", "CLAUDECODE")}
    env["PATH"] = f"{work / '.venv' / 'bin'}:{env.get('PATH', '')}"
    bwrap = isolation(base, work)
    incomplete = args.out.with_name(args.out.stem + "-incomplete.md")
    key = f"rev={rev} round={args.round}"
    previous = previous_progress(incomplete, key)
    progress = base / "progress.md"
    (base / "scratch").mkdir()
    progress.write_text(previous + "\n" if previous else "", encoding="utf-8")
    checks, failed_checks = run_checks(checks_declared, bwrap, env)
    if git("status", "--porcelain", "--untracked-files=no", cwd=work):
        print(f"review-sandbox: 檢查改了被追蹤的檔案，工作區保留在 {base}", file=sys.stderr)
        return 4
    text = compose_brief({
        "TICKET_ID": args.ticket.name.split("-", 1)[0],
        "ROUND": str(args.round),
        "REV": rev, "REV_SHORT": rev[:7], "BASE": base_rev, "BASE_SHORT": base_rev[:7],
        "CHECKS": checks, "CHECKS_KIND": checks_kind,
        "TICKET": args.ticket.read_text(encoding="utf-8").strip(),
        # 擋關條件只取說明與表格：之後寫 backlog 的指示是給實作者的，審查者只需列為建議。
        "BLOCKING_RULES": workflow_section("擋關條件", paragraphs=2),
        # Standards 只取表格：第一段是給實作者的做法說明。
        "STANDARDS": workflow_section("Standards").split("\n\n", 1)[1],
        "BLOCKING_ISSUES": args.blocking.read_text(encoding="utf-8").strip() if args.blocking else "（第 1 輪不適用）",
        "DIFF": diff,
        "PROGRESS": str(progress),
        "WORKSPACE": str(base / "scratch"),
        "PREVIOUS_NOTE": (
            "檔案裡已有前次未完成審查的紀錄。可沿用其依據，優先查還沒有紀錄的項目；最終報告仍要涵蓋全部範圍。"
            if previous else "目前沒有前次紀錄。"
        ),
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
    raw, raw_err = base / "report.md", base / "stderr.txt"
    started = time.monotonic()
    with raw.open("w") as out, raw_err.open("w") as err:
        try:
            result = subprocess.run([*bwrap, "--", *command], stdin=stdin, stdout=out, stderr=err,
                                    env=env, timeout=args.timeout)
            code = result.returncode
        except subprocess.TimeoutExpired:
            print(f"review-sandbox: 逾時（{args.timeout} 秒）", file=sys.stderr)
            code = 124
    seconds = int(time.monotonic() - started)
    output = raw.read_text(encoding="utf-8", errors="replace")
    if code == 0 and not output.strip():
        print("review-sandbox: 報告是空的", file=sys.stderr)
        code = 5

    changed = git("status", "--porcelain", "--untracked-files=no", cwd=work)
    moved = git("rev-parse", "HEAD", cwd=work) != rev
    if changed or moved:
        print(f"review-sandbox: 審查者改了被追蹤的檔案或 HEAD，報告無效。工作區保留在 {base}", file=sys.stderr)
        if changed:
            print(changed, file=sys.stderr)
        code = 3
    elif code == 0:
        args.out.write_text(output, encoding="utf-8")
        incomplete.unlink(missing_ok=True)
        if failed_checks:
            # 檢查失敗不因「偶發」而放行：審查報告照寫，但以獨立的結束代碼讓呼叫端擋下。
            print("review-sandbox: 檢查未過：" + "；".join(failed_checks), file=sys.stderr)
            code = CHECKS_FAILED
    else:
        reason = {124: f"逾時（{args.timeout} 秒）", 5: "報告是空的"}.get(code, f"審查者結束代碼 {code}")
        save_incomplete(incomplete, key, reason,
                        progress.read_text(encoding="utf-8", errors="replace"), output)
        print(f"review-sandbox: 未完成，查核紀錄存於 {incomplete}", file=sys.stderr)
    errors = raw_err.read_text(encoding="utf-8", errors="replace")
    if errors.strip():
        args.out.with_suffix(".stderr").write_text(errors, encoding="utf-8")
    log_run(args.out.parent / "review-log.tsv", [
        datetime.now().isoformat(timespec="seconds"), args.ticket.name, str(args.round), args.agent,
        rev[:7], str(code), str(seconds), "yes" if previous else "no",
    ])
    if code != 3 and not args.keep:
        shutil.rmtree(base, ignore_errors=True)
    return code

if __name__ == "__main__":
    sys.exit(main())
