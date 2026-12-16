#!/usr/bin/env python3
"""エージェントが段のファイルを開いた直後に、その段で使う知識の中身をエージェントに渡す。

Claude Code の PostToolUse の hook（道具の名前が Read のとき）から使う。標準入力の JSON から、開いたファイル
（tool_input.file_path）と会話の ID（session_id）を読む。

- 開いたファイルは、毎回、会話ごとの記録に足す（check_response.py が、読んだかを確かめるのに使う）
- 開いたのが段のファイル（core/steps/ の下）なら、その表の「系統」「使う知識」「足す知識」が指すファイルの中身を、
  additionalContext で渡す。前の段で読んだ知識でも、段ごとに毎回渡す
- 1回に渡せる文の量には上限があるので、入りきらないファイルは中身を入れず、開くように書く
- あわせて、この段を終えた後に進む段を、流れの表の出口から名指しで書く（段の名前とファイル、同じ応答で続けるか）。
  段のファイルを開かずに次の段を行ってしまうのを防ぐため。知識の無い段でも書く

渡す文を人が確かめるときは `give_knowledge.py --show steps/write/chat.md` のように、段のファイルを core/ からのパスで渡す。

段のファイルの中身は変えない。段が知識を指し、知識は1か所にだけ書く形は、そのまま保つ。
"""
import json
import sys

from parts import CORE, core_path, load_record, next_steps, positions, required, same_response, save_record

LIMIT = 9000  # Claude Code は1回1万字を超えると中身をファイルに逃がすので、それより少なくする


def next_text(step):
    """段のファイルを開いたときに、この段を終えた後に進む段を名指しで書いた文。流れの段でなければ None"""
    places = positions(step)
    if not places:
        return None
    lines, onward = [], False
    for flow, n in places:
        if len(places) > 1:
            lines.append(f"段{n}（{flow.names[n]}）として行っているとき：")
        for label, to, target in next_steps(flow, n):
            if to is None:
                lines.append(f"- 出口が {label} なら → {target}")
            elif to == n:
                lines.append(f"- 出口が {label} なら → ユーザーの返事を受けてから、この段（段{n}）をやり直す")
            else:
                onward = True
                path = flow.steps.get(to)
                where = f"core/{path}" if path else f"ファイルは直す対象の種類で決まる。流れの表の段{to} の行を見る"
                how = ("返事を待たずに、この応答の中で続けて行う" if same_response(flow, n, to)
                       else "返事を待つところかは、流れの「応答の区切り」の表で確かめる")
                lines.append(f"- 出口が {label} なら → 段{to} {flow.names[to]}（{where}）。{how}")
    text = f"この段を終えたら、流れ「{places[0][0].name}」の表の出口のとおりに進む。\n" + "\n".join(lines)
    if onward:
        text += ("\n次の段のファイルは hook では渡さないので、自分で開いてから、その段を行う。"
                 "段のファイルを開くと、その段で読むファイルの中身が、ここと同じように入る。")
    return text


def compose(step):
    """段のファイル（core/ からのパス）を開いたときに渡す文と、中身を入れたファイルの一覧。渡すものが無ければ (None, [])"""
    parts, given, rest, size = [], [], [], 0
    for q in required(step)[1:]:
        body = (CORE / q).read_text(encoding="utf-8")
        if size + len(body) > LIMIT:
            rest.append(q)
            continue
        parts.append(f"===== core/{q} =====\n{body}")
        given.append(q)
        size += len(body)
    nxt = next_text(step)
    if not (parts or rest or nxt):
        return None, []
    if parts or rest:
        head = (f"段のファイル core/{step} を開いたので、この段で読むファイル（段のファイルの表の「系統」「使う知識」「足す知識」）"
                "の中身を、次に入れる。ここに入れたファイルは開き直さなくてよい。"
                "段を行う前に読み、書いてあるとおりに行う。")
    else:
        head = (f"段のファイル core/{step} を開いた。この段で読むファイル（段のファイルの表の「系統」「使う知識」「足す知識」）は、"
                "段のファイルのほかに無い。段のファイルに書いてあるとおりに行う。")
    if rest:
        head += "\n次のファイルは、入りきらないので中身を入れていない。開いて読む：" + "、".join(f"core/{q}" for q in rest)
    if nxt:
        head += "\n\n" + nxt
    return "\n\n".join([head] + parts), given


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
        text, given = compose(step)
        rec["given"] += [q for q in given if q not in rec["given"]]
    save_record(session, rec)
    return text


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--show":
        # 段のファイルを開いたときに渡す文を、そのまま出す（会話の記録には何も書かない）。人が中身を確かめるため
        text, _ = compose(sys.argv[2])
        print(text or f"core/{sys.argv[2]} を開いても、渡すものは無い")
        return 0
    try:
        text = give(json.load(sys.stdin))
    except Exception:
        return 0  # 渡せないときも、エージェントの作業は止めない
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
