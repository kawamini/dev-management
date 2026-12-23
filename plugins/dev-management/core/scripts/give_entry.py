#!/usr/bin/env python3
"""依頼の判定の文（core/ENTRY.md）を、エージェントの入力に入れる。SessionStart・UserPromptSubmit・PreCompact の hook（hooks/entry.sh）から使う。

発言のたびに全文を入れると、同じ文が会話にたまり続けるので、道具と時機によって、入れる文を変える（理由は decisions/D08）。
- Claude Code：会話の最初と、会話が要約された直後（SessionStart）に、全文を入れる。発言のたび（UserPromptSubmit）には、
  全文に従うよう促す合図（core/ENTRY_CUE.md）だけを入れる
- Copilot と、見分けられない道具：会話の最初の発言と、会話が要約された後の最初の発言に、全文を入れる。ほかの発言には、合図だけを入れる。
  Copilot には、要約の直後に文を入れる hook が無い。そこで、全文を渡したら会話ごとの控えを作り、要約の直前（PreCompact）に控えを消す。
  控えが無い発言には、全文を入れる。控えを作れないときや、会話の番号が分からないときは、発言のたびに全文が入る

ENTRY.md と ENTRY_CUE.md の中の {{ROOT}} は、プラグインのフォルダの絶対パスに置き換える（エージェントは環境変数を読めないので、
工程のファイルを開けるように実際のパスを渡す）。Claude Code と Copilot のどちらにも届く JSON（harness.context_output）で出す。

開いたプロジェクトに、古い形の途中の試行（工程「試行を新しい形に移す」、core/steps/migrate-trial.md）があれば、
発言のたびに入れる文の前に、そのことを知らせる段落を足す。試行のフォルダの有無は PC ごとに違うので、どの PC でも、
開いたプロジェクトのファイルを見て決める。移し終えると report/plan.html ができるので、知らせは出なくなる。

発言のたびに入れる文の後には、議事録を残すかどうかの文を足す（gijiroku.py）。会話の最初の発言では、残すかを尋ねる文、オンとオフが切り替わった発言では、
その知らせ、オンの間の発言では「議事録：オン」の合図である。オフの間は何も足さない。要約の後に入れる全文には、議事録の場所と切り替えのコマンドを足す。

使い方：give_entry.py <プラグインのフォルダ> [SessionStart か PreCompact]。2つ目を省くと、発言のたびの hook として動く。標準入力は hook の入力の JSON（試用のログに発言を残すのに使う。読めなくても依頼の判定は出す）
"""
import json
import os
import pathlib
import re
import sys

import gijiroku
import trial_log
from harness import context_output, given_note, is_claude_code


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


def already_given(data):
    """Copilot で、全文をこの会話に渡してあるか。まだなら、これから渡すので控えを作る"""
    try:
        note = given_note(data)
        if note is None:
            return False
        if note.is_file():
            return True
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text("", encoding="utf-8")
    except OSError:
        pass  # 控えを作れなければ、次の発言でも全文を渡す
    return False


def forget(data):
    """Copilot で会話が要約される直前に、控えを消す。次の発言で全文が入り直す"""
    note = given_note(data)
    if note:
        note.unlink(missing_ok=True)
    trial_log.write("compact", data, trigger=data.get("trigger"))


def safely(work, data, empty):
    """議事録の処理を行う。そこで何が起きても、依頼の判定は出し、ユーザーの発言は止めない"""
    try:
        return work(data)
    except Exception:
        trial_log.error("gijiroku", data)
        return empty


def main():
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) >= 2 else pathlib.Path(__file__).resolve().parents[2]
    event = sys.argv[2] if len(sys.argv) >= 3 else "UserPromptSubmit"
    entry, cue = root / "core" / "ENTRY.md", root / "core" / "ENTRY_CUE.md"
    if not entry.is_file():
        return 0  # 依頼の判定が無くても、ユーザーの発言は止めない
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    data = data if isinstance(data, dict) else {}
    claude = is_claude_code(data)
    if event == "PreCompact":  # 文は出さない。Claude Code では、ここで出した文が要約の指示になってしまう
        safely(gijiroku.on_compact, data, None)
        if not claude:
            forget(data)
        return 0
    if event == "SessionStart":
        if claude:
            text = entry.read_text(encoding="utf-8").replace("{{ROOT}}", str(root))
            more = safely(gijiroku.after_compact, data, "") if data.get("source") == "compact" else ""
            if more:
                text += "\n\n" + more
            print(context_output(event, text))
            trial_log.write("start", data, source=data.get("source"), entry_chars=len(text))
        return 0
    short = cue.is_file() and (claude or already_given(data))
    text = (cue if short else entry).read_text(encoding="utf-8").replace("{{ROOT}}", str(root))
    try:
        ids = old_trials(data.get("cwd") or os.getcwd())
    except Exception:
        ids = []  # 確かめられなくても、依頼の判定は出す
    if ids:
        text = old_notice(root, ids) + text
    note, state = safely(lambda d: gijiroku.on_prompt(d, full=not short), data, ("", None))
    if note:
        text += "\n\n" + note
    print(context_output(event, text))
    trial_log.write("entry", data, prompt=data.get("prompt"), entry_chars=len(text), gijiroku=state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
