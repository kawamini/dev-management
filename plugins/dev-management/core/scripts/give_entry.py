#!/usr/bin/env python3
"""依頼の判定の文（core/ENTRY.md）を、エージェントの入力に入れる。UserPromptSubmit の hook（hooks/entry.sh）から使う。

ENTRY.md の中の {{ROOT}} は、プラグインのフォルダの絶対パスに置き換える（エージェントは環境変数を読めないので、
工程のファイルを開けるように実際のパスを渡す）。Claude Code と Copilot のどちらにも届く JSON（harness.context_output）で出す。

開いたプロジェクトに、古い形の途中の試行（工程「試行を新しい形に移す」、core/steps/migrate-trial.md）があれば、
依頼の判定の文の前に、そのことを知らせる段落を足す。試行のフォルダの有無は PC ごとに違うので、どの PC でも、
開いたプロジェクトのファイルを見て決める。移し終えると report/plan.html ができるので、知らせは出なくなる。

使い方：give_entry.py <プラグインのフォルダ>。標準入力は hook の入力の JSON（試用のログに発言を残すのに使う。読めなくても依頼の判定は出す）
"""
import json
import os
import pathlib
import re
import sys

import trial_log
from harness import context_output


RUNNING = {"running", "paused"}  # 途中の試行の status（core/knowledge/trial-node.md の「status と誤り」）


def find_trials(cwd):
    """作業フォルダから上へたどって、最初に見つかった trials/ のフォルダ。ホームフォルダより上は見ない。無ければ None"""
    home = pathlib.Path.home().resolve()
    p = pathlib.Path(cwd).resolve()
    for d in [p, *p.parents]:
        if (d / "trials").is_dir():
            return d / "trials"
        if d == home:
            break
    return None


def status_of(node):
    """ノード本体の先頭の項目（frontmatter）の status。読めなければ None"""
    try:
        text = node.read_text(encoding="utf-8")
    except Exception:
        return None
    m = re.match(r"---\n(.*?)\n---", text, re.S)
    s = re.search(r"^status:\s*([A-Za-z]+)", m.group(1), re.M) if m else None
    return s.group(1) if s else None


def old_trials(cwd):
    """古い形の途中の試行の ID の一覧。古い形とは、report/01_plan.md か report/00_summary.md があり、report/plan.html が無いノード"""
    trials = find_trials(cwd)
    if trials is None:
        return []
    out = []
    for d in sorted(p for p in trials.iterdir() if p.is_dir()):
        report = d / "report"
        old = (report / "01_plan.md").is_file() or (report / "00_summary.md").is_file()
        if old and not (report / "plan.html").is_file() and status_of(d / f"{d.name}.md") in RUNNING:
            out.append(d.name)
    return out


def old_notice(root, ids):
    """古い形の途中の試行があることを知らせる段落"""
    return ("# 古い形の途中の試行がある\n\n"
            f"このプロジェクトの trials/ に、古い形（report/01_plan.md・00_summary.md を持ち、report/plan.html が無い）の途中の試行がある：{'、'.join(ids)}。"
            "今の工程表は計画の HTML とステップの md を読んで進むので、これらの試行は、新しい形に移さないと続けられない。"
            "この会話でまだ伝えていなければ、この応答の初めに、そのことと試行の ID をユーザーに伝え、移すかを尋ねる。伝えた後は、ユーザーが移すと言うまで繰り返さない。"
            f"移すときは、工程 `{root}/core/steps/migrate-trial.md` を開いて行う。\n\n")


def main():
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) >= 2 else pathlib.Path(__file__).resolve().parents[2]
    entry = root / "core" / "ENTRY.md"
    if not entry.is_file():
        return 0  # 依頼の判定が無くても、ユーザーの発言は止めない
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    text = entry.read_text(encoding="utf-8").replace("{{ROOT}}", str(root))
    try:
        ids = old_trials(data.get("cwd") or os.getcwd())
    except Exception:
        ids = []  # 確かめられなくても、依頼の判定は出す
    if ids:
        text = old_notice(root, ids) + text
    print(context_output("UserPromptSubmit", text))
    trial_log.write("entry", data, prompt=data.get("prompt"), entry_chars=len(text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
