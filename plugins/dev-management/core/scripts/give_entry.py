#!/usr/bin/env python3
"""依頼の判定の文（core/ENTRY.md）を、エージェントの入力に入れる。UserPromptSubmit の hook（hooks/entry.sh）から使う。

ENTRY.md の中の {{ROOT}} は、プラグインのフォルダの絶対パスに置き換える（エージェントは環境変数を読めないので、
工程のファイルを開けるように実際のパスを渡す）。Claude Code と Copilot のどちらにも届く JSON（harness.context_output）で出す。

使い方：give_entry.py <プラグインのフォルダ>。標準入力は hook の入力の JSON（試用のログに発言を残すのに使う。読めなくても依頼の判定は出す）
"""
import json
import pathlib
import sys

import trial_log
from harness import context_output


def main():
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) >= 2 else pathlib.Path(__file__).resolve().parents[2]
    entry = root / "core" / "ENTRY.md"
    if not entry.is_file():
        return 0  # 依頼の判定が無くても、ユーザーの発言は止めない
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    text = entry.read_text(encoding="utf-8").replace("{{ROOT}}", str(root))
    print(context_output("UserPromptSubmit", text))
    trial_log.write("entry", data, prompt=data.get("prompt"), entry_chars=len(text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
