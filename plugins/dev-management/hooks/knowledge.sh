#!/bin/sh
# エージェントが工程のファイルを開いた直後に、その工程で使うノウハウの中身を渡す（core/scripts/give_knowledge.py）。
# 工程「渡す」のファイルのときは、行うはずの工程に抜けが無いかを調べて伝える（core/scripts/deliver.py）。
# PostToolUse の hook（Read）から呼ばれる。標準入力の JSON をそのまま渡す。python3 が無い環境では何もしない。
root="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
command -v python3 >/dev/null 2>&1 || exit 0
exec python3 "$root/core/scripts/give_knowledge.py"
