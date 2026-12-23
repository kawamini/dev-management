#!/usr/bin/env python3
"""議事録（会話で決まったことと、途中で出た質問と答えの流れをまとめたファイル）を残すかどうかを、会話ごとに覚えて切り替える部分。

状態をエージェントに覚えさせると、会話が要約されたときに失われるので、会話の番号（session_id）ごとのファイルに書く。
置き場所は、道具がプラグインごとに用意する、更新しても消えないフォルダ（環境変数 CLAUDE_PLUGIN_DATA）の gijiroku/ である。
状態のファイルが無い会話では、まだ議事録を残すかを尋ねていない。中身は次の JSON である。
  state：asked（尋ねた。まだ答えていない）・on（オン）・off（オフ）
  count：この会話でオンにした回数
  path：今の議事録の場所（絶対パス）。オンにした後、まだ作っていなければ空
  last：前の議事録の場所（オフにする前に書いていたもの）
  compacted：この会話が、オンにする前に要約されたか
  transcript：会話の全文のファイル

使い方は3つある。
- 発言のたびの hook（give_entry.py）が on_prompt() を呼ぶ。発言の中の切り替えの言葉とコマンドを見分け、エージェントに渡す文を返す
- ファイルを書いた後の hook（hooks/gijiroku.sh）が、on_write() を呼ぶ。エージェントが書いたファイルが議事録なら、その場所を状態に書き込む。
  エージェントに命令で書き込ませると、命令ごとに確認が出る設定では、議事録をオンにするたびに、ユーザーが許可を押すことになるからである
- エージェントが、次のコマンドを動かす。コマンドの全体は、hook が渡す文に書いてある
    gijiroku.py <状態のファイル> on                  自由な言葉で、残すと答えられたとき
    gijiroku.py <状態のファイル> off                 自由な言葉で、やめると答えられたとき
    gijiroku.py <状態のファイル> continue <議事録>   前の議事録の続きを頼まれたとき
"""
import json
import os
import pathlib
import re
import shlex
import sys

from harness import WRITE_TOOLS, _files, transcript_of

ASK = """**この会話の議事録を残しますか？**
議事録は、この会話で決まったことと、途中で出た質問と答えの**流れ**をまとめたファイルです。後で経緯を見返すときや、別のチャットで続きを始めるときに使います。
残すなら「議事録オン」と書いてください。途中でやめるときは「議事録オフ」です。何も書かなければ残しません。"""

# 行の頭の「議事録オン」「議事録オフ」。直後は、行の終わり、空白、句読点（と感嘆符）に限る。「議事録オンにした会話では」では切り替えない
WORD = r"[ \t　]*議事録(?P<word>オン|オフ)(?=$|[\s、。，．,.!！])"
# 打ったままのコマンドと、Copilot の対話の画面で、コマンドの説明文に置き換わった形
COMMAND = r"[ \t]*/dev-management:gijiroku-(?P<cmd>on|off)(?=$|\s)"
INVOKED = r'The user explicitly invoked the "/dev-management:gijiroku-(?P<inv>on|off)" skill\.'
MINUTES = re.compile(r"/discuss_wip/[^/]+/(?:議事録\d+|記録)\.md$")  # 議事録のファイル
SWITCH = re.compile(rf"^(?:{WORD}|{COMMAND}|{INVOKED})", re.M)
# 道具が発言に付ける、ユーザーが打っていない文（開いているファイル、選んだ範囲、貼り付けた文）。この中の言葉では切り替えない
ATTACHED = re.compile(r"<(ide_selection|ide_opened_file|pasted_content|system-reminder)\b[^>]*>.*?</\1\b[^>]*>", re.S)


def switch_of(prompt):
    """発言の中の切り替え。"on"・"off"、無ければ None。2つ以上あれば、最後のもの"""
    found = list(SWITCH.finditer(ATTACHED.sub("", str(prompt or "").replace("\r\n", "\n"))))
    if not found:
        return None
    m = found[-1]
    return "on" if m.group("word") == "オン" else "off" if m.group("word") else m.group("cmd") or m.group("inv")


def state_file(data):
    """hook の入力から、この会話の状態のファイル。会話の番号が分からなければ None"""
    sid = data.get("session_id")
    if not sid:
        return None
    base = os.environ.get("CLAUDE_PLUGIN_DATA") or pathlib.Path.home() / ".dev-management" / "plugin-data"
    return pathlib.Path(base) / "gijiroku" / f"{re.sub(r'[^A-Za-z0-9_-]', '_', str(sid))}.json"


def load(file):
    """状態。ファイルが無ければ None。壊れていて読めなければ、尋ね直さないよう、尋ねた後の状態にする"""
    if not file.is_file():
        return None
    try:
        st = json.loads(file.read_text(encoding="utf-8"))
        return st if isinstance(st, dict) and st.get("state") in ("asked", "on", "off") else {"state": "asked"}
    except ValueError:
        return {"state": "asked"}


def save(file, st):
    """途中まで書いた状態を読ませないよう、別の名前で書いてから置き換える"""
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_name(f"{file.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, file)


def turn(st, to, path=""):
    """状態を on か off に変える。変わったかを返す"""
    if st.get("state") == to and not path:
        return False
    if to == "on":
        if st.get("state") != "on":
            st["count"] = int(st.get("count") or 0) + 1
        st["path"] = path
    elif st.get("path"):
        st["last"], st["path"] = st["path"], ""
    st["state"] = to
    return True


def command(file, *args):
    """エージェントがそのまま動かせるコマンド"""
    script = pathlib.Path(__file__).resolve()
    return " ".join(["python3", shlex.quote(str(script)), shlex.quote(str(file)), *args])


def shown(path, cwd):
    """議事録の場所。作業フォルダの中なら、そこからのパス"""
    try:
        return str(pathlib.Path(path).relative_to(pathlib.Path(cwd).resolve()))
    except ValueError:
        return path


def core(rel):
    return pathlib.Path(__file__).resolve().parents[1] / rel


def ask_text(file):
    return ("# 議事録を残すかを尋ねる\n\n"
            "この会話の最初の発言である。発言にいつもどおり答え、その回答の最後に、次の文を、太字の印（`**`）も含めてそのまま添える（工程表の印を付ける応答では、印のすぐ前に置く）。"
            "尋ねるのはこの1回だけで、後の応答では繰り返さない。\n\n"
            f"{ASK}\n\n"
            "ユーザーが残すと答えるまでは、議事録を作らず、`discuss_wip/` に前からある議事録も開かない。話題に関係しそうでも、開かない。\n\n"
            "ただし、ユーザーが、前の議事録（`議事録<番号>.md` か `記録.md`）の続きから進めるよう頼んだときは、尋ねない。次のコマンドでオンにし、出てきた文に従う。\n\n"
            f"    {command(file, 'continue', '<その議事録の場所>')}\n\n"
            + words_text(file))


def words_text(file):
    return ("議事録を残すかについて、ユーザーが「残して」「やっぱりやめて」のような自由な言葉で答えたら、次のコマンドで切り替え、出てきた文に従う。"
            "議事録についての返事かが分からないときは、切り替えない。\n\n"
            f"    {command(file, 'on')}\n    {command(file, 'off')}")


def on_text(st, cwd):
    """オンに切り替わったときに渡す文"""
    head = "議事録：オンに切り替わった。切り替えは済んでいるので、切り替えのコマンドは動かさない。回答を書く前に、"
    tail = (f"。作り方は、工程 `{core('steps/track-conversation.md')}` の「議事録を新しく作る」にある。ファイルは、命令（Bash）ではなく、ファイルを書く道具（Write）で作る。"
            "hook がその書き込みを見て、議事録の場所を覚えるからである。"
            "回答には、議事録をオンにしたことと、その場所を1行で書く。"
            "ユーザーが、前からある議事録の続きに書くよう頼んでいるときだけは、新しく作らず、その議事録を、ファイルを書き換える道具（Edit）で書き足す。")
    if st["count"] == 1:
        text = head + "新しい議事録を作る。この会話でオンになるのは初めてなので、この発言より前の議論も、会話の最初からすべて含める" + tail
        if st.get("compacted"):
            text += ("\nこの会話は途中で要約されている。要約に残っていない議論を補うため、作る前に、会話の全文のファイル "
                     f"`{st.get('transcript') or '（場所が分からない）'}` から、ユーザーの発言とエージェントの回答の文を取り出して読む"
                     "（1行が1つの JSON。道具の結果は読まなくてよい）。")
        return text
    last = f"前の議事録 `{shown(st['last'], cwd)}`" if st.get("last") else "前の議事録"
    return (head + f"新しい議事録を作る。この会話でオンになるのは{st['count']}回目なので、{last} には書き足さず、書き換えもしない。"
            "同じ話題なら、同じフォルダに次の番号で作る。見出しのすぐ下に、前の議事録の名前と、オフの間の議論は記録していないことを1行書く。"
            "オフの間の議論の中身は書かない" + tail)


def off_text(st, cwd):
    if st.get("last"):
        return (f"議事録：オフに切り替わった。切り替えは済んでいるので、切り替えのコマンドは動かさない。議事録 `{shown(st['last'], cwd)}` は、消さずにそのまま残す。この発言の分も書き足さず、この後は開かない。"
                "回答には、議事録をオフにしたことを1行で書く。")
    return "議事録：オフに切り替わった。切り替えは済んでいるので、切り替えのコマンドは動かさない。議事録を作らない。回答には、議事録をオフにしたことを1行で書く。"


def cue_text(st, cwd):
    """オンの間の発言に入れる短い合図"""
    if st.get("path"):
        return f"議事録：オン（`{shown(st['path'], cwd)}`）"
    return ("議事録：オン（場所をまだ覚えていない。作っていなければ、工程 "
            f"`{core('steps/track-conversation.md')}` の「議事録を新しく作る」で作る。作ってあれば、この発言の分を、ファイルを書き換える道具（Edit）で書き足す。どちらでも、hook が場所を覚える）")


def on_prompt(data, full=False):
    """発言のたびの hook から呼ぶ。状態を変え、（エージェントに渡す文, 今の状態）を返す。渡す文が無ければ空。
    full は、この発言に依頼の判定の全文を入れるか。Copilot では、要約の後の最初の発言に全文を入れ直すので、
    要約で消えた、自由な言葉で切り替えるためのコマンドも、そのときに入れ直す（Claude Code では after_compact が入れる）"""
    file = state_file(data)
    if file is None or data.get("agent_id"):
        return "", None  # サブエージェントの会話では、尋ねない・切り替えない
    cwd = data.get("cwd") or os.getcwd()
    to = switch_of(data.get("prompt"))
    try:
        st = load(file)
        first = st is None
        st = st or {"state": "asked", "count": 0}
        st["transcript"] = transcript_of(data) or st.get("transcript") or ""
        changed = turn(st, to) if to else False
        if first or changed:
            save(file, st)
    except OSError:
        return ("議事録の切り替えを保存できなかった。ユーザーにそのことを伝える。" if to else ""), None
    if changed:
        text = on_text(st, cwd) if to == "on" else off_text(st, cwd)
        return text + ("\n\n" + words_text(file) if first or full else ""), st["state"]
    if st["state"] == "on":
        return cue_text(st, cwd) + ("\n\n" + words_text(file) if full else ""), "on"
    if to == "off":
        return "議事録は、すでにオフである。回答には、そのことを1行で書く。", "off"
    return (ask_text(file) if first else words_text(file) if full else ""), st["state"]


def on_write(data):
    """ファイルを書いた後の hook から呼ぶ。オンの間に書いたファイルが議事録なら、その場所を覚える。
    すでに場所を覚えているときは、新しい議事録を丸ごと書いたとき（話を大きく変えて、新しい幹を始めたとき）だけ、覚え直す"""
    file = state_file(data)
    if file is None or data.get("agent_id") or data.get("tool_name") not in WRITE_TOOLS:
        return
    st = load(file)
    if not st or st["state"] != "on":
        return
    for _, path in _files(data["tool_name"], data.get("tool_input")):
        path = (pathlib.Path(data.get("cwd") or os.getcwd()) / path).resolve()
        if MINUTES.search(path.as_posix()) and path.is_file() and str(path) != st.get("path") and (
                not st.get("path") or data["tool_name"] in ("Write", "create")):
            st["path"] = str(path)
            save(file, st)
            return


def on_compact(data):
    """会話が要約される直前の hook から呼ぶ。オンにする前に要約されたことを残す"""
    file = state_file(data)
    if file is None or data.get("agent_id"):
        return
    st = load(file)
    if st and not st.get("count") and not st.get("compacted"):
        st["compacted"] = True
        save(file, st)


def after_compact(data):
    """要約の後に、依頼の判定の全文と一緒に渡す文。要約で消えた、議事録の場所と切り替えのコマンドを入れ直す"""
    file = state_file(data)
    st = load(file) if file and not data.get("agent_id") else None
    if not st:
        return ""
    head = cue_text(st, data.get("cwd") or os.getcwd()) + "\n\n" if st["state"] == "on" else ""
    return head + words_text(file)


def main(args):
    if len(args) < 2 or args[1] not in ("on", "off", "continue") or (args[1] == "continue") != (len(args) == 3):
        print("使い方：gijiroku.py <状態のファイル> on | off | continue <議事録>", file=sys.stderr)
        return 2
    file, act = pathlib.Path(args[0]), args[1]
    st = load(file) or {"state": "asked", "count": 0}
    path = ""
    if len(args) == 3:
        path = pathlib.Path(args[2]).expanduser().resolve()
        if not path.is_file():
            print(f"議事録のファイルが無い：{path}", file=sys.stderr)
            return 1
        path = str(path)
    cwd = os.getcwd()
    if act == "continue":
        turn(st, "on", path)
        text = (f"議事録：オン（`{shown(path, cwd)}`）。新しい議事録は作らず、この議事録を開いて、その書式で続きを書き足す。名前は変えない。"
                "回答には、この議事録に書き足すことを1行で書く。")
    elif turn(st, act):
        text = on_text(st, cwd) if act == "on" else off_text(st, cwd)
    else:
        text = cue_text(st, cwd) if act == "on" else "議事録は、すでにオフである。"
    save(file, st)
    print(text)
    return 0


def written():
    """ファイルを書いた後の hook の入口。何が起きても、エージェントの作業は止めない"""
    data = {}
    try:
        data = json.load(sys.stdin)
        on_write(data)
    except Exception:
        import trial_log
        trial_log.error("gijiroku", data)
    return 0


if __name__ == "__main__":
    sys.exit(written() if sys.argv[1:] == ["written"] else main(sys.argv[1:]))
