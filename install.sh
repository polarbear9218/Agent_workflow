#!/bin/sh
# 把這套工作流程掛到目標 repo，且不進目標 repo 的 git。
# 用法：./install.sh /path/to/repo
set -eu
here=$(cd "$(dirname "$0")" && pwd)
target=$(cd "${1:?用法：install.sh <repo>}" && pwd)

if [ -e "$target/.claude/skills" ] && [ ! -L "$target/.claude/skills" ]; then
    echo "$target/.claude/skills 已存在且不是 symlink，請先移走。" >&2
    exit 1
fi
if [ -e "$target/AGENTS.md" ] && [ ! -L "$target/AGENTS.md" ]; then
    echo "$target/AGENTS.md 已存在且不是 symlink，請先移走。" >&2
    exit 1
fi

mkdir -p "$target/.claude"
ln -sfn "$here/skills" "$target/.claude/skills"
ln -sfn "$here/AGENTS.md" "$target/AGENTS.md"

exclude="$target/.git/info/exclude"
for pattern in /AGENTS.md /.claude/ /.scratch/; do
    grep -qxF "$pattern" "$exclude" 2>/dev/null || echo "$pattern" >> "$exclude"
done

git -C "$target" config core.hooksPath "$here/hooks"
echo "已安裝到 $target"
if ! git -C "$target" config --get workflow.precommit >/dev/null; then
    echo "尚未宣告檢查：pre-commit 會拒絕 commit。設定方式見 README 的「宣告檢查」。" >&2
fi
