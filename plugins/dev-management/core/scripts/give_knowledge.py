#!/usr/bin/env python3
"""エージェントが段のファイルを開いた直後に、その段で使う知識の中身をエージェントに渡す。

Claude Code・Copilot の PostToolUse の hook（ファイルを読む道具のとき。Copilot も matcher の Read を自分の道具の
名前に読み替える）から使う。標準入力の JSON から、開いたファイルを読む（道具ごとの形の違いは harness.py が吸収する）。

- 開いたのが段のファイル（core/steps/ の下）なら、その表の「系統」「使う知識」「足す知識」が指すファイルの中身を、
  additionalContext で渡す。前の段で読んだ知識でも、段ごとに毎回渡す。ただし、知識の「点検の項目」の節は除く
  （使うのは点検する段なので、その段で渡す）
- 表の「使う知識」が知識の「点検の項目」を指す段（点検する）を開いたときは、この応答でそれより前に開いた段のファイルが
  指す知識から、「点検の項目」の節だけを集めて渡す。段の表に「点検の範囲」があれば、そこに挙げた知識だけにする。
  この応答で開いた段は、会話の記録から読む（Claude Code のサブエージェントの中では、記録が後から書かれるので、hook が書き足す控えから読む）
- 1回に渡せる文の量には上限があるので、入りきらないファイルは中身を入れず、開くように書く
- あわせて、この段を終えた後に進む段を、流れの表の出口から名指しで書く（段の名前とファイル、同じ応答で続けるか）。
  段のファイルを開かずに次の段を行ってしまうのを防ぐため。知識の無い段でも書く。ただし、書くのは、その会話でその流れの
  ファイルを開いているときだけにする。流れの外で段を使うとき（解説を新しく書く書き手のサブエージェントなど）に、
  流れの次の段へ進ませないため

渡す文を人が確かめるときは `give_knowledge.py --show steps/write/chat.md` のように、段のファイルを core/ からのパスで渡す。
点検する段は、その応答でそれより前に開いた段のファイルを続けて渡す（`--show steps/check.md steps/write/paper.md`）。

段のファイルの中身は変えない。段が知識を指し、知識は1か所にだけ書く形は、そのまま保つ。
"""
import json
import re
import sys

import trial_log
from harness import agent_reads, context_output, current_reads, opened_file, session_reads, transcript_of
from parts import CORE, cell, core_path, next_steps, positions, required, same_response

LIMIT = 9000  # Claude Code は1回1万字を超えると中身をファイルに逃がすので、それより少なくする（Copilot は道具の結果と合わせて約30KB で切る）
CHECKS = "## 点検の項目"


def split_checks(body):
    """知識のファイルの中身を、(「点検の項目」の節を除いた中身, 「点検の項目」の節。無ければ None) に分ける。
    コードの囲み（```）の中の見出しは、節の区切りと見なさない"""
    keep, checks, fence, inside = [], [], False, False
    for ln in body.splitlines(keepends=True):
        if ln.startswith("```"):
            fence = not fence
        if not fence and ln.startswith("## "):
            inside = ln.strip() == CHECKS
        (checks if inside else keep).append(ln)
    return "".join(keep).rstrip("\n") + "\n", ("".join(checks).strip() or None)


def gives_checks(step):
    """段の表の「使う知識」が、知識の「点検の項目」を指しているか（点検する段）"""
    return "「点検の項目」" in (cell(step, "使う知識") or "")


def check_targets(step):
    """段のファイルを行ったときに、点検で項目を通す知識。表の「点検の範囲」に知識のパスがあればそれだけ、無ければ読む知識すべて"""
    scope = re.findall(r"`(knowledge/[^`]+\.md)`", cell(step, "点検の範囲") or "")
    return scope or [q for q in required(step) if q.startswith("knowledge/")]


def next_text(step, opened=None):
    """段のファイルを開いたときに、この段を終えた後に進む段を名指しで書いた文。流れの段でなければ None。
    opened は、その会話で開いたファイル（core/ からのパス）。与えられたら、その中に流れのファイルがある流れだけを書く"""
    places = positions(step)
    if opened is not None:
        places = [(f, n) for f, n in places if core_path(f.file) in opened]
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


def _fit(items):
    """(ファイル, 入れる文) の並びを、上限までに入る分と、入りきらないファイルに分ける"""
    parts, given, rest, size = [], [], [], 0
    for q, body in items:
        if size + len(body) > LIMIT:
            rest.append(q)
            continue
        parts.append((q, body))
        given.append(q)
        size += len(body)
    return parts, given, rest


def compose_knowledge(step):
    """段のファイルを開いたときに渡す、その段で読むファイルの中身（点検の項目の節を除く）"""
    items = [(q, split_checks((CORE / q).read_text(encoding="utf-8"))[0]) for q in required(step)[1:]]
    parts, given, rest = _fit(items)
    if parts or rest:
        head = (f"段のファイル core/{step} を開いたので、この段で読むファイル（段のファイルの表の「系統」「使う知識」「足す知識」）"
                "の中身を、次に入れる。ここに入れたファイルは開き直さなくてよい。段を行う前に読み、書いてあるとおりに行う。"
                "知識の「点検の項目」の節は、ここには入れていない。点検する段のファイルを開いたときに入る。")
    else:
        head = (f"段のファイル core/{step} を開いた。この段で読むファイル（段のファイルの表の「系統」「使う知識」「足す知識」）は、"
                "段のファイルのほかに無い。段のファイルに書いてあるとおりに行う。")
    if rest:
        head += "\n次のファイルは、入りきらないので中身を入れていない。開いて読む：" + "、".join(f"core/{q}" for q in rest)
    return head, [f"===== core/{q} =====\n{body}" for q, body in parts], given, rest


def compose_checks(step, earlier):
    """点検する段のファイルを開いたときに渡す、この応答でそれより前に開いた段が使う知識の「点検の項目」の節"""
    if earlier is None:
        return (f"段のファイル core/{step} を開いた。この応答でこれまでに行った段が分からないので、点検の項目は入れていない。"
                "書く段で読んだ知識のファイルを開き、それぞれの「点検の項目」の節を使う。"), [], [], []
    steps = [q for q in dict.fromkeys(earlier) if q.startswith("steps/") and not gives_checks(q)]
    knowledge = list(dict.fromkeys(k for q in steps for k in check_targets(q)))
    items = []
    for k in knowledge:
        checks = split_checks((CORE / k).read_text(encoding="utf-8"))[1] if (CORE / k).is_file() else None
        if checks:
            items.append((k, checks))
    done = "、".join(f"core/{q}" for q in steps) or "無い"
    if not items:
        head = (f"段のファイル core/{step} を開いた。この応答でこれまでに開いた段のファイル（{done}）が読む知識に、"
                "「点検の項目」の節は無い。書く段の種類のファイルを開かずに書いたのなら、先にそれを開いて行う。")
        return head, [], [], []
    parts, _, rest = _fit(items)
    head = (f"段のファイル core/{step} を開いたので、この応答でこれまでに開いた段のファイル（{done}）が読む知識の"
            "「点検の項目」の節を、次に入れる。段のファイルの進め方のとおりに、これを順に通す。"
            "書く段の種類に「点検の範囲」があれば、それに従って絞ってある。")
    if rest:
        head += "\n次のファイルの点検の項目は、入りきらないので入れていない。開いて「点検の項目」の節を読む：" + "、".join(f"core/{q}" for q in rest)
    return head, [f"===== core/{q} の「点検の項目」 =====\n{body}" for q, body in parts], [], rest


def compose(step, earlier=None, opened=None, info=None):
    """段のファイル（core/ からのパス）を開いたときに渡す文と、中身を入れたファイルの一覧。
    earlier は、この応答でそれより前に開いたファイル（core/ からのパス）で、点検する段でだけ使う。
    opened は、その会話で開いたファイル（core/ からのパス）で、次の段の案内を、開いた流れに絞るのに使う。
    info に dict を与えたら、試用のログのために、渡したものの内訳を書き込む"""
    checks = gives_checks(step)
    if checks:
        head, parts, given, rest = compose_checks(step, earlier)
    else:
        head, parts, given, rest = compose_knowledge(step)
    nxt = next_text(step, opened)
    if nxt:
        head += "\n\n" + nxt
    text = "\n\n".join([head] + parts)
    if info is not None:
        info.update(step=step, given=given, omitted=rest, checks=checks, earlier=earlier,
                    sections=[p.split("\n", 1)[0].strip("= ") for p in parts], next=bool(nxt),
                    next_flows=[f.name for f, _ in positions(step) if opened is None or core_path(f.file) in opened] if nxt else [],
                    chars=len(text), limit=LIMIT)
    return text, given


def give(data, info=None):
    step = core_path(opened_file(data))
    seen = agent_reads(data, step)  # サブエージェントの中なら、それまでに開いた core/ のファイル（会話の記録からは読めない）
    if not (step and step.startswith("steps/")):
        return None
    earlier, opened = None, None
    transcript = transcript_of(data)
    if seen is not None:
        opened = set(seen)
        if gives_checks(step):
            earlier = seen
    elif transcript:
        opened = {q for q in (core_path(p) for p in session_reads(transcript)) if q}
        if gives_checks(step):
            earlier = [q for q in (core_path(p) for p in current_reads(transcript)) if q]
    if info is not None:
        info["subagent_record"] = seen is not None
    return compose(step, earlier, opened, info)[0]


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--show":
        # 段のファイルを開いたときに渡す文を、そのまま出す（会話の記録には何も書かない）。人が中身を確かめるため
        text, _ = compose(sys.argv[2], sys.argv[3:])
        print(text)
        return 0
    data, info = {}, {}
    try:
        data = json.load(sys.stdin)
        text = give(data, info)
    except Exception:
        trial_log.error("knowledge", data)
        return 0  # 渡せないときも、エージェントの作業は止めない
    if text:
        print(context_output("PostToolUse", text))
    if core_path(opened_file(data)):
        trial_log.write("knowledge", data, opened=opened_file(data), **info)
    return 0


if __name__ == "__main__":
    sys.exit(main())
