"""試用の間だけ、3つの hook が動いた様子をログに残す。仕組みが思ったとおりに働いたか、働かなかったなら何が原因かを、
後から分析できるようにするため（分析は trial_report.py）。

正式運用に移るときは、このファイルと trial_report.py を消し、次の呼び出しを消す。
  - give_entry.py・give_knowledge.py・check_response.py の `trial_log` を使う行
  - scripts/sync.sh・sync.ps1 の --status の「試用のログ」の行

記録するのは、ログのフォルダ（既定は ~/.dev-management/trial-log/。環境変数 DEV_MANAGEMENT_TRIAL_LOG で変えられる）に
印のファイル `on` があるときだけ。始めるときは `mkdir -p ~/.dev-management/trial-log && touch ~/.dev-management/trial-log/on`、
止めるときは `on` を消す。ログは各 PC の手元にだけ置き、Git には入れない。発言と応答を全文で残すため
（会話の記録は Claude Code が一定の日数で消すので、ログだけで中身を追えるようにする）。

1日1ファイル（YYYY-MM-DD.jsonl）に、hook が動くたびに1行の JSON を書き足す。どの行にも共通の項目
（time・event・tool・session・agent_id・agent_type・version・root・cwd・transcript）があり、event ごとに次を足す。
  - entry：ユーザーの発言（prompt）と、渡した依頼の判定の文の字数
  - knowledge：開いた core/ のファイル、渡したノウハウのファイルと字数、入りきらなかったファイル、点検の項目を渡したか、
    次の工程の案内を渡したか（どの工程表の案内か）
  - check：応答の文、工程表の印（この応答と前の応答）、この応答で開いた・書き換えたファイル、見つけた問題（種類と文）、
    判定（pass：問題なし／block：止めた／limit：問題があったが止める上限で通した）と、それまでに止めた回数
  - error：hook の中で起きたエラー（hook はエラーでもエージェントを止めないので、ここにしか残らない）

ログを書けなくても、hook の働きは変えない（ここで起きたエラーはすべて捨てる）。
"""
import datetime
import json
import os
import pathlib
import traceback

ROOT = pathlib.Path(__file__).resolve().parents[2]  # プラグインのフォルダ

# check の問題の文から、問題の種類を決める（check_response.py の文の言い回しに合わせる）。上から順に見て、最初に合ったもの
KINDS = [
    ("no_mark", "工程表の印（［工程表：…｜工程：…］）が無い"),
    ("unknown_flow", "に当たる工程表のファイルが無い"),
    ("split", "「応答の区切り」の表のどの応答にも収まらない"),
    ("trace_missing", "行った跡が揃っていない"),
    ("trace_unmarked", "があるのに、工程表の印に工程"),
    ("wrong_start", "から始まっている"),
    ("skipped_steps", "を通って進むのに"),
    ("bad_transition", "で進めない"),
    ("step_not_opened", "を、この応答の中で開いていない。前の応答で"),
    ("knowledge_not_opened", "を、この応答の中で開いていない（工程のファイルの表"),
    ("redo_missing", "その後にやり直していない"),
    ("todo_summary", "行う工程："),
]


def folder():
    return pathlib.Path(os.environ.get("DEV_MANAGEMENT_TRIAL_LOG") or "~/.dev-management/trial-log").expanduser()


def enabled():
    try:
        return (folder() / "on").is_file()
    except Exception:
        return False


def _version():
    try:
        return json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")).get("version")
    except Exception:
        return None


def _tool(data):
    t = str(data.get("transcript_path") or "")
    if "/.copilot/" in t.replace("\\", "/"):
        return "copilot"
    if "hook_event_name" in data:
        return "claude-code"
    return "unknown"


def kind_of(text):
    for kind, key in KINDS:
        if key in text:
            return kind
    return "other"


def write(event, data, **fields):
    """1行を書き足す。data は hook の入力の JSON（無ければ {}）"""
    if not enabled():
        return
    try:
        data = data if isinstance(data, dict) else {}
        now = datetime.datetime.now().astimezone()
        row = {
            "time": now.isoformat(timespec="milliseconds"),
            "event": event,
            "tool": _tool(data),
            "session": data.get("session_id"),
            "agent_id": data.get("agent_id"),
            "agent_type": data.get("agent_type"),
            "version": _version(),
            "root": str(ROOT),
            "cwd": data.get("cwd") or os.getcwd(),
            "transcript": data.get("transcript_path"),
            "input_keys": sorted(data.keys()),  # 道具ごとの入力の形の違いを、後から確かめるため
        }
        row.update(fields)
        path = folder() / f"{now:%Y-%m-%d}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
    except Exception:
        pass


def error(where, data):
    """except の中から呼ぶ。起きたエラーを、どの hook で起きたかと一緒に残す"""
    write("error", data, where=where, traceback=traceback.format_exc())


def problems(items):
    """check の問題 (文, 工程の番号の集合) の並びを、ログに書く形にする"""
    return [{"kind": kind_of(t), "steps": sorted(s), "text": t} for t, s in items]


def mark(m):
    """check_response.read_mark の結果を、ログに書く形にする"""
    if not m:
        return None
    return {"flow": m[0], "steps": sorted(m[1]), "end": m[2]}

