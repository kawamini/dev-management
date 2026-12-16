#!/usr/bin/env python3
"""エージェントが段のファイルを開いた直後に、その段で使う知識の中身をエージェントに渡す。

Claude Code の PostToolUse の hook（道具の名前が Read のとき）から使う。標準入力の JSON から、開いたファイル
（tool_input.file_path）と会話の ID（session_id）を読む。

- 開いたファイルは、毎回、会話ごとの記録に足す（check_response.py が、読んだかを確かめるのに使う）
- 開いたのが段のファイル（core/steps/ の下）なら、その表の「系統」「使う知識」「足す知識」が指すファイルのうち、
  この会話でまだ読んでおらず、まだ渡してもいないものの中身を、additionalContext で渡す。同じ知識を2回渡さない
- 1回に渡せる文の量には上限があるので、入りきらないファイルは中身を入れず、開くように書く

段のファイルの中身は変えない。段が知識を指し、知識は1か所にだけ書く形は、そのまま保つ。
"""
import json
import sys

from parts import CORE, core_path, load_record, required, save_record

LIMIT = 9000  # Claude Code は1回1万字を超えると中身をファイルに逃がすので、それより少なくする


def give(data):
    session = data.get("session_id", "")
    path = str(data.get("tool_input", {}).get("file_path", ""))
    if not path:
        return None
    rec = load_record(session)
    if path not in rec["read"]:
        rec["read"].append(path)
    step = core_path(path)
    text = None
    if step and step.startswith("steps/"):
        have = {core_path(p) for p in rec["read"]} | set(rec["given"])
        todo = [q for q in required(step)[1:] if q not in have]
        parts, rest, size = [], [], 0
        for q in todo:
            body = (CORE / q).read_text(encoding="utf-8")
            if size + len(body) > LIMIT:
                rest.append(q)
                continue
            parts.append(f"===== core/{q} =====\n{body}")
            size += len(body)
            rec["given"].append(q)
        if parts or rest:
            head = (f"段のファイル core/{step} を開いたので、この段で読むファイル（段のファイルの表の「系統」「使う知識」「足す知識」）"
                    "のうち、この会話でまだ読んでいないものの中身を、次に入れる。ここに入れたファイルは開き直さなくてよい。"
                    "段を行う前に読み、書いてあるとおりに行う。\n"
                    "入れたのは、この段で使うファイルだけである。次の段に進むときは、流れの表のとおり、その段のファイルを自分で開く。"
                    "段のファイルは、hook では渡さない。")
            if rest:
                head += "\n次のファイルは、入りきらないので中身を入れていない。開いて読む：" + "、".join(f"core/{q}" for q in rest)
            text = "\n\n".join([head] + parts)
    save_record(session, rec)
    return text


def main():
    try:
        text = give(json.load(sys.stdin))
    except Exception:
        return 0  # 渡せないときも、エージェントの作業は止めない
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
