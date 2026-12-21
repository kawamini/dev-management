#!/usr/bin/env python3
"""試用の間だけ：工程表の中の応答が、工程のとおりにできたかを調べ、試用のログに残す。応答は止めない。

Claude Code・Copilot の Stop の hook から使う。標準入力の JSON の transcript_path の会話の記録（形の違いは harness.py が吸収する）の
この応答の部分と、last_assistant_message（最後の応答の文。Claude Code だけが渡す）を調べる。
応答を終えるときには、回答はもう画面に出ていて取り消せない。ここで止めて直させると、同じ回答がもう一度出る。そのため、抜けた工程を
行わせるのは、回答を書く前（工程「渡す」のファイルを開いたとき。deliver.py）に行い、ここでは見つけた問題を残すだけにする。
ログ（trial_log.py）を取っていないときは、何もしない。

応答の最後の行の工程表の印（［工程表：<名前>｜工程：<番号>,...］）から、行った工程を読み取って調べる。
工程ごとの決まりはこのスクリプトに書かない。工程表のファイル（core/flows/*.md）の表と「応答の区切り」、
工程のファイルの表の「行った跡」「系統」「使うノウハウ」「足すノウハウ」を読んで決める。

調べること:
  - 工程表の中の応答に、印があるか
  - 印の番号が、工程表の「応答の区切り」の表のどれか1つの応答に収まるか
  - 印の番号が、工程表の表の「出口 → 次」のとおりにつながっているか。前の応答の印の最後の工程から、番号の小さい順に
    たどる。たどれないときは、間の工程が抜けている
  - 「行った跡」のある工程は、印の番号と跡が合っているか（番号があるのに跡が無い／跡があるのに番号が無い）。
    跡があるかどうかまでを見て、中身が正しいかは見ない
  - 印にある工程のファイルと、それが指すファイル（parts.required）を、この応答の中で開いたか。
    工程のファイルを開いたときに give_knowledge.py が中身を渡したファイルは、開いたものとみなす。前の応答で
    開いたものは数えない（会話が長くなると、前の方の中身は見落とされやすい）
  - 工程表の中の応答か、「書く／チャット」のファイルを開いた応答で、回答を書く前に「渡す」のファイルを開いたか
"""
import json
import re
import sys

import trial_log
from deliver import CHAT, DELIVER, current_flow, doc_writes, last_mark, read_mark, responses
from give_knowledge import opened_and_given
from harness import wait_written
from parts import core_path, load_flows, required, successors, traces

SUFFIX = r"(（[^）\n]*）|\([^)\n]*\))?(\*\*)?\s*[：:]"  # 見出しの後ろ。括弧の補いと太字を挟んでもよい


def label(name):
    """行の頭にある見出し（`対象：` など）。箇条書きの記号・引用の > ・太字が前にあってもよい。
    「置き換える範囲（1つ目）：」のように、括弧の補いを挟んでもよい"""
    return re.compile(r"^[ \t>*#`\-・\d.)）]*(\*\*)?" + re.escape(name) + SUFFIX, re.M)


def norm(s):
    s = re.sub(r"^\s*>\s?", "", s, flags=re.M)
    return re.sub(r"[\s*$`「」]", "", s)


def sections(text, names):
    """names の見出しで文を区切った (見出しの名前, その中の文) の一覧。出てくる順"""
    found = sorted((m.start(), m.end(), n) for n in set(names) for m in label(n).finditer(text))
    return [(n, text[e:(found[i + 1][0] if i + 1 < len(found) else len(text))]) for i, (_, e, n) in enumerate(found)]


def holds(kind, names, text, writes):
    """跡が1つあるか。確かめられないときは None"""
    if kind == "heading":
        return all(label(n).search(text) for n in names)
    if kind == "write":
        if writes is None:
            return None
        return bool(doc_writes(writes))
    return None


def holds_in(kind, names, secs):
    """見出しの中についての跡（quote・not_contain）があるか"""
    if kind == "quote":
        bodies = [b for n, b in secs if n == names[0]]
        return bool(bodies) and all(re.search(r"[「“\"]|^\s*>", b, flags=re.M) for b in bodies)
    if kind == "not_contain":
        after, before = names
        last = None
        for n, b in secs:
            if n == before:
                last = norm(b)
            elif n == after and last and len(last) >= 15 and last in norm(b):
                return False
        return True
    return None


def unmet(alt, text, writes):
    """跡の組のうち、無い跡の文の一覧。確かめられない跡があれば None"""
    names = [n for _, ns, _ in alt for n in ns]
    secs = sections(text, names)
    out = []
    for kind, ns, item in alt:
        ok = holds_in(kind, ns, secs) if kind in ("quote", "not_contain") else holds(kind, ns, text, writes)
        if ok is None:
            return None
        if not ok:
            out.append(item)
    return out


def check_text(text, flows, writes, creates):
    """応答の文で分かる問題の一覧。問題は (文, 関わる工程の番号の集合)

    - text：最後の文。印と、工程の跡（見出しなど）を、この文から読む
    - writes：この応答の中で書き換えた、前からあるファイル
    - creates：この応答の中で新しく作ったファイル。印にある工程の跡には数えるが、印に無い工程の跡には数えない。
      直し方を提案するときの下書き（図の下書きなど）を、文書を直したと取り違えないため
    """
    mark = read_mark(text)
    if mark is None:
        return []
    name, nums, _ = mark
    if name not in flows:
        return [(f"工程表の印の名前「{name}」に当たる工程表のファイルが無い", set())]
    flow, problems = flows[name], []

    if flow.responses and not any(nums <= r for r in flow.responses):
        problems.append((f"印の工程（{','.join(map(str, sorted(nums)))}）が、工程表の「応答の区切り」の表のどの応答にも収まらない", set()))

    for n, paths in sorted(flow.files.items()):
        for path in paths:
            alts = traces(path)
            if not alts:
                continue
            results = [unmet(alt, text, writes) for alt in alts]
            if any(r is None for r in results):
                continue
            seen = any(not r for r in results)
            if n in nums and not seen and creates:
                with_new = [unmet(alt, text, writes + creates) for alt in alts]
                if any(r is not None and not r for r in with_new):
                    continue
            if n in nums and not seen:
                best = min(results, key=len)
                problems.append((f"工程{n} を印に書いたのに、行った跡が揃っていない（core/{path} の表の「行った跡」）。"
                                 f"足りないもの：{'、'.join(best)}", {n}))
            elif n not in nums and seen and n not in flow.others:  # サブエージェントが行う工程は、主の印に書かない
                items = "、".join(item for alt, r in zip(alts, results) if not r for _, _, item in alt)
                problems.append((f"工程{n} を行った跡（{items}）があるのに、工程表の印に工程{n} の番号が無い", set()))
    # 直す対象の種類でファイルが分かれる工程では、同じ文が種類の数だけ出るので、1つにする
    return [p for i, p in enumerate(problems) if p[0] not in [q[0] for q in problems[:i]]]


def between(flow, start, goal):
    """工程start から工程goal まで、出口をたどる最短の道の間の工程（両端を含まない）。道が無ければ None"""
    route, queue = {start: []}, [start]
    while queue:
        a = queue.pop(0)
        for b in sorted(successors(flow, a)):
            if b == goal:
                return route[a]
            if b not in route:
                route[b] = route[a] + [b]
                queue.append(b)
    return None


def gap(flow, start, goal):
    """工程start から工程goal へ進むときに、間に通る工程の数。同じ工程なら 0、道が無ければ大きな数"""
    if start == goal:
        return 0
    mid = between(flow, start, goal)
    return 999 if mid is None else len(mid)


def check_order(flow, done, prev):
    """印の工程が、工程表の表の「出口 → 次」のとおりにつながっているか。prev は前の応答の印（無ければ None）"""
    names = lambda ns: "・".join(f"工程{m}（{flow.names[m]}）" for m in ns)
    steps, problems = sorted(done), []
    if prev and prev[0] == flow.name and not prev[2]:
        last = max(prev[1])
        pairs = [(last, steps[0])] if steps[0] != last else []
    else:
        last, pairs = None, []
        # 始めてよい工程のうち、印の最初の工程へ、間の工程がいちばん少なく進めるもの
        first = min(sorted(flow.starts), key=lambda s: gap(flow, s, steps[0]))
        if steps[0] not in flow.starts:
            mid = between(flow, first, steps[0])
            where = "・".join(f"工程{m}" for m in sorted(flow.starts))
            problems.append((f"工程表は{where} から始まるのに、印が工程{steps[0]} から始まっている。"
                             f"{names([first] + (mid or []))} を行っていないか、印に書き漏らした",
                             {first, *(mid or [])}))
    pairs += list(zip(steps, steps[1:]))
    for a, b in pairs:
        if b in successors(flow, a):
            continue
        mid = between(flow, a, b)
        where = f"前の応答は工程{a} で返事を待っていた。" if a == last and b == steps[0] else ""
        if mid:
            problems.append((f"{where}工程{a} から工程{b} へは、工程表の表の「出口 → 次」では {names(mid)} を通って進むのに、"
                             f"印にその番号が無い。行っていないか、印に書き漏らした", set(mid)))
        else:
            problems.append((f"{where}工程{a} から工程{b} へは、工程表の表の「出口 → 次」で進めない", set()))
    return problems


def check_hook(data, flows, info):
    """問題の一覧。問題は (文, 関わる工程の番号の集合)。info（dict）に、試用のログに残す、確かめた応答の中身を書き込む"""
    if not data.get("last_assistant_message"):
        wait_written(data["transcript_path"])
    rs = responses(data["transcript_path"])
    if not rs:
        return []
    now, prev = rs[-1], last_mark(rs[:-1])
    # Claude Code では、hook が動く時点で、最後の文が会話の記録にまだ書かれていないことがある。hook に渡された文を使う
    # （Copilot は渡さないが、最後の文を書いてから hook を動かす）
    text = data.get("last_assistant_message") or now["text"]
    reads, writes, creates = now["reads"], now["writes"], now["creates"]
    done, mark = opened_and_given(reads), read_mark(text)
    info.update(response=text, mark=trial_log.mark(mark), joined=trial_log.mark(mark), prev=trial_log.mark(prev),
                reads=reads, writes=writes, creates=creates, opened_core=sorted(done), delivered=DELIVER in done)

    edited = {q for q in (core_path(w) for w in writes + creates) if q}
    opened = [q for q in (core_path(p) for p in reads) if q]
    in_flow = mark is not None or current_flow(flows, prev, opened, edited)[0] is not None
    problems = []
    if DELIVER not in done and (in_flow or CHAT[0] in done):
        problems.append((f"回答を書く前に、工程「渡す」のファイル core/{DELIVER} を開いていない", set()))
    if mark is None:
        if in_flow:
            problems.append(("工程表の中の応答なのに、最後の行に工程表の印（［工程表：…｜工程：…］）が無い", set()))
        return problems

    name, nums, _ = mark
    problems += check_text(text, flows, writes, creates)
    if name not in flows or not nums:
        return problems
    flow = flows[name]
    problems += check_order(flow, nums, prev)
    told = set()  # 2つの工程が同じノウハウを使うとき、1回だけ挙げる
    for n in sorted(nums):
        # 直す対象の種類でファイルが分かれる工程は、この応答で開いたものを調べる。どれも開いていなければ、調べない
        path = flow.steps.get(n) or next((q for q in flow.files.get(n, []) if q in done), None)
        if not path:
            continue
        missing = [q for q in required(path) if q not in told and q not in done]
        told.update(missing)
        if path in missing:
            problems.append((f"工程{n} のファイル core/{path} を、この応答の中で開いていない", {n}))
        elif missing:
            files = "、".join(f"core/{q}" for q in missing)
            problems.append((f"工程{n}（core/{path}）で読むファイル {files} を、この応答の中で開いていない", {n}))
    return problems


def main():
    if not trial_log.enabled():
        return 0
    data, info = {}, {}
    try:
        data = json.load(sys.stdin)
        problems = check_hook(data, load_flows(), info)
    except Exception:
        trial_log.error("check", data)
        return 0
    trial_log.write("check", data, decision="found" if problems else "pass", problems=trial_log.problems(problems),
                    last_message_given=bool(data.get("last_assistant_message")), **info)
    return 0


if __name__ == "__main__":
    sys.exit(main())
