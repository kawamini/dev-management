#!/bin/sh
# エージェントが工程のファイルを開いた直後に、その工程で使うノウハウの中身を渡す（core/scripts/give_knowledge.py）。
# PostToolUse の hook（Read）から呼ばれる。標準入力の JSON をそのまま渡す。python3 が無い環境では何もしない。
root="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
command -v python3 >/dev/null 2>&1 || exit 0
exec python3 "$root/core/scripts/give_knowledge.py"
