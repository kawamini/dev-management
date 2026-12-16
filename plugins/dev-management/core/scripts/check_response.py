#!/usr/bin/env python3
"""流れの中の応答が、段のとおりにできているかを確かめる。

応答の最後の行の流れの印（［流れ：<名前>｜段：<番号>,...］）から、行った段を読み取って確かめる。
段ごとの決まりはこのスクリプトに書かない。流れのファイル（core/flows/*.md）の表と「応答の区切り」、
段のファイルの表の「行った跡」「系統」「使う知識」「足す知識」を読んで決める。

確かめること:
  - 印の番号が、流れの「応答の区切り」の表のどれか1つの応答に収まるか
  - 「行った跡」のある段は、印の番号と跡が合っているか（番号があるのに跡が無い／跡があるのに番号が無い）。
    跡があるかどうかまでを見て、中身が正しいかは見ない
  - 印にある段のファイルと、それが指すファイル（parts.required）を、この応答の中で開いたか（--hook のときだけ）。
    段のファイルを開いたときに give_knowledge.py が中身を渡したファイルは、開いたものとみなす。前の応答で
    開いたものは数えない（会話が長くなると、前の方の中身は見落とされやすい）

使い方:
  check_response.py --text <ファイル|->   応答の文だけを確かめる（hook の無い環境で、点検の段から使う）。
                                         ファイルを開いたかと、ファイルの書き換えの跡は確かめない。
                                         問題があれば一覧を出して終了コード 1
  check_response.py --hook               Claude Code の Stop の hook から使う。標準入力の JSON の
                                         last_assistant_message（最後の応答の文）と、transcript_path の会話の記録の
                                         この応答の部分を確かめる。問題があれば、応答を終えさせずに直させる
                                         （decision: block）。直させるのは1回だけ
"""
import json
import re
import sys

from give_knowledge import compose
from parts import core_path, load_flows, required, traces

MARK = re.compile(r"[［\[]流れ[：:](?P<flow>[^｜|］\]]+)[｜|]段[：:](?P<steps>[0-9,，、\s]+)(?P<end>[｜|]\s*終わり\s*)?[］\]]")  # 半角の括弧も受ける
SUFFIX = r"(（[^）\n]*）|\([^)\n]*\))?(\*\*)?\s*[：:]"  # 見出しの後ろ。括弧の補いと太字を挟んでもよい


def label(name):
    """行の頭にある見出し（`対象：` など）。箇条書きの記号・引用の > ・太字が前にあってもよい。
    「置き換える範囲（1つ目）：」のように、括弧の補いを挟んでもよい"""
    return re.compile(r"^[ \t>*#`\-・\d.)）]*(\*\*)?" + re.escape(name) + SUFFIX, re.M)


def read_mark(text):
    """最後に出てくる流れの印（流れの名前, 段の番号の集合, 流れが終わったか）。無ければ None"""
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


def holds(kind, names, text, writes):
    """跡が1つあるか。確かめられないときは None"""
    if kind == "heading":
        return all(label(n).search(text) for n in names)
    if kind == "write":
        if writes is None:
            return None
        return any(w and "/dev-management-private/" not in w.replace("\\", "/") for w in writes)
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


def check_text(text, flows, writes=None):
    """応答の文と、この応答で書き換えたファイル（writes。分からなければ None）で分かる問題の一覧"""
    mark = read_mark(text)
    if mark is None:
        return []
    name, nums, _ = mark
    if name not in flows:
        return [f"流れの印の名前「{name}」に当たる流れのファイルが無い（core/flows/ の見出しの名前を使う）"]
    flow, problems = flows[name], []

    if flow.responses and not any(nums <= r for r in flow.responses):
        problems.append(f"印の段（{','.join(map(str, sorted(nums)))}）が、流れの「応答の区切り」の表のどの応答にも収まらない。"
                        "返事を待つところで応答を終え、その応答で行った段だけを印に書く")

    for n, paths in sorted(flow.files.items()):
        for path in paths:
            alts = traces(path)
            if not alts:
                continue
            results = [unmet(alt, text, writes) for alt in alts]
            if any(r is None for r in results):
                continue
            seen = any(not r for r in results)
            if n in nums and not seen:
                best = min(results, key=len)
                problems.append(f"段{n} を印に書いたのに、行った跡が揃っていない（core/{path} の表の「行った跡」）。"
                                f"足りないもの：{'、'.join(best)}。段{n} を行い、跡を揃える。行っていない段なら、印に書かない")
            elif n not in nums and seen:
                items = "、".join(item for alt, r in zip(alts, results) if not r for _, _, item in alt)
                problems.append(f"段{n} を行った跡（{items}）があるのに、流れの印に段{n} の番号が無い。この応答で行った段を、すべて印に書く")
    return problems


WRITE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")


def is_prompt(d):
    """ユーザーの発言か。Stop の hook が止めたときに入る文（Stop hook feedback）は、同じ応答の続きとして扱う"""
    if d.get("type") != "user" or d.get("isMeta"):
        return False
    c = d.get("message", {}).get("content")
    if isinstance(c, str):
        return not c.startswith("Stop hook feedback")
    return isinstance(c, list) and any(x.get("type") == "text" for x in c) and not any(x.get("type") == "tool_result" for x in c)


def turns(transcript):
    """発言ごとに区切った (応答の最後の文, その発言の中で読んだファイル, 書き換えたファイル) の一覧"""
    out = []
    for ln in open(transcript, encoding="utf-8"):
        try:
            d = json.loads(ln)
        except ValueError:
            continue
        if is_prompt(d):
            out.append({"text": [], "reads": [], "writes": []})
            continue
        if not out:
            continue
        c = d.get("message", {}).get("content")
        if d.get("type") == "user" and isinstance(c, list) and any(x.get("type") == "tool_result" for x in c):
            out[-1]["text"] = []  # 道具を使った後の文だけを、最後の文として残す
        if d.get("type") == "assistant" and isinstance(c, list):
            for x in c:
                if x.get("type") == "text":
                    out[-1]["text"].append(x.get("text", ""))
                if x.get("type") == "tool_use" and x.get("name") == "Read":
                    out[-1]["reads"].append(str(x.get("input", {}).get("file_path", "")))
                if x.get("type") == "tool_use" and x.get("name") in WRITE_TOOLS:
                    inp = x.get("input", {})
                    out[-1]["writes"].append(str(inp.get("file_path") or inp.get("notebook_path") or ""))
    return [("\n".join(t["text"]), t["reads"], t["writes"]) for t in out]


def opened_now(reads):
    """この応答の中で読んだことになる、core/ の下のファイル。開いたものと、段のファイルを開いたときに hook が渡したもの"""
    done = {q for q in (core_path(p) for p in reads) if q}
    for q in list(done):
        if q.startswith("steps/"):
            done |= set(compose(q)[1])
    return done


def check_hook(data, flows):
    ts = turns(data["transcript_path"])
    if not ts:
        return []
    text, reads_now, writes_now = ts[-1]
    # hook が動く時点では、最後の応答の文が会話の記録にまだ書かれていないことがある。hook に渡された文を使う
    if data.get("last_assistant_message"):
        text = data["last_assistant_message"]
    done = opened_now(reads_now)
    problems = []
    mark = read_mark(text)

    # 流れに入った、または流れの途中なのに、印が無い
    if mark is None:
        entered = any("/core/flows/" in p.replace("\\", "/") for p in reads_now)
        prev = read_mark(ts[-2][0]) if len(ts) >= 2 else None
        ongoing = prev is not None and prev[0] in flows and not prev[2]
        if entered or ongoing:
            problems.append("流れの中の応答なのに、最後の行に流れの印（［流れ：…｜段：…］）が無い。流れのファイルの「流れの印」の形で付ける")
        return problems

    problems += check_text(text, flows, writes_now)
    name, nums, _ = mark
    if name in flows:
        told = set()  # 2つの段が同じ知識を使うとき、1回だけ挙げる
        for n in sorted(nums):
            path = flows[name].steps.get(n)
            if not path:
                # 直す対象の種類でファイルが分かれる段は、この応答で開いたものを確かめる。どれも開いていなければ、
                # Skill に任せる種類（レポート・スライド）かもしれないので、確かめない
                path = next((q for q in flows[name].files.get(n, []) if q in done), None)
            if not path:
                continue
            missing = [q for q in required(path) if q not in told and q not in done]
            if path in missing:
                told.add(path)
                problems.append(f"段{n} のファイル core/{path} を、この応答の中で開いていない。前の応答で開いていても、行う段のファイルは応答ごとに開く。開いて、書いてあるとおりに行う")
            elif missing:
                told.update(missing)
                files = "、".join(f"core/{q}" for q in missing)
                problems.append(f"段{n}（core/{path}）で読むファイル {files} を、この応答の中で開いていない（段のファイルの表の「系統」「使う知識」「足す知識」）。開いて、書いてあるとおりに行う")
    return problems


def main():
    flows = load_flows()
    if len(sys.argv) >= 2 and sys.argv[1] == "--hook":
        try:
            data = json.load(sys.stdin)
            problems = check_hook(data, flows)
        except Exception:
            return 0  # 確かめられないときは、応答を止めない
        if problems and not data.get("stop_hook_active"):
            reason = "流れの点検で、次の問題が見つかった。直してから応答を終える。\n" + "\n".join(f"- {p}" for p in problems)
            print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))
        return 0
    if len(sys.argv) >= 3 and sys.argv[1] == "--text":
        src = sys.stdin if sys.argv[2] == "-" else open(sys.argv[2], encoding="utf-8")
        problems = check_text(src.read(), flows)
        for p in problems:
            print(f"- {p}")
        return 1 if problems else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
