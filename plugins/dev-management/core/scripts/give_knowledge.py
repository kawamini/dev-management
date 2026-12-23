#!/usr/bin/env python3
"""エージェントが工程のファイルを開いた直後に、その工程で使うノウハウの中身をエージェントに渡す。

Claude Code・Copilot の PostToolUse の hook（ファイルを読む道具のとき。Copilot も matcher の Read を自分の道具の
名前に読み替える）から使う。標準入力の JSON から、開いたファイルを読む（道具ごとの形の違いは harness.py が吸収する）。

- 開いたのが工程のファイル（core/steps/ の下）なら、その表の「系統」「使うノウハウ」「足すノウハウ」が指すファイルの中身を、
  additionalContext で渡す。前の工程で読んだノウハウでも、工程ごとに毎回渡す。ただし、ノウハウの「点検の項目」の節は除く
  （使うのは点検する工程なので、その工程で渡す）
- 表の「使うノウハウ」がノウハウの「点検の項目」を指す工程（点検する）を開いたときは、この応答でそれより前に開いた工程のファイルが
  指すノウハウから、「点検の項目」の節だけを集めて渡す。工程の表に「点検の範囲」があれば、そこに挙げたノウハウだけにする。
  この応答で開いた工程は、会話の記録から読む（Claude Code のサブエージェントの中では、記録が後から書かれるので、hook が書き足す控えから読む）
- 工程の表に「書く前に渡す点検の項目」がある工程（書く／チャット）では、点検の項目も、ノウハウと一緒に渡す。チャットの回答は
  書いた時点で画面に出て取り消せないので、点検で見ることを、書く前に知っておくため
- 開いたのが工程「渡す」（steps/deliver.md）なら、この応答で行うはずの工程のファイルを開いたかを調べ、抜けていれば行うよう伝え、
  抜けていなければ、工程表の印と、回答に入れる見出しを渡す（deliver.py）
- 1回に渡せる文の量には上限があるので、入りきらないファイルは中身を入れず、開くように書く
- あわせて、この工程を終えた後に進む工程を、工程表の表の出口から名指しで書く（工程の名前とファイル、同じ応答で続けるか）。
  工程のファイルを開かずに次の工程を行ってしまうのを防ぐため。ノウハウの無い工程でも書く。ただし、書くのは、その会話でその工程表の
  ファイルを開いているときだけにする。工程表の外で工程を使うとき（解説を新しく書く書き手のサブエージェントなど）に、
  工程表の次の工程へ進ませないため

渡す文を人が確かめるときは `give_knowledge.py --show steps/write/chat.md` のように、工程のファイルを core/ からのパスで渡す。
点検する工程と「渡す」は、その応答でそれより前に開いたファイルを続けて渡す（`--show steps/check.md steps/write/paper.md`）。
hook の無い環境で、エージェントが「渡す」の確かめをするときも、同じ形で動かす。前の応答の最後の行に工程表の印があれば、
`--prev '［工程表：…｜工程：…］'` を足す。

工程のファイルの中身は変えない。工程がノウハウを指し、ノウハウは1か所にだけ書く形は、そのまま保つ。
"""
import json
import re
import sys

import trial_log
from deliver import DELIVER, compose_deliver, last_mark, read_mark, responses
from harness import agent_reads, context_output, current_reads, opened_file, session_reads, transcript_of
from parts import CORE, cell, core_path, next_steps, positions, required, same_response

LIMIT = 9000  # Claude Code は1回1万字を超えると中身をファイルに逃がすので、それより少なくする（Copilot は道具の結果と合わせて約30KB で切る）
CHECKS = "## 点検の項目"


def split_checks(body):
    """ノウハウのファイルの中身を、(「点検の項目」の節を除いた中身, 「点検の項目」の節。無ければ None) に分ける。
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
    """工程の表の「使うノウハウ」が、ノウハウの「点検の項目」を指しているか（点検する工程）"""
    return "「点検の項目」" in (cell(step, "使うノウハウ") or "")


def check_targets(step):
    """工程のファイルを行ったときに、点検で項目を通すノウハウ。表の「点検の範囲」にノウハウのパスがあればそれだけ、無ければ読むノウハウすべて"""
    scope = re.findall(r"`(knowledge/[^`]+\.md)`", cell(step, "点検の範囲") or "")
    return scope or [q for q in required(step) if q.startswith("knowledge/")]


def next_text(step, opened=None):
    """工程のファイルを開いたときに、この工程を終えた後に進む工程を名指しで書いた文。工程表の工程でなければ None。
    opened は、その会話で開いたファイル（core/ からのパス）。与えられたら、その中に工程表のファイルがある工程表だけを書く"""
    places = positions(step)
    if opened is not None:
        places = [(f, n) for f, n in places if core_path(f.file) in opened]
    if not places:
        return None
    lines, onward = [], False
    for flow, n in places:
        if len(places) > 1:
            lines.append(f"工程{n}（{flow.names[n]}）として行っているとき：")
        for label, to, target in next_steps(flow, n):
            if to is None:
                lines.append(f"- 出口が {label} なら → {target}")
            elif to == n:
                lines.append(f"- 出口が {label} なら → ユーザーの返事を受けてから、この工程（工程{n}）をやり直す")
            else:
                onward = True
                path = flow.steps.get(to)
                where = f"core/{path}" if path else f"ファイルは直す対象の種類で決まる。工程表の表の工程{to} の行を見る"
                how = ("返事を待たずに、この応答の中で続けて行う" if same_response(flow, n, to)
                       else "返事を待つところかは、工程表の「応答の区切り」の表で確かめる")
                lines.append(f"- 出口が {label} なら → 工程{to} {flow.names[to]}（{where}）。{how}")
    text = f"この工程を終えたら、工程表「{places[0][0].name}」の表の出口のとおりに進む。\n" + "\n".join(lines)
    if onward:
        text += ("\n次の工程のファイルは hook では渡さないので、自分で開いてから、その工程を行う。"
                 "工程のファイルを開くと、その工程で読むファイルの中身が、ここと同じように入る。")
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
    """工程のファイルを開いたときに渡す、その工程で読むファイルの中身（点検の項目の節を除く）"""
    items = [(q, split_checks((CORE / q).read_text(encoding="utf-8"))[0]) for q in required(step)[1:]]
    early = bool(cell(step, "書く前に渡す点検の項目"))
    if early:
        items += _check_items(check_targets(step))
    parts, given, rest = _fit(items)
    if parts or rest:
        head = (f"工程のファイル core/{step} を開いたので、この工程で読むファイル（工程のファイルの表の「系統」「使うノウハウ」「足すノウハウ」）"
                "の中身を、次に入れる。ここに入れたファイルは開き直さなくてよい。工程を行う前に読み、書いてあるとおりに行う。"
                + ("点検で通す項目も、終わりに入れた。書く中身を決めるときから、これに合わせる。" if early else
                   "ノウハウの「点検の項目」の節は、ここには入れていない。点検する工程のファイルを開いたときに入る。"))
    else:
        head = (f"工程のファイル core/{step} を開いた。この工程で読むファイル（工程のファイルの表の「系統」「使うノウハウ」「足すノウハウ」）は、"
                "工程のファイルのほかに無い。工程のファイルに書いてあるとおりに行う。")
    if rest:
        head += "\n次のファイルは、入りきらないので中身を入れていない。開いて読む：" + "、".join(f"core/{q}" for q in rest)
    return head, [f"===== core/{q} =====\n{body}" for q, body in parts], [q for q in given if q.endswith(".md")], rest


def _check_items(knowledge):
    """ノウハウのファイルの「点検の項目」の節を、(どのファイルの節か, 節の中身) の並びにする。節の無いファイルは除く"""
    items = []
    for k in knowledge:
        checks = split_checks((CORE / k).read_text(encoding="utf-8"))[1] if (CORE / k).is_file() else None
        if checks:
            items.append((f"{k} の「点検の項目」", checks))
    return items


def compose_checks(step, earlier):
    """点検する工程のファイルを開いたときに渡す、この応答でそれより前に開いた工程が使うノウハウの「点検の項目」の節"""
    if earlier is None:
        return (f"工程のファイル core/{step} を開いた。この応答でこれまでに行った工程が分からないので、点検の項目は入れていない。"
                "書く工程で読んだノウハウのファイルを開き、それぞれの「点検の項目」の節を使う。"), [], [], []
    steps = [q for q in dict.fromkeys(earlier) if q.startswith("steps/") and not gives_checks(q)]
    knowledge = list(dict.fromkeys(k for q in steps for k in check_targets(q)))
    items = _check_items(knowledge)
    done = "、".join(f"core/{q}" for q in steps) or "無い"
    if not items:
        head = (f"工程のファイル core/{step} を開いた。この応答でこれまでに開いた工程のファイル（{done}）が読むノウハウに、"
                "「点検の項目」の節は無い。書く工程の種類のファイルを開かずに書いたのなら、先にそれを開いて行う。")
        return head, [], [], []
    parts, _, rest = _fit(items)
    head = (f"工程のファイル core/{step} を開いたので、この応答でこれまでに開いた工程のファイル（{done}）が読むノウハウの"
            "「点検の項目」の節を、次に入れる。工程のファイルの進め方のとおりに、これを順に通す。"
            "書く工程の種類に「点検の範囲」があれば、それに従って絞ってある。")
    if rest:
        head += "\n次のファイルの点検の項目は、入りきらないので入れていない。開いて読む：" + "、".join(f"core/{q}" for q in rest)
    return head, [f"===== core/{q} =====\n{body}" for q, body in parts], [], rest


DELIVER_NEXT = (f"チャットの回答は、この応答で行う工程と、ほかの作業（文書の書き換え、コミット、議事録への書き足し）をすべて終え、"
                f"工程「渡す」（core/{DELIVER}）のファイルを開いてから、1回だけ書く。それまでは、回答の文を画面に出さない。")


def opened_and_given(reads):
    """読んだことになる、core/ の下のファイルの集合。開いたものと、工程のファイルを開いたときに hook が中身を渡したもの"""
    done = {q for q in (core_path(p) for p in reads) if q}
    for q in list(done):
        if q.startswith("steps/"):
            done |= set(compose_knowledge(q)[2])
    return done


def compose(step, earlier=None, opened=None, info=None, main_agent=True):
    """工程のファイル（core/ からのパス）を開いたときに渡す文。「渡す」のファイルのときは使わない（compose_deliver）。
    earlier は、この応答でそれより前に開いたファイル（core/ からのパス）で、点検する工程でだけ使う。
    opened は、その会話で開いたファイル（core/ からのパス）で、次の工程の案内を、開いた工程表に絞るのに使う。
    info に dict を与えたら、試用のログのために、渡したものの内訳を書き込む。
    main_agent が False（サブエージェント）なら、回答をいつ書くかは伝えない。サブエージェントは、ユーザーへの回答を書かないため"""
    checks = gives_checks(step)
    if checks:
        head, parts, given, rest = compose_checks(step, earlier)
    else:
        head, parts, given, rest = compose_knowledge(step)
    nxt = next_text(step, opened)
    if nxt:
        head += "\n\n" + nxt
    if main_agent and (nxt or cell(step, "書く前に渡す点検の項目")
                       or any(cell(q, "書く前に渡す点検の項目") for q in earlier or [] if q.startswith("steps/"))):
        head += "\n\n" + DELIVER_NEXT
    text = "\n\n".join([head] + parts)
    if info is not None:
        info.update(step=step, given=given, omitted=rest, checks=checks, earlier=earlier,
                    sections=[p.split("\n", 1)[0].strip("= ") for p in parts], next=bool(nxt),
                    next_flows=[f.name for f, _ in positions(step) if opened is None or core_path(f.file) in opened] if nxt else [],
                    chars=len(text), limit=LIMIT)
    return text


def give_deliver(transcript, info=None):
    """「渡す」のファイルを開いたときに渡す文"""
    rs = responses(transcript) if transcript else []
    if not rs:
        return ("この応答でどの工程のファイルを開いたかが、会話の記録から分からない。行うはずの工程を行ったかを、"
                "工程表と依頼の判定に照らして自分で確かめてから、回答を1回だけ書く。")
    now = rs[-1]
    beside = [p for p in now["pending"] if core_path(p) != DELIVER]
    if beside:
        if info is not None:
            info.update(step=DELIVER, deliver={"beside": beside, "ready": False})
        return (f"工程「渡す」のファイルを、ほかの道具と同時に開いた（{'、'.join(beside)}）。まだ回答を書かない。"
                f"それらの工程と作業を終えてから、core/{DELIVER} だけを開き直す。")
    writes = now["writes"] + now["creates"]
    opened = list(dict.fromkeys(q for q in (core_path(p) for p in now["reads"]) if q))
    text, found = compose_deliver(opened, opened_and_given(now["reads"]), writes, last_mark(rs[:-1]),
                                  {q for q in (core_path(w) for w in writes) if q})
    if info is not None:
        info.update(step=DELIVER, deliver=found, chars=len(text))
    return text


def give(data, info=None):
    step = core_path(opened_file(data))
    seen = agent_reads(data, step)  # サブエージェントの中なら、それまでに開いた core/ のファイル（会話の記録からは読めない）
    if not (step and step.startswith("steps/")):
        return None
    transcript = transcript_of(data)
    if step == DELIVER:
        return None if seen is not None else give_deliver(transcript, info)
    earlier, opened = None, None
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
    return compose(step, earlier, opened, info, main_agent=seen is None)


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--show":
        # 工程のファイルを開いたときに渡す文を、そのまま出す（会話の記録には何も書かない）。人が中身を確かめるため
        args, prev = sys.argv[2:], None
        if "--prev" in args:
            i = args.index("--prev")
            prev, args = read_mark("".join(args[i + 1:i + 2])), args[:i] + args[i + 2:]
        if args[0] == DELIVER:
            print(compose_deliver(args[1:], opened_and_given(f"/core/{q}" for q in args[1:]), None, prev)[0])
        else:
            print(compose(args[0], args[1:]))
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
