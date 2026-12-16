#!/bin/sh
# 入口（core/ENTRY.md）をエージェントの入力に加える。UserPromptSubmit の hook から呼ばれる。
# ENTRY.md の中の {{ROOT}} は、このプラグインの絶対パスに置き換える
# （エージェントは環境変数を読めないので、手順のファイルを開けるように実際のパスを渡す）。
# Claude Code と Copilot のどちらにも届くよう、文を渡す JSON（core/scripts/harness.py の context_output）で出す。
# python3 が無い環境では、Claude Code にだけ届く素の文で出す（Copilot は素の文を読まない）。
root="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
entry="$root/core/ENTRY.md"
if [ ! -f "$entry" ]; then
  # 入口が無くても、ユーザーの発言は止めない（終了コード 0、何も出さない）
  exit 0
fi
if command -v python3 >/dev/null 2>&1; then
  sed "s|{{ROOT}}|$root|g" "$entry" | python3 -c "import sys; sys.path.insert(0, sys.argv[1]); from harness import context_output; print(context_output('UserPromptSubmit', sys.stdin.read()))" "$root/core/scripts"
else
  sed "s|{{ROOT}}|$root|g" "$entry"
fi
