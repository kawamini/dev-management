#!/bin/sh
# エージェントがファイルを書いた後（PostToolUse）に呼ばれる。議事録がオンの間に書いたファイルが議事録なら、その場所を会話ごとの状態に書き込む
# （core/scripts/gijiroku.py）。標準入力は hook の入力の JSON。文は何も渡さない。python3 が無い環境では何もしない
root="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
command -v python3 >/dev/null 2>&1 || exit 0
exec python3 "$root/core/scripts/gijiroku.py" written
