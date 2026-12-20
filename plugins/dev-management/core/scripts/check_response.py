#!/usr/bin/env python3
"""工程表の中の応答が、工程のとおりにできているかを確かめる。

応答の最後の行の工程表の印（［工程表：<名前>｜工程：<番号>,...］）から、行った工程を読み取って確かめる。
工程ごとの決まりはこのスクリプトに書かない。工程表のファイル（core/flows/*.md）の表と「応答の区切り」、
工程のファイルの表の「行った跡」「系統」「使うノウハウ」「足すノウハウ」を読んで決める。

確かめること:
  - 印の番号が、工程表の「応答の区切り」の表のどれか1つの応答に収まるか
  - 印の番号が、工程表の表の「出口 → 次」のとおりにつながっているか。前の応答の印の最後の工程から、番号の小さい順に
    たどる（--hook のときだけ）。たどれないときは、間の工程が抜けている
  - 「行った跡」のある工程は、印の番号と跡が合っているか（番号があるのに跡が無い／跡があるのに番号が無い）。
    跡があるかどうかまでを見て、中身が正しいかは見ない
  - 印にある工程のファイルと、それが指すファイル（parts.required）を、この応答の中で開いたか（--hook のときだけ）。
    工程のファイルを開いたときに give_knowledge.py が中身を渡したファイルは、開いたものとみなす。前の応答で
    開いたものは数えない（会話が長くなると、前の方の中身は見落とされやすい）

印は「前に印を付けてから、この印を付けるまでに行った工程」を書くので、同じ応答の中で Stop の hook に止められる前と後に
付けた印は、合わせて1つの応答の印として見る。止めるときは、行う工程と、工程表の表の「前提の工程」から決まるやり直す工程を伝える。
止められた後に、前提の工程を行って文書を書き換えたのに、それを前提にする工程をその後にやり直していなければ、それも問題にする。

使い方:
  check_response.py --text <ファイル|->   応答の文だけを確かめる（hook の無い環境で、点検の工程から使う）。
                                         ファイルを開いたかと、ファイルの書き換えの跡は確かめない。
                                         問題があれば一覧を出して終了コード 1
  check_response.py --hook               Claude Code・Copilot の Stop の hook から使う。標準入力の JSON の
                                         transcript_path の会話の記録（形の違いは harness.py が吸収する）の
                                         この応答の部分と、last_assistant_message（最後の応答の文。Claude Code だけが渡す）
                                         を確かめる。問題があれば、応答を終えさせずに直させる
                                         （decision: block）。止めるのは1つの応答で2回まで（MAX_BLOCKS）
"""
import json
import re
import sys

import trial_log
from give_knowledge import compose
from harness import events, wait_written
from parts import core_path, load_flows, required, successors, traces

MARK = re.compile(r"[［\[](?:工程表|流れ)[：:](?P<flow>[^｜|］\]]+)[｜|](?:工程|段)[：:](?P<steps>[0-9,，、\s]+)(?P<end>[｜|]\s*終わり\s*)?[］\]]")  # 半角の括弧も受ける。版 1.1.0 までの「流れ」「段」の印も受ける
SUFFIX = r"(（[^）\n]*）|\([^)\n]*\))?(\*\*)?\s*[：:]"  # 見出しの後ろ。括弧の補いと太字を挟んでもよい


def label(name):
    """行の頭にある見出し（`対象：` など）。箇条書きの記号・引用の > ・太字が前にあってもよい。
    「置き換える範囲（1つ目）：」のように、括弧の補いを挟んでもよい"""
    return re.compile(r"^[ \t>*#`\-・\d.)）]*(\*\*)?" + re.escape(name) + SUFFIX, re.M)


def read_mark(text):
    """最後に出てくる工程表の印（工程表の名前, 工程の番号の集合, 工程表が終わったか）。無ければ None"""
    found = list(MARK.finditer(text or ""))
    if not found:
        return None
    m = found[-1]
    nums = {int(x) for x in re.split(r"[,，、\s]+", m.group("steps")) if x.strip().isdigit()}
    return m.group("flow").strip(), nums, bool(m.group("end"))


def norm(s):
    s = re.sub(r"^\s*>\s?", "", s, flags=re.M)
    return re.sub(r"[\s*$`「」]", "", s)


def sections(text, names):
    """names の見出しで文を区切った (見出しの名前, その中の文) の一覧。出てくる順"""
    found = sorted((m.start(), m.end(), n) for n in set(names) for m in label(n).finditer(text))
    return [(n, text[e:(found[i + 1][0] if i + 1 < len(found) else len(text))]) for i, (_, e, n) in enumerate(found)]


SCRATCH = ("/tmp/", "/private/tmp/", "/var/folders/", "/scratchpad/")  # 作業用の一時フォルダ


def doc_writes(writes):
    """書き換えたファイルのうち、文書のファイル（~/dev-management-private/ と作業用の一時フォルダの外）"""
    return [w for w in writes if w and "/dev-management-private/" not in w.replace("\\", "/")
            and not any(s in w.replace("\\", "/") for s in SCRATCH)]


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


def check_text(text, flows, writes=None, done=None, body=None, creates=None):
    """応答の文で分かる問題の一覧。問題は (文, これから行う工程の番号の集合)

    - text：最後の文。印は、この文から読む
    - writes：この応答の中で書き換えた、前からあるファイル（分からなければ None）
    - done：同じ応答の中の印を合わせた工程の番号（省けば text の印の工程）
    - body：工程の跡（見出しなど）を探す文。止められる前と後の文を合わせたもの（省けば text）。
      止められた後に印だけを付け直したときも、止められる前に書いた見出しを数えるため
    - creates：この応答の中で新しく作ったファイル。印にある工程の跡には数えるが、印に無い工程の跡には数えない。
      直し方を提案するときの下書き（図の下書きなど）を、文書を直したと取り違えないため
    """
    body = text if body is None else body
    mark = read_mark(text)
    if mark is None:
        return []
    name, nums, _ = mark
    if name not in flows:
        return [(f"工程表の印の名前「{name}」に当たる工程表のファイルが無い（core/flows/ の見出しの名前を使う）", set())]
    flow, problems = flows[name], []
    done = nums if done is None else done

    if flow.responses and not any(done <= r for r in flow.responses):
        problems.append((f"印の工程（{','.join(map(str, sorted(done)))}）が、工程表の「応答の区切り」の表のどの応答にも収まらない。"
                         "返事を待つところで応答を終え、その応答で行った工程だけを印に書く", set()))

    for n, paths in sorted(flow.files.items()):
        for path in paths:
            alts = traces(path)
            if not alts:
                continue
            results = [unmet(alt, body, writes) for alt in alts]
            if any(r is None for r in results):
                continue
            seen = any(not r for r in results)
            if n in nums and not seen and creates:
                with_new = [unmet(alt, body, writes + creates) for alt in alts]
                if any(r is not None and not r for r in with_new):
                    continue
            if n in nums and not seen:
                best = min(results, key=len)
                problems.append((f"工程{n} を印に書いたのに、行った跡が揃っていない（core/{path} の表の「行った跡」）。"
                                 f"足りないもの：{'、'.join(best)}。工程{n} を行い、跡を揃える。行っていない工程なら、印に書かない", {n}))
            elif n not in done and seen and n not in flow.others:  # サブエージェントが行う工程は、主の印に書かない
                items = "、".join(item for alt, r in zip(alts, results) if not r for _, _, item in alt)
                problems.append((f"工程{n} を行った跡（{items}）があるのに、工程表の印に工程{n} の番号が無い。行った工程は、すべて印に書く", set()))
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
                             f"{names([first] + (mid or []))} を行っていないなら行う。行ったのに書き漏らしたなら、印に書く",
                             {first, *(mid or [])}))
    pairs += list(zip(steps, steps[1:]))
    for a, b in pairs:
        if b in successors(flow, a):
            continue
        mid = between(flow, a, b)
        where = f"前の応答は工程{a} で返事を待っていた。" if a == last and b == steps[0] else ""
        if mid:
            problems.append((f"{where}工程{a} から工程{b} へは、工程表の表の「出口 → 次」では {names(mid)} を通って進むのに、"
                             f"印にその番号が無い。行っていないなら行う。行ったのに書き漏らしたなら、印に書く", set(mid)))
        else:
            problems.append((f"{where}工程{a} から工程{b} へは、工程表の表の「出口 → 次」で進めない。工程表の表のとおりに工程を行う", set()))
    return problems


def redo_text(flow, todo, done):
    """これから行う工程 todo と、その出したものが変わったときにやり直す工程（todo を前提にする、すでに行った工程）を書いた文"""
    out = f"行う工程：{'・'.join(f'工程{n}' for n in sorted(todo))}。"
    pairs = [(p, sorted(q for q in done - todo if p in flow.needs.get(q, set()))) for p in sorted(todo)]
    pairs = [(p, qs) for p, qs in pairs if qs]
    if not pairs:
        return out + "この応答ですでに行った工程に、これらを前提にする工程は無いので、ほかの工程はやり直さない（工程表の表の「前提の工程」）"
    out += "行った工程の出したものが変わったら（文書なら、書き換えたら）、それを前提にする工程をやり直す："
    out += "、".join(f"工程{p} が変わったら工程{'・'.join(map(str, qs))}" for p, qs in pairs)
    return out + "。やり直した工程の出したものが変わったら、その先も同じようにする。出したものが変わらなければ、やり直さない（工程表の表の「前提の工程」）"


def responses(transcript):
    """ユーザーの発言ごとの応答の一覧。応答は、Stop の hook に止められたところで区切った部分の一覧で、
    部分は (その部分の最後の文, 読んだファイル, 書き換えたファイル)"""
    out = []
    pending = {}  # 結果を待っている道具の呼び出し：id → [(部分, "reads" か "writes", ファイル)]
    blank = lambda: {"text": [], "reads": [], "writes": [], "creates": []}
    for e in events(transcript):
        if e[0] == "prompt":
            out.append([blank()])
            continue
        if not out:
            continue
        part = out[-1][-1]
        if e[0] == "feedback":
            out[-1].append(blank())
        elif e[0] == "text":
            part["text"].append(e[1])
        elif e[0] == "call":
            pending.setdefault(e[1], []).append((part, e[2], e[3]))
        elif e[0] == "result":
            part["text"] = []  # 道具を使った後の文だけを、最後の文として残す
            # 読んだ・書き換えたとするのは、道具が失敗しなかったときだけ（許可が無くて断られた書き換えなど）
            for got in pending.pop(e[1], []):
                if not e[2]:
                    kind = "creates" if got[1] == "writes" and len(e) > 3 and e[3] else got[1]
                    got[0][kind].append(got[2])
    return [[("\n".join(p["text"]), p["reads"], p["writes"], p["creates"]) for p in r] for r in out]


def joined_mark(parts):
    """応答の中の印を合わせたもの（工程表の名前, 工程の番号の集合, 終わったか）。印が無ければ None"""
    marks = [m for m in (read_mark(p[0]) for p in parts) if m]
    if not marks:
        return None
    name = marks[-1][0]
    return name, set().union(*(m[1] for m in marks if m[0] == name)), marks[-1][2]


def opened_now(reads):
    """この応答の中で読んだことになる、core/ の下のファイル。開いたものと、工程のファイルを開いたときに hook が渡したもの"""
    done = {q for q in (core_path(p) for p in reads) if q}
    for q in list(done):
        if q.startswith("steps/"):
            done |= set(compose(q)[1])
    return done


def check_hook(data, flows, info=None):
    """問題の一覧。問題は (文, これから行う工程の番号の集合)。info に dict を与えたら、試用のログのために、確かめた応答の中身を書き込む"""
    info = {} if info is None else info
    if not data.get("last_assistant_message"):
        wait_written(data["transcript_path"])
    rs = responses(data["transcript_path"])
    if not rs:
        return []
    parts = rs[-1]
    # Claude Code では、hook が動く時点で、最後の文が会話の記録にまだ書かれていないことがある。hook に渡された文を使う
    # （Copilot は渡さないが、最後の文を書いてから hook を動かす）
    if data.get("last_assistant_message"):
        parts[-1] = (data["last_assistant_message"], *parts[-1][1:])
    text = parts[-1][0]
    body = "\n".join(p[0] for p in parts)
    reads = [q for p in parts for q in p[1]]
    writes = [w for p in parts for w in p[2]]
    creates = [w for p in parts for w in p[3]]
    done = opened_now(reads)
    prev = joined_mark(rs[-2]) if len(rs) >= 2 else None
    mark, joined = read_mark(text), joined_mark(parts)
    info.update(response=text, part=len(parts), mark=trial_log.mark(mark), joined=trial_log.mark(joined),
                prev=trial_log.mark(prev), reads=reads, writes=writes, creates=creates, opened_core=sorted(done))

    # 工程表に入った、または工程表の途中なのに、印が無い。
    # 工程表のファイルを開いても、同じ応答でそのファイルを書き換えていれば、工程表を直す作業で、工程表に入ったのではない
    if mark is None:
        edited = {w.replace("\\", "/") for w in writes + creates}
        entered = any("/core/flows/" in p.replace("\\", "/") and p.replace("\\", "/") not in edited for p in reads)
        ongoing = prev is not None and prev[0] in flows and not prev[2]
        if entered or ongoing:
            return [("工程表の中の応答なのに、最後の行に工程表の印（［工程表：…｜工程：…］）が無い。工程表のファイルの「工程表の印」の形で付ける", set())]
        return []

    name, nums, _ = mark
    problems = check_text(text, flows, writes, joined[1], body, creates)
    if name not in flows:
        return problems
    flow = flows[name]
    problems += check_order(flow, joined[1], prev)
    told = set()  # 2つの工程が同じノウハウを使うとき、1回だけ挙げる
    for n in sorted(joined[1]):
        path = flow.steps.get(n)
        if not path:
            # 直す対象の種類でファイルが分かれる工程は、この応答で開いたものを確かめる。どれも開いていなければ、
            # Skill に任せる種類（レポート・スライド）かもしれないので、確かめない
            path = next((q for q in flow.files.get(n, []) if q in done), None)
        if not path:
            continue
        missing = [q for q in required(path) if q not in told and q not in done]
        if path in missing:
            told.add(path)
            problems.append((f"工程{n} のファイル core/{path} を、この応答の中で開いていない。前の応答で開いていても、行う工程のファイルは応答ごとに開く。開いて、書いてあるとおりに行う", {n}))
        elif missing:
            told.update(missing)
            files = "、".join(f"core/{q}" for q in missing)
            problems.append((f"工程{n}（core/{path}）で読むファイル {files} を、この応答の中で開いていない（工程のファイルの表の「系統」「使うノウハウ」「足すノウハウ」）。開いて、書いてあるとおりに行う", {n}))
    # 止められた後に前提の工程を行って文書を書き換えたのに、それを前提にする工程を、その後にやり直していない
    at = [m[1] if m and m[0] == name else set() for m in (read_mark(p[0]) for p in parts)]
    for i in range(1, len(parts)):
        if not doc_writes(parts[i][2]):
            continue
        later = set().union(*at[i:])
        for q in sorted(set().union(*at[:i]) - later):
            ps = sorted(flow.needs.get(q, set()) & at[i])
            if ps:
                problems.append((f"止められた後に{'・'.join(f'工程{p}' for p in ps)} を行って文書を書き換えたのに、それを前提にする工程{q} を、"
                                 f"その後にやり直していない（工程表の表の「前提の工程」）。工程{q} をやり直す", {q}))
    todo = set().union(*(t for _, t in problems)) if problems else set()
    if todo:
        problems.append((redo_text(flow, todo, joined[1]), set()))
    return problems


MAX_BLOCKS = 2  # 1つの応答で止める回数の上限。止めた後の直しも確かめるため2回。限りが無いと、直せないときに応答が終わらない


def blocked(data):
    """この応答で、すでに止めた回数（会話の記録の Stop hook feedback の数）"""
    rs = responses(data["transcript_path"])
    return len(rs[-1]) - 1 if rs else 0


def main():
    flows = load_flows()
    if len(sys.argv) >= 2 and sys.argv[1] == "--hook":
        data, info = {}, {}
        try:
            data = json.load(sys.stdin)
            problems = check_hook(data, flows, info)
            n = blocked(data)
        except Exception:
            trial_log.error("check", data)
            return 0  # 確かめられないときは、応答を止めない
        decision = "pass" if not problems else ("block" if n < MAX_BLOCKS else "limit")
        trial_log.write("check", data, decision=decision, blocked_before=n, problems=trial_log.problems(problems),
                        last_message_given=bool(data.get("last_assistant_message")), **info)
        if problems and n < MAX_BLOCKS:
            reason = ("工程表の点検で、次の問題が見つかった。直してから応答を終える。直した後の印には、止められた後に行った工程の番号を書く"
                      "（工程表のファイルの「工程表の印」）。直した後の応答は、ユーザーの発言への返答として書く"
                      "（knowledge/doc-structure.md の「書かないもの」）。"
                      + ("止めるのはこれが最後なので、直した後は確かめない。" if n + 1 == MAX_BLOCKS else "")
                      + "\n" + "\n".join(f"- {p}" for p, _ in problems))
            print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))
        return 0
    if len(sys.argv) >= 3 and sys.argv[1] == "--text":
        src = sys.stdin if sys.argv[2] == "-" else open(sys.argv[2], encoding="utf-8")
        problems = check_text(src.read(), flows)
        for p, _ in problems:
            print(f"- {p}")
        return 1 if problems else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
