#!/bin/sh
# 工程表の中の応答が工程のとおりにできたかを調べ、試用のログに残す。応答は止めない（core/scripts/check_response.py）。
# Stop の hook から呼ばれる。標準入力の JSON をそのまま渡す。python3 が無い環境では何もしない。
root="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
command -v python3 >/dev/null 2>&1 || exit 0
exec python3 "$root/core/scripts/check_response.py"
