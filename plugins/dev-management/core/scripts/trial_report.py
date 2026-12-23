#!/usr/bin/env python3
"""試用のログ（trial_log.py が書いたもの）を、発言ごとの表と、数の集計にする。試用の間だけ使い、正式運用では消す。

使い方:
  trial_report.py [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--session <会話の番号の先頭>] [--full] [--dir <ログのフォルダ>]

出すもの（Markdown。標準出力）:
  - 集計：機械で数えられるもの（止めた回数と理由ごとの内訳、止めた後に通った割合、ノウハウが入りきらなかった回数、
    hook のエラー、工程1 を続けてやり直した回数など）
  - 会話ごとの表：発言ごとに、開いた工程、工程表の印、応答の確かめの結果、使ったトークン数を並べる。「判定」「原因」の列は空けてある。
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
        if r["event"] in ("start", "compact"):
            continue  # 会話の始まりか要約のときの記録。発言ではない
        ts = sessions.setdefault(r.get("session") or "?", [])
        if r["event"] == "entry" and ts and r.get("tokens"):
            # 発言の行のトークン数は、前の応答の後から発言までの分（バックグラウンドのサブエージェントなど）。前の発言に入れる
            ts[-1].setdefault("carry", []).append(r)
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


def zero():
    return {"calls": 0, "input": 0, "cache_write": 0, "cache_read": 0, "output": 0}


def add(acc, v):
    for k in acc:
        acc[k] += int(v.get(k) or 0)
    return acc


def total(models):
    """モデルごとの数を、モデルをまたいで足す"""
    acc = zero()
    for v in models.values():
        add(acc, v)
    return acc


def turn_tokens(t):
    """発言1回分のトークン数 (メインのモデルごとの数, サブエージェントの番号ごとの {種類, 説明, モデルごとの数}, 数えられたか)。
    check の行（止めて直させた後の行も）と、次の発言の行に入った分を足す"""
    main, subs = {}, {}
    rows = [r for r in t["check"] if not r.get("agent_id")] + t.get("carry", [])
    counted = bool(t["check"]) and all(r.get("tokens") is not None for r in rows)
    for r in rows:
        tk = r.get("tokens") or {}
        for model, v in (tk.get("main") or {}).items():
            add(main.setdefault(model, zero()), v)
        for a in tk.get("subagents") or []:
            s = subs.setdefault(a.get("agent_id"), {"agent_type": a.get("agent_type"), "description": a.get("description"), "models": {}})
            for model, v in (a.get("models") or {}).items():
                add(s["models"].setdefault(model, zero()), v)
    return main, subs, counted


def kilo(n):
    if n >= 1000000:
        return f"{n / 1000000:.1f}M"
    return f"{n / 1000:.1f}k" if n < 100000 else f"{n / 1000:.0f}k"


def fmt_tok(acc, detail=False):
    """入力の合計/出力。detail なら、入力の内訳と呼び出しの回数も書く"""
    inp = acc["input"] + acc["cache_write"] + acc["cache_read"]
    if not detail:
        return f"{kilo(inp)}/{kilo(acc['output'])}" if acc["calls"] else ""
    return (f"入力 {kilo(inp)}（キャッシュなし {kilo(acc['input'])}、書き込み {kilo(acc['cache_write'])}、"
            f"読み {kilo(acc['cache_read'])}）、出力 {kilo(acc['output'])}、呼び出し {acc['calls']} 回")


def token_summary(sessions):
    """トークン数の集計の行"""
    main_all, sub_all, by_model, by_type, by_flow = zero(), zero(), {}, {}, {}
    counted = missed = 0
    for turns in sessions.values():
        for t in turns:
            if not t["entry"]:
                continue
            main, subs, ok = turn_tokens(t)
            if not ok:
                missed += 1
                continue
            counted += 1
            m, s = total(main), zero()
            add(main_all, m)
            for model, v in main.items():
                add(by_model.setdefault(model, zero()), v)
            for a in subs.values():
                at = total(a["models"])
                add(s, at)
                bt = by_type.setdefault(a.get("agent_type") or "?", {"agents": 0, **zero()})
                bt["agents"] += 1
                add(bt, at)
                for model, v in a["models"].items():
                    add(by_model.setdefault(model, zero()), v)
            add(sub_all, s)
            last = t["check"][-1] if t["check"] else {}
            flow = (last.get("joined") or {}).get("flow") or "工程表なし"
            f = by_flow.setdefault(flow, {"n": 0, "main": zero(), "sub": zero()})
            f["n"] += 1
            add(f["main"], m)
            add(f["sub"], s)
    out = [f"- トークン数を数えた発言：{counted}（数えられなかった発言 {missed}。Copilot の発言、発言の後にログを始めた発言、応答を確かめる hook が動かなかった発言）"]
    if not counted:
        return out
    out.append(f"  - メインエージェント：{fmt_tok(main_all, True)}")
    out.append(f"  - サブエージェント：{fmt_tok(sub_all, True)}")
    for model, v in sorted(by_model.items()):
        out.append(f"  - モデル {model}：{fmt_tok(v, True)}")
    for at, v in sorted(by_type.items()):
        out.append(f"  - サブエージェントの種類 {at}（{v['agents']} 体）：{fmt_tok(v, True)}")
    for flow, f in sorted(by_flow.items(), key=lambda x: -x[1]["n"]):
        n = f["n"]
        avg = lambda acc: {k: v // n for k, v in acc.items()}
        out.append(f"  - 発言1回あたりの平均（{flow}、{n} 回）：メイン {fmt_tok(avg(f['main']))}、サブ {fmt_tok(avg(f['sub'])) or '0'}（入力の合計/出力）")
    return out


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
            if checks and "delivered" in checks[-1]:
                long = len(checks[-1].get("response") or "") >= 600
                c["long"] += long
                c["long_not_delivered"] += long and not checks[-1]["delivered"]
            for r in checks:
                if r.get("decision") in ("found", "block", "limit"):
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
    out.append(f"- 応答の確かめ：問題なし {c['decision_pass']}、問題あり {c['decision_found']}。版 1.6.0 までの、止めた {c['decision_block']}、問題があったが上限で通した {c['decision_limit']}")
    out.append(f"- 600字以上の応答 {c['long']} のうち、工程「渡す」のファイルを開かずに書いたもの：{c['long_not_delivered']}（版 1.7.0 から）")
    if c["blocked_responses"]:
        out.append(f"- 止めた応答のうち、直して通ったもの：{c['fixed_after_block']} / {c['blocked_responses']}")
    if kinds:
        out.append("- 見つけた問題の種類：" + "、".join(f"{k} {n}" for k, n in kinds.most_common()))
    out.append(f"- 工程1 を、前の応答に続けてやり直した応答：{c['step1_redo']}")
    out.append(f"- ノウハウを渡した回数：{c['knowledge']}（サブエージェントの中 {c['knowledge_subagent']}）。入りきらないファイルがあった回：{c['knowledge_omitted']}。"
               f"次の工程の案内を付けた回：{c['knowledge_next']}。渡した文の最大の字数：{biggest}")
    out.append("- hook のエラー：" + ("、".join(f"{k} {n}" for k, n in errors.items()) if errors else "なし"))
    out += token_summary(sessions)
    return out


def table(sid, turns, full):
    first = next((r for t in turns for r in ([t["entry"]] if t["entry"] else []) + t["check"] + t["knowledge"]), {})
    out = ["", f"### 会話 {sid}", "",
           f"作業フォルダ：`{first.get('cwd')}`。道具：{first.get('tool')}。版：{first.get('version')}。会話の記録：`{first.get('transcript')}`", "",
           "トークンの列は、入力の合計（キャッシュの書き込みと読みを含む）/出力。サブは、その発言の間に動いたサブエージェントの合計", "",
           "| # | 時刻 | 発言 | 開いた工程 | 工程表の印 | 応答の確かめ | トークン（メイン） | トークン（サブ） | 判定 | 原因 |",
           "|---|---|---|---|---|---|---|---|---|---|"]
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
        main, subs, ok = turn_tokens(t)
        tok_main = fmt_tok(total(main)) if ok else "—"
        if not ok:
            tok_sub = "—"
        elif subs:
            tok_sub = f"{fmt_tok(total({k: total(a['models']) for k, a in subs.items()}))}（{len(subs)} 体）"
        else:
            tok_sub = ""
        out.append(f"| {i} | {time} | {cell(one_line(e.get('prompt')))} | {cell('、'.join(steps))} | "
                   f"{cell(fmt_mark(last.get('joined')))} | {cell(checks)} | {tok_main} | {tok_sub} |  |  |")
    if full:
        for i, t in enumerate(turns, 1):
            e = t["entry"] or {}
            last = t["check"][-1] if t["check"] else {}
            out += ["", f"#### {i}", "", "発言：", "", "```text", str(e.get("prompt") or ""), "```", "", "最後の応答：", "",
                    "```text", str(last.get("response") or ""), "```"]
            for r in t["check"]:
                for p in r.get("problems") or []:
                    out.append(f"- {r.get('decision')}：{p['text']}")
            main, subs, ok = turn_tokens(t)
            if ok:
                out += ["", "トークン数："]
                for model, v in main.items():
                    out.append(f"- メイン（{model}）：{fmt_tok(v, True)}")
                for aid, a in subs.items():
                    for model, v in a["models"].items():
                        out.append(f"- サブ {a.get('agent_type')}「{a.get('description')}」（{model}、{aid}）：{fmt_tok(v, True)}")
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
