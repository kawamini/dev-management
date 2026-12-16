#!/usr/bin/env python3
"""流れの中の応答が、段のとおりにできているかを確かめる。

応答の最後の行の流れの印（［流れ：<名前>｜段：<番号>,...］）から、行った段を読み取り、
段ごとに決まった確かめをする。流れの表（core/flows/*.md）から、段の番号とファイルの対応を読む。

使い方:
  check_response.py --text <ファイル|->   応答の文だけを確かめる（hook の無い環境で、点検の段から使う）。
                                         問題があれば一覧を出して終了コード 1
  check_response.py --hook               Claude Code の Stop の hook から使う。標準入力の JSON の
                                         last_assistant_message（最後の応答の文）を確かめ、transcript_path の会話の
                                         記録から、この応答の中で次の2つができているかを見る。
                                         - 印にある段ごとに、段のファイルと、その表の「系統」「使う知識」「足す知識」が
                                           指すファイル（parts.required）を、この応答の中で開いたか。段のファイルを
                                           開いたときに give_knowledge.py が中身を渡したファイルは、開いたものとみなす。
                                           前の応答で開いたものは数えない（会話が長くなると、前の方の中身は見落とされやすい）
                                         - 文書を書き換えたのに、印に書く段（名前が「書く」で始まる段）が無くないか
                                         - この応答で段のファイルを開いたのに、その段の番号が印に無くないか
                                         問題があれば、応答を終えさせずに直させる（decision: block）。直させるのは1回だけ
"""
import json
import re
import sys

from give_knowledge import compose
from parts import core_path, load_flows, required

MARK = re.compile(r"[［\[]流れ[：:](?P<flow>[^｜|］\]]+)[｜|]段[：:](?P<steps>[0-9,，、\s]+)(?P<end>[｜|]\s*終わり\s*)?[］\]]")  # 半角の括弧も受ける
SUFFIX = r"(（[^）\n]*）|\([^)\n]*\))?(\*\*)?\s*[：:]"  # 見出しの後ろ。括弧の補いと太字を挟んでもよい


def label(name):
    """見出し（`対象：` など）。太字でもよい。「置き換える範囲（1つ目）：」のように、括弧の補いを挟んでもよい"""
    return re.compile(r"(\*\*)?" + re.escape(name) + SUFFIX)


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


def check_text(text, flows):
    """応答の文だけで分かる問題の一覧"""
    problems = []
    mark = read_mark(text)
    if mark is None:
        return problems
    name, nums, _ = mark
    if name not in flows:
        return [f"流れの印の名前「{name}」に当たる流れのファイルが無い（core/flows/ の見出しの名前を使う）"]

    if name == "止まった質問に答える":
        if 1 in nums and nums - {1}:
            problems.append("段1（意図を確かめる）の応答に、ほかの段が入っている。段1 の応答は言い直しだけで終え、返事を待つ")
        if 1 in nums:
            for lab in ["対象", "分からなかった中身"]:
                if not label(lab).search(text):
                    problems.append(f"段1 の言い直しに、見出し「{lab}：」が無い（steps/confirm-intent.md の進め方2）")
            seg = re.search(r"対象" + SUFFIX + r"(?P<body>.*?)(分からなかった中身|$)", text, flags=re.S)
            if seg and not re.search(r"[「“\"]|^\s*>", seg.group("body"), flags=re.M):
                problems.append("段1 の「対象：」に、原文の引用（「」か >）が無い")
        if 5 in nums and 8 not in nums:
            for lab in ["欠けていた項目", "置き換える範囲", "置き換えた後の文"]:
                if not label(lab).search(text):
                    problems.append(f"段5 の提案に、見出し「{lab}：」が無い（steps/propose-fix.md の進め方4）")
            pat = re.compile(r"置き換える範囲" + SUFFIX + r"(?P<before>.*?)置き換えた後の文" + SUFFIX + r"(?P<after>.*?)(?=置き換える範囲" + SUFFIX + r"|$)", re.S)
            for m in pat.finditer(text):
                before, after = norm(m.group("before")), norm(m.group("after"))
                if len(before) >= 15 and before in after:
                    problems.append("段5 の「置き換えた後の文」が、今の文を丸ごと含んでいる。足しただけで、前後の流れを慣らしていない。前後の文も直す（steps/propose-fix.md の「直し方の形」）")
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

    problems += check_text(text, flows)
    name, nums, _ = mark
    if name in flows:
        flow = flows[name]
        # この応答で段のファイルを開いたのに、その段の番号が印に無い。エージェントが自分で開いた段のファイルだけを見る。
        # 印にある段や、開いたほかの段のファイルが読むもの（系統の FAMILY.md など）は除く
        opened = {q for q in (core_path(p) for p in reads_now) if q and q.startswith("steps/")}
        used = {q for n in nums for path in ([flow.steps.get(n)] if flow.steps.get(n) else flow.files.get(n, []))
                for q in required(path)}
        used |= {q for o in opened for q in required(o)[1:]}
        missed = set()
        for q in sorted(opened - used):
            where = sorted(n for n, paths in flow.files.items() if q in paths)
            if where:
                missed.update(where)
                names = "・".join(f"段{n}" for n in where)
                problems.append(f"この応答で {names} のファイル core/{q} を開いたのに、流れの印に{names} の番号が無い。この応答で行った段を、すべて印に書く")
        # 文書を書き換えたのに、印に書く段が無い。残す段が書く非公開の記録（~/dev-management-private/）は除く。
        # 上で書く段の番号の抜けを挙げたときは、同じことなので挙げない
        docs = [w for w in writes_now if w and "/dev-management-private/" not in w.replace("\\", "/")]
        is_write = lambda n: flow.names.get(n, "").startswith("書く")
        if docs and not any(is_write(n) for n in nums) and not any(is_write(n) for n in missed):
            files = "、".join(sorted({w.replace("\\", "/").rsplit("/", 1)[-1] for w in docs}))
            problems.append(f"この応答で {files} を書き換えたのに、流れの印に書く段が無い。行った段を、すべて印に書く")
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
