#!/bin/sh
# 応答を終える前に、工程表の中の応答が工程のとおりにできているかを確かめる（core/scripts/check_response.py）。
# Stop の hook から呼ばれる。標準入力の JSON をそのまま渡す。python3 が無い環境では何もしない（応答を止めない）。
root="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
command -v python3 >/dev/null 2>&1 || exit 0
exec python3 "$root/core/scripts/check_response.py" --hook
