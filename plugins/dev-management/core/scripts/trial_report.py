#!/usr/bin/env python3
"""試用のログ（trial_log.py が書いたもの）を、発言ごとの表と、数の集計にする。試用の間だけ使い、正式運用では消す。

使い方:
  trial_report.py [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--session <会話の番号の先頭>] [--full] [--dir <ログのフォルダ>]

出すもの（Markdown。標準出力）:
  - 集計：機械で数えられるもの（止めた回数と理由ごとの内訳、止めた後に通った割合、ノウハウが入りきらなかった回数、
    hook のエラー、工程1 を続けてやり直した回数など）
  - 会話ごとの表：発言ごとに、開いた工程、工程表の印、応答の確かめの結果を並べる。「判定」「原因」の列は空けてある。
    振り分けや止め方が正しかったかは人にしか決められないので、エージェントが案を書き、ユーザーが確かめて埋める
  - --full を付けると、表の後に、発言と最後の応答の全文を並べる
"""
import argparse
import collections
import json
import pathlib
import sys

import trial_log


def load(folder, since=None, until=None, session=None):
    rows = []
    for path in sorted(folder.glob("*.jsonl")):
        day = path.stem
        if (since and day < since) or (until and day > until):
            continue
        for ln in open(path, encoding="utf-8"):
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if session and not str(r.get("session") or "").startswith(session):
                continue
            rows.append(r)
    rows.sort(key=lambda r: r.get("time", ""))
    return rows


def turns_of(rows):
    """会話ごとに、発言で区切った turn の並び。turn は {"entry": 行 or None, "knowledge": [...], "check": [...], "error": [...]}"""
    sessions = collections.OrderedDict()
    for r in rows:
        ts = sessions.setdefault(r.get("session") or "?", [])
        if r["event"] == "entry" or not ts:
            ts.append({"entry": None, "knowledge": [], "check": [], "error": []})
        if r["event"] == "entry":
            ts[-1]["entry"] = r
        else:
            ts[-1].setdefault(r["event"], []).append(r)
    return sessions


def fmt_mark(m):
    if not m:
        return ""
    return f"{m['flow']}｜{','.join(map(str, m['steps']))}" + ("｜終わり" if m.get("end") else "")


def one_line(s, n=60):
    s = " ".join(str(s or "").split())
    return (s[:n] + "…") if len(s) > n else s


def cell(s):
    return str(s).replace("|", "\\|")


def summary(sessions):
    c = collections.Counter()
    kinds = collections.Counter()
    errors = collections.Counter()
    biggest = 0
    for turns in sessions.values():
        prev_one = None
        for t in turns:
            if t["entry"]:
                c["prompts"] += 1
            checks = [r for r in t["check"]]
            decisions = [r.get("decision") for r in checks]
            if checks:
                c["responses"] += 1
                last = checks[-1]
                joined = last.get("joined")
                if joined:
                    c["in_flow"] += 1
                    ones = 1 in joined["steps"]
                    if ones and prev_one == joined["flow"]:
                        c["step1_redo"] += 1
                    prev_one = joined["flow"] if ones and not joined.get("end") else None
                else:
                    prev_one = None
            for d in decisions:
                c[f"decision_{d}"] += 1
            if "block" in decisions:
                c["blocked_responses"] += 1
                if decisions and decisions[-1] == "pass":
                    c["fixed_after_block"] += 1
            for r in checks:
                if r.get("decision") in ("block", "limit"):
                    for p in r.get("problems") or []:
                        if p["kind"] != "todo_summary":
                            kinds[p["kind"]] += 1
            for r in t["knowledge"]:
                c["knowledge"] += 1
                if r.get("agent_id"):
                    c["knowledge_subagent"] += 1
                if r.get("omitted"):
                    c["knowledge_omitted"] += 1
                if r.get("next"):
                    c["knowledge_next"] += 1
                biggest = max(biggest, r.get("chars") or 0)
            for r in t["error"]:
                errors[r.get("where")] += 1
    out = ["## 集計", ""]
    out.append(f"- 発言：{c['prompts']}（会話 {len(sessions)}）。応答を確かめた応答：{c['responses']}。そのうち工程表の印があったもの：{c['in_flow']}")
    out.append(f"- 応答の確かめ：通した {c['decision_pass']}、止めた {c['decision_block']}、問題があったが上限で通した {c['decision_limit']}")
    if c["blocked_responses"]:
        out.append(f"- 止めた応答のうち、直して通ったもの：{c['fixed_after_block']} / {c['blocked_responses']}")
    if kinds:
        out.append("- 止めた（上限で通したものを含む）問題の種類：" + "、".join(f"{k} {n}" for k, n in kinds.most_common()))
    out.append(f"- 工程1 を、前の応答に続けてやり直した応答：{c['step1_redo']}")
    out.append(f"- ノウハウを渡した回数：{c['knowledge']}（サブエージェントの中 {c['knowledge_subagent']}）。入りきらないファイルがあった回：{c['knowledge_omitted']}。"
               f"次の工程の案内を付けた回：{c['knowledge_next']}。渡した文の最大の字数：{biggest}")
    out.append("- hook のエラー：" + ("、".join(f"{k} {n}" for k, n in errors.items()) if errors else "なし"))
    return out


def table(sid, turns, full):
    first = next((r for t in turns for r in ([t["entry"]] if t["entry"] else []) + t["check"] + t["knowledge"]), {})
    out = ["", f"### 会話 {sid}", "",
           f"作業フォルダ：`{first.get('cwd')}`。道具：{first.get('tool')}。版：{first.get('version')}。会話の記録：`{first.get('transcript')}`", "",
           "| # | 時刻 | 発言 | 開いた工程 | 工程表の印 | 応答の確かめ | 判定 | 原因 |", "|---|---|---|---|---|---|---|---|"]
    for i, t in enumerate(turns, 1):
        e = t["entry"] or {}
        time = (e.get("time") or (t["check"] or t["knowledge"] or [{}])[0].get("time") or "")[11:19]
        steps = []
        for r in t["knowledge"]:
            name = r.get("step") or ""
            tag = "（サブ）" if r.get("agent_id") else ""
            extra = "（入りきらない）" if r.get("omitted") else ""
            steps.append(f"{name}{tag}{extra}")
        last = t["check"][-1] if t["check"] else {}
        checks = " → ".join(
            r.get("decision", "") + ("(" + ",".join(p["kind"] for p in r.get("problems") or [] if p["kind"] != "todo_summary") + ")"
                                     if r.get("problems") else "")
            for r in t["check"])
        if t["error"]:
            checks += "、エラー " + ",".join(str(r.get("where")) for r in t["error"])
        out.append(f"| {i} | {time} | {cell(one_line(e.get('prompt')))} | {cell('、'.join(steps))} | "
                   f"{cell(fmt_mark(last.get('joined')))} | {cell(checks)} |  |  |")
    if full:
        for i, t in enumerate(turns, 1):
            e = t["entry"] or {}
            last = t["check"][-1] if t["check"] else {}
            out += ["", f"#### {i}", "", "発言：", "", "```text", str(e.get("prompt") or ""), "```", "", "最後の応答：", "",
                    "```text", str(last.get("response") or ""), "```"]
            for r in t["check"]:
                for p in r.get("problems") or []:
                    out.append(f"- {r.get('decision')}：{p['text']}")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--since")
    ap.add_argument("--until")
    ap.add_argument("--session")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--dir")
    a = ap.parse_args()
    folder = pathlib.Path(a.dir).expanduser() if a.dir else trial_log.folder()
    rows = load(folder, a.since, a.until, a.session)
    if not rows:
        print(f"ログがありません（{folder}）。記録は、そのフォルダに印のファイル on があるときだけ行います")
        return 1
    sessions = turns_of(rows)
    out = [f"# 試用のログ（{rows[0]['time'][:10]} 〜 {rows[-1]['time'][:10]}）", ""] + summary(sessions) + ["", "## 会話ごと"]
    for sid, turns in sessions.items():
        out += table(sid, turns, a.full)
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
