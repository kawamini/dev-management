#!/bin/sh
# エージェントがファイルを書いた後（PostToolUse）に呼ばれる。書いたファイルがスライドの編集用の HTML（.src/ の直下）なら、
# 1ファイルの HTML を作り直す（core/scripts/slide.py）。標準入力は hook の入力の JSON。作り直せなかったときだけ、文を渡す。
# python3 が無い環境では何もしない
root="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
command -v python3 >/dev/null 2>&1 || exit 0
exec python3 "$root/core/scripts/slide.py"
