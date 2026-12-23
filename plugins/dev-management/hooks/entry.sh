#!/bin/sh
# 依頼の判定（core/ENTRY.md）をエージェントの入力に加える。UserPromptSubmit の hook からは引数なしで、
# SessionStart の hook からは引数 SessionStart を付けて呼ばれる。どちらで全文を入れ、どちらで短い合図（core/ENTRY_CUE.md）を
# 入れるかは、core/scripts/give_entry.py が決める。
# ENTRY.md の中の {{ROOT}} は、このプラグインの絶対パスに置き換える
# （エージェントは環境変数を読めないので、手順のファイルを開けるように実際のパスを渡す）。
# Claude Code と Copilot のどちらにも届くよう、文を渡す JSON（core/scripts/harness.py の context_output）で出す（core/scripts/give_entry.py）。
# python3 が無い環境では、Claude Code にだけ届く素の文で、発言のたびに全文を出す（Copilot は素の文を読まない）。
root="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
entry="$root/core/ENTRY.md"
if [ ! -f "$entry" ]; then
  # 依頼の判定が無くても、ユーザーの発言は止めない（終了コード 0、何も出さない）
  exit 0
fi
if command -v python3 >/dev/null 2>&1; then
  # 標準入力の hook の入力は、試用のログ（core/scripts/trial_log.py）に発言を残すのに使う
  exec python3 "$root/core/scripts/give_entry.py" "$root" "$@"
elif [ "$1" != "SessionStart" ]; then
  sed "s|{{ROOT}}|$root|g" "$entry"
fi
