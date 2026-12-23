"""エージェントの道具（Claude Code・GitHub Copilot）ごとに違う、hook の入出力と会話の記録の形を吸収する部分。
give_entry.py・give_knowledge.py・deliver.py・check_response.py が使う。どちらの道具でも、hooks/hooks.json は同じものを読む。

- hook がエージェントに文を渡すとき：Claude Code は hookSpecificOutput の中の additionalContext を、Copilot は一番上の
  additionalContext を読み、どちらも相手の形は読み飛ばす。そのため両方を1つの JSON に入れて出す
- 開いたファイル：Claude Code は tool_input.file_path、Copilot は tool_input.path に入る
- 会話の記録の場所：Claude Code はどの hook にも transcript_path を渡す。Copilot は Stop の hook にだけ渡し、
  道具の後の hook には session_id だけを渡す。記録は ~/.copilot/session-state/<session_id>/events.jsonl にある
- 会話が要約された直後の hook：Claude Code は SessionStart（source が compact）を動かす。Copilot にあるのは要約の直前の知らせ
  （PreCompact）だけで、文を渡せない。そのため Copilot では、全文を渡したことを会話ごとの控え（given_note）に残し、要約の直前に
  控えを消して、次の発言で全文を入れ直す
- 会話の記録：Claude Code は各行が発言か道具の結果（type が user・assistant）、Copilot は各行が出来事
  （type が user.message・assistant.message・tool.execution_complete・hook.end など）。どちらも events() で
  同じ並びに直す
"""
import json
import os
import pathlib
import re
import time

# ファイルを読む道具と、書き換える道具の名前（Claude Code と Copilot）
READ_TOOLS = {"Read", "view"}
WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "edit", "create", "str_replace_editor", "apply_patch"}
PATCH_FILE = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", re.M)  # apply_patch の差分に書かれた、書き換えるファイル


def context_output(event, text):
    """hook がエージェントに text を渡すときに、標準出力に出す JSON"""
    return json.dumps({"additionalContext": text,
                       "hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}, ensure_ascii=False)


def is_claude_code(data):
    """hook の入力が Claude Code のものか。会話の記録が、Claude Code の設定のフォルダの projects/ にあるかで見る
    （Copilot は、発言のときと会話の始まりの hook に、会話の記録のパスを渡さない）。見分けられなければ False"""
    path = str(data.get("transcript_path") or "").replace("\\", "/")
    base = (os.environ.get("CLAUDE_CONFIG_DIR") or "").replace("\\", "/").rstrip("/")
    return "/.claude/projects/" in path or bool(base) and path.startswith(base + "/projects/")


def given_note(data):
    """依頼の判定の全文を、この会話に渡したことを示す控えのファイル。一時フォルダに置く（消えても、次の発言で全文が入るだけで済む）。
    会話の番号が分からなければ None。サブエージェントの会話は、親とは別に数える"""
    sid = data.get("session_id")
    if not sid:
        return None
    import tempfile
    name = re.sub(r"[^\w-]", "_", "-".join(["entry", str(sid), *([str(data["agent_id"])] if data.get("agent_id") else [])]))
    return pathlib.Path(tempfile.gettempdir()) / "dev-management-hooks" / f"{name}.txt"


def opened_file(data):
    """ファイルを読む道具の後の hook の入力から、開いたファイルのパス"""
    inp = data.get("tool_input") or {}
    return str(inp.get("file_path") or inp.get("path") or "")


def transcript_of(data):
    """hook の入力から、会話の記録のファイルのパス。分からなければ None"""
    if data.get("transcript_path"):
        return data["transcript_path"]
    sid = data.get("session_id")
    path = pathlib.Path.home() / ".copilot" / "session-state" / str(sid) / "events.jsonl"
    return str(path) if sid and path.is_file() else None


def agent_reads(data, record=None):
    """Claude Code のサブエージェントの中の hook のための、そのサブエージェントが開いたファイルの控え。
    サブエージェントの中の hook には親の会話の記録のパスしか渡らず、サブエージェント自身の記録は後からまとめて書かれるので、
    hook が動く時点の記録からは、サブエージェントが開いたファイルが読めない。そこで、ファイルを読んだ後の hook が開いたファイルを
    一時フォルダの控えに書き足し、それを読む。サブエージェントでなければ None。record を与えたら、読んだ後に書き足す"""
    if not data.get("agent_id"):
        return None
    import tempfile
    path = pathlib.Path(tempfile.gettempdir()) / "dev-management-hooks" / f"{data.get('session_id')}-{data['agent_id']}.txt"
    seen = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    if record:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(record + "\n")
    return seen


def session_reads(transcript):
    """会話の記録から、会話の全体で、ファイルを読む道具で開いたファイル（失敗した呼び出しを除く）"""
    calls, failed = [], set()
    for e in events(transcript):
        if e[0] == "call" and e[2] == "reads":
            calls.append((e[1], e[3]))
        elif e[0] == "result" and e[2]:
            failed.add(e[1])
    return [path for cid, path in calls if cid not in failed]


def current_reads(transcript):
    """会話の記録から、今の応答（最後のユーザーの発言の後。Stop の hook が止めた後の続きも含む）で、ファイルを読む道具で
    開いたファイルを、呼んだ順に並べたもの。失敗した呼び出しは除く。結果がまだ記録に無い呼び出し（同時に呼んだ道具）は含める"""
    calls, failed = [], set()
    for e in events(transcript):
        if e[0] == "prompt":
            calls, failed = [], set()
        elif e[0] == "call" and e[2] == "reads":
            calls.append((e[1], e[3]))
        elif e[0] == "result" and e[2]:
            failed.add(e[1])
    return [path for cid, path in calls if cid not in failed]


def _files(name, args):
    """道具の呼び出しから、("reads" か "writes", ファイル) の一覧。ファイルを読む・書き換える道具でなければ空"""
    if isinstance(args, str):  # Copilot の apply_patch は、差分の文字列をそのまま引数にする
        args = {"patch": args}
    args = args if isinstance(args, dict) else {}
    if name in READ_TOOLS:
        return [("reads", str(args.get("file_path") or args.get("path") or ""))]
    if name not in WRITE_TOOLS:
        return []
    path = args.get("file_path") or args.get("notebook_path") or args.get("path")
    if path:
        return [("writes", str(path))]
    return [("writes", p.strip()) for v in args.values() if isinstance(v, str) for p in PATCH_FILE.findall(v)]


def _created(content):
    """Claude Code の道具の結果が、新しいファイルを作ったことを示すか（Write の「File created successfully」）"""
    if isinstance(content, list):
        content = " ".join(x.get("text", "") for x in content if isinstance(x, dict))
    return isinstance(content, str) and content.lstrip().startswith("File created successfully")


def events(transcript):
    """会話の記録を、次の出来事の並びに直す。
    ("prompt",)：ユーザーの発言
    ("feedback",)：Stop の hook が止めたときに入る文（同じ応答の続き）
    ("text", 文)：エージェントの文
    ("call", 道具の呼び出しの id, "reads" か "writes", ファイル)：ファイルを読む・書き換える道具の呼び出し
    ("result", 道具の呼び出しの id, 失敗したか, 新しいファイルを作ったか)：道具の結果。新しいファイルを作ったかは、
      Claude Code の Write の結果の文（File created successfully）と、Copilot の create の道具で見分ける
    """
    blocked = False  # Copilot：Stop の hook が止めた直後か（止めた理由が、次の user.message として入る）
    created = set()  # Copilot：新しいファイルを作る道具（create）の呼び出しの id
    for ln in open(transcript, encoding="utf-8"):
        try:
            d = json.loads(ln)
        except ValueError:
            continue
        t = d.get("type", "")
        if "." in t:  # Copilot
            data = d.get("data") or {}
            if t == "hook.end" and data.get("hookType") == "agentStop":
                blocked = (data.get("output") or {}).get("decision") == "block"
            elif t == "user.message":
                yield ("feedback",) if blocked else ("prompt",)
                blocked = False
            elif t == "assistant.message":
                if data.get("content"):
                    yield ("text", data["content"])
                for r in data.get("toolRequests") or []:
                    if r.get("name") == "create":
                        created.add(r.get("toolCallId"))
                    for kind, path in _files(r.get("name"), r.get("arguments")):
                        yield ("call", r.get("toolCallId"), kind, path)
            elif t == "tool.execution_complete":
                cid = data.get("toolCallId")
                yield ("result", cid, not data.get("success"), cid in created)
            continue
        c = d.get("message", {}).get("content")  # Claude Code
        if t == "user":
            if isinstance(c, str) and c.startswith("Stop hook feedback"):
                yield ("feedback",)
            elif isinstance(c, list) and any(x.get("type") == "tool_result" for x in c):
                for x in c:
                    if x.get("type") == "tool_result":
                        yield ("result", x.get("tool_use_id"), bool(x.get("is_error")), _created(x.get("content")))
            elif not d.get("isMeta") and (isinstance(c, str) or (isinstance(c, list) and any(x.get("type") == "text" for x in c))):
                yield ("prompt",)
        elif t == "assistant" and isinstance(c, list):
            for x in c:
                if x.get("type") == "text":
                    yield ("text", x.get("text", ""))
                if x.get("type") == "tool_use":
                    for kind, path in _files(x.get("name"), x.get("input")):
                        yield ("call", x.get("id"), kind, path)


def wait_written(transcript, limit=5.0):
    """Copilot は、最後の応答の文を会話の記録に書き終える前に Stop の hook を動かすことがある。最後の発言の後に、
    道具を呼ばない文（応答を終える文）が書かれるまで待つ（最大 limit 秒）。Claude Code の記録では待たない
    （Claude Code は最後の文を last_assistant_message で渡す）"""
    end = time.time() + limit
    while True:
        done, copilot = False, False
        for ln in open(transcript, encoding="utf-8"):
            try:
                d = json.loads(ln)
            except ValueError:
                continue
            t = d.get("type", "")
            copilot = copilot or "." in t
            if t == "user.message":
                done = False
            elif t == "assistant.message":
                data = d.get("data") or {}
                done = bool(data.get("content")) and not data.get("toolRequests")
        if done or not copilot or time.time() >= end:
            return
        time.sleep(0.1)

