"""試用の間だけ、3つの hook が動いた様子をログに残す。仕組みが思ったとおりに働いたか、働かなかったなら何が原因かを、
後から分析できるようにするため（分析は trial_report.py）。

正式運用に移るときは、このファイルと trial_report.py、応答を調べてログに残すだけの check_response.py・hooks/check.sh を消し、
次の呼び出しを消す。
  - give_entry.py・give_knowledge.py の `trial_log` を使う行
  - hooks/hooks.json の Stop の hook
  - scripts/sync.sh・sync.ps1 の --status の「試用のログ」の行

記録するのは、ログのフォルダ（既定は ~/.dev-management/trial-log/。環境変数 DEV_MANAGEMENT_TRIAL_LOG で変えられる）に
印のファイル `on` があるときだけ。始めるときは `mkdir -p ~/.dev-management/trial-log && touch ~/.dev-management/trial-log/on`、
止めるときは `on` を消す。ログは各 PC の手元にだけ置き、Git には入れない。発言と応答を全文で残すため
（会話の記録は Claude Code が一定の日数で消すので、ログだけで中身を追えるようにする）。

1日1ファイル（YYYY-MM-DD.jsonl）に、hook が動くたびに1行の JSON を書き足す。どの行にも共通の項目
（time・event・tool・session・agent_id・agent_type・version・root・cwd・transcript）があり、event ごとに次を足す。
  - start：会話の最初か要約の直後に、依頼の判定の全文を渡したこと。始まり方（source。startup・clear・compact）と、全文の字数。
    Claude Code だけ
  - compact：Copilot で、会話が要約される直前に、全文を渡した控えを消したこと。要約のきっかけ（trigger。manual・auto）
  - entry：ユーザーの発言（prompt）と、渡した文（合図か、依頼の判定の全文）の字数
  - knowledge：開いた core/ のファイル、渡したノウハウのファイルと字数、入りきらなかったファイル、点検の項目を渡したか、
    次の工程の案内を渡したか（どの工程表の案内か）。「渡す」のファイルのときは、見つけた抜けと、抜けが無かったか（deliver）
  - check：応答の文、工程表の印（この応答と前の応答）、この応答で開いた・書き換えたファイル、見つけた問題（種類と文）、
    「渡す」のファイルを開いたか（delivered）、判定（pass：問題なし／found：問題があった。どちらも応答は止めない）。
    版 1.6.0 までのログには、応答を止めた block と、問題があったが止める上限で通した limit がある
  - error：hook の中で起きたエラー（hook はエラーでもエージェントを止めないので、ここにしか残らない）

entry と check の行（サブエージェントの中の行を除く。Claude Code だけ）には、さらにトークン数を足す。
  - tokens：同じ会話の前の entry か check の行から、この行までに使ったトークン数。main はメインエージェントの、
    モデルごとの呼び出しの回数（calls）と4種類のトークン数（input：キャッシュを使わなかった入力、cache_write：
    キャッシュに書き込んだ入力、cache_read：キャッシュから読んだ入力、output：出力。思考の分を含む）。subagents は
    サブエージェント1体ごとの番号・種類・説明と、同じ形のモデルごとの数。1トークンあたりの料金が種類ごとに違うので、
    1つの合計にはまとめない。前の行に読んだ位置が無い（ログを始めた直後など）ときは null
  - marks：会話の記録の各ファイルを、何バイト目まで数えたか（と、最後に数えた呼び出しの番号）。次の行はここから数える。
    時刻で区切らないのは、Claude Code が Stop の hook の後に最後の行を書くことがあり、時刻で区切るとそれを落とすため
  数えるもとは、Claude Code の会話の記録（transcript_path）のエージェントの行の message.usage と、同じ名前のフォルダの
  subagents/agent-*.jsonl（種類と説明は同じ名前の .meta.json）。1回の呼び出しは複数の行に分かれ、どの行にも同じ使用量が
  書かれるので、呼び出しの番号（message.id）ごとに1回だけ数える。Agent ツールの結果の totalTokens は最後の1回の呼び出しの
  入力と出力の和で、サブエージェント全体の消費ではないので使わない。

ログを書けなくても、hook の働きは変えない（ここで起きたエラーはすべて捨てる）。
"""
import datetime
import json
import os
import pathlib
import traceback

from harness import is_claude_code, transcript_of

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
    ("not_delivered", "回答を書く前に、工程「渡す」"),
    ("knowledge_not_opened", "で読むファイル"),
    ("step_not_opened", "を、この応答の中で開いていない"),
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
    if is_claude_code(data):
        return "claude-code"
    if "/.copilot/" in str(transcript_of(data) or "").replace("\\", "/"):  # Copilot は、発言のときの hook に記録のパスを渡さない
        return "copilot"
    return "unknown"


def kind_of(text):
    for kind, key in KINDS:
        if key in text:
            return kind
    return "other"


TOKEN_KEYS = (("input", "input_tokens"), ("cache_write", "cache_creation_input_tokens"),
              ("cache_read", "cache_read_input_tokens"), ("output", "output_tokens"))


def _transcript_files(transcript):
    """会話の記録のファイル。メインは "main"、サブエージェントは agent-<番号> の名前で返す"""
    main = pathlib.Path(transcript)
    files = {"main": main}
    for p in sorted((main.with_suffix("") / "subagents").glob("agent-*.jsonl")):
        files[p.stem] = p
    return files


def _end_of_lines(path):
    """書き終わった最後の行の直後の位置（バイト）。書きかけの行は、次に数える"""
    with open(path, "rb") as f:
        pos = f.seek(0, 2)
        while pos > 0:
            step = min(65536, pos)
            pos -= step
            f.seek(pos)
            i = f.read(step).rfind(b"\n")
            if i >= 0:
                return pos + i + 1
    return 0


def _meta(path):
    try:
        m = json.loads(path.with_suffix(".meta.json").read_text(encoding="utf-8"))
        return {"agent_type": m.get("agentType"), "description": m.get("description")}
    except Exception:
        return {}


def usage_since(transcript, prev):
    """prev（前の行の marks）の位置から今までのトークン数と、新しい marks。prev が無ければ、数えずに位置だけ返す"""
    tokens = {"main": {}, "subagents": []} if prev is not None else None
    marks = {}
    for name, path in _transcript_files(transcript).items():
        end = _end_of_lines(path)
        start, skip = (prev or {}).get(name) or [0, None]
        if prev is None:
            marks[name] = [end, None]
            continue
        if start > end:  # ファイルが書き直された
            start, skip = 0, None
        with open(path, "rb") as f:
            f.seek(start)
            blob = f.read(end - start)
        seen, last, models = {skip}, skip, {}
        for ln in blob.splitlines():
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            m = r.get("message") if r.get("type") == "assistant" else None
            if not isinstance(m, dict) or not m.get("id") or not isinstance(m.get("usage"), dict):
                continue
            last = m["id"]
            if m["id"] in seen:
                continue
            seen.add(m["id"])
            u = m["usage"]
            nums = {k: int(u.get(src) or 0) for k, src in TOKEN_KEYS}
            if not any(nums.values()):
                continue  # エラーの通知など、API を呼んでいない行
            acc = models.setdefault(m.get("model") or "?", {"calls": 0, **{k: 0 for k, _ in TOKEN_KEYS}})
            acc["calls"] += 1
            for k, v in nums.items():
                acc[k] += v
        marks[name] = [end, last]
        if not models:
            continue
        if name == "main":
            tokens["main"] = models
        else:
            tokens["subagents"].append({"agent_id": name[len("agent-"):], **_meta(path), "models": models})
    return tokens, marks


def _last_marks(session):
    """同じ会話で最後に書いた行の marks（直近2日のファイルから探す）。無ければ None"""
    if not session:
        return None
    for path in sorted(folder().glob("*.jsonl"))[-2:][::-1]:
        for ln in reversed(path.read_text(encoding="utf-8").splitlines()):
            if session not in ln or '"marks"' not in ln:
                continue
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if r.get("session") == session and not r.get("agent_id") and r.get("marks") is not None:
                return r["marks"]
    return None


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
        if event in ("entry", "check") and not row["agent_id"] and row["tool"] == "claude-code" and row["transcript"]:
            try:
                prev = _last_marks(row["session"])
                row["tokens"], row["marks"] = usage_since(row["transcript"], prev)
            except Exception:
                row["tokens_error"] = traceback.format_exc()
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
    """deliver.read_mark の結果を、ログに書く形にする"""
    if not m:
        return None
    return {"flow": m[0], "steps": sorted(m[1]), "end": m[2]}

