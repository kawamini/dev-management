#!/bin/sh
# 入口（core/ENTRY.md）を標準出力に出す。UserPromptSubmit の hook が、終了コード 0 の標準出力を
# エージェントの入力に加える。ENTRY.md の中の {{ROOT}} は、このプラグインの絶対パスに置き換える
# （エージェントは環境変数を読めないので、手順のファイルを開けるように実際のパスを渡す）。
root="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
entry="$root/core/ENTRY.md"
if [ ! -f "$entry" ]; then
  # 入口が無くても、ユーザーの発言は止めない（終了コード 0、何も出さない）
  exit 0
fi
sed "s|{{ROOT}}|$root|g" "$entry"
