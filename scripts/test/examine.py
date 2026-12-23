#!/usr/bin/env python3
"""プラグインのフォルダ1つを調べ、見つけたことを JSON で出す。run.py が使う。

使い方：python3 -B scripts/test/examine.py <plugins/dev-management のフォルダ>

工程表・工程の読み取りと、渡す文の組み立ては、調べるフォルダの中の core/scripts/ をそのまま使う。hook が実際にすることを調べるため。
工程表の順番や、文書の文面は決め打ちで調べない。試運転中の工程表は、何度も変わるためである。工程表を足したら、足したものも自動で対象になる。

出すもの
- broken：壊れている所（文の一覧）
- over：hook で渡しきれないもの。key は、known.txt の行と突き合わせる名前
- near：渡す量が上限に近い工程（文の一覧）
- unused：どの工程も使わないノウハウ
- deps：core/ のファイル → それを読む工程（steps）、その工程がある工程表（flows）、その工程表を中で使う工程表（outer）
- flows：工程表の名前の一覧
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

PLUGIN = pathlib.Path(sys.argv[1]).resolve()
CORE = PLUGIN / "core"
sys.path.insert(0, str(CORE / "scripts"))
import deliver  # noqa: E402
import give_knowledge as gk  # noqa: E402
from parts import cell, core_path, load_flows, next_steps, positions, required, successors, traces  # noqa: E402

HOOK_LIMIT = 10000  # Claude Code が hook の文をそのまま会話に入れる上限の字数。超えるとファイルに逃がし、先頭だけを見せる
NEAR = 200  # 残りがこの字数より少なければ、上限に近いと知らせる
LINK = re.compile(r"`((?:core/)?(?:steps|flows|knowledge|templates|scripts|slide)/[^`<>{}\s*…]+\.\w+)`")

broken, over, near = [], [], []
flows = load_flows()
steps = [p.relative_to(CORE).as_posix() for p in sorted((CORE / "steps").rglob("*.md")) if p.name != "FAMILY.md"]
knowledge = [p.relative_to(CORE).as_posix() for p in sorted((CORE / "knowledge").glob("*.md"))]


def read(path):
    return path.read_text(encoding="utf-8")


def check_links():
    """文書が指しているファイルがあるか"""
    docs = [f for f in sorted(CORE.rglob("*.md")) if "templates" not in f.relative_to(CORE).parts]
    docs += sorted((PLUGIN / "agents").glob("*.md")) + sorted((PLUGIN / "skills").rglob("*.md"))
    for f in docs:
        for token in sorted(set(LINK.findall(read(f)))):
            if not (CORE / token.removeprefix("core/")).exists() and not (f.parent / token).exists():
                broken.append(f"{f.relative_to(PLUGIN).as_posix()} が指す {token} が無い")


def check_entrance():
    """依頼の判定から、どの工程表にも入れるか。工程は、工程表か、ほかの文書のどれかから指されているか"""
    entry = read(CORE / "ENTRY.md")
    for file in sorted((CORE / "flows").glob("*.md")):
        path = file.relative_to(CORE).as_posix()
        if not any(core_path(f.file.as_posix()) == path for f in flows.values()):
            broken.append(f"{path} を、工程表として読み取れない（1行目は「# 工程表：名前」の形にする）")
        elif f"`{path}`" not in entry:
            broken.append(f"依頼の判定（ENTRY.md）に {path} が無いので、この工程表に入れない")
    told = "\n".join(read(f) for f in [CORE / "ENTRY.md", *(CORE / "flows").glob("*.md"), *(CORE / "steps").rglob("*.md")])
    for s in steps:
        if f"`{s}`" not in told:
            broken.append(f"{s} は、依頼の判定・工程表・ほかの工程のどれからも指されていない")


def check_flow(flow):
    """工程表の表がつながっているか"""
    reach = set(flow.starts)
    while True:
        new = {t for n in reach for t in successors(flow, n)} - reach
        if not new:
            break
        reach |= new
    if not flow.names:
        broken.append(f"工程表「{flow.name}」の工程の表を読み取れない")
    for n, name in flow.names.items():
        where = f"工程表「{flow.name}」の工程{n}（{name}）"
        if not next_steps(flow, n):
            broken.append(f"{where} の「出口 → 次」を読み取れない")
        for label, to, _ in flow.edges(n):
            if to not in flow.names:
                broken.append(f"{where} の出口 {label} の行き先、工程{to} が無い")
        if n not in reach:
            broken.append(f"{where} に、始まる工程からたどり着けない")
        if flow.responses and not any(n in r for r in flow.responses):
            broken.append(f"{where} が「応答の区切り」の表に無い")
        for q in flow.files[n]:
            if not (CORE / q).is_file():
                broken.append(f"{where} のファイル {q} が無い")


def check_traces():
    for s in steps:
        for kind, _, text in (item for alt in traces(s) for item in alt):
            if kind == "?":
                broken.append(f"{s} の「行った跡」を、hook が読み取れない：{text}")


def routes(flow):
    """1つの応答で通りうる道。「応答の区切り」の行ごとに、始めの工程から出口をたどる"""
    out = []

    def walk(path, row):
        onward = [t for t in sorted(successors(flow, path[-1])) if t in row and t not in path]
        if not onward and path not in out:
            out.append(path)
        for t in onward:
            walk(path + [t], row)

    for row in flow.responses:
        first = min(row, default=None)
        if first in flow.names:
            walk([first], row)
    return out


def opened_on(flow, path, kind, skip=None):
    """道の工程を行ったときに開くファイル。kind は、種類で分かれる工程で何番目の種類を選ぶか"""
    out = [core_path(flow.file.as_posix())]
    for i, n in enumerate(path):
        out += [sub for _, to, sub in flow.edges(n) if sub and path[i + 1:i + 2] == [to]]
        if n == skip or n in flow.others:
            continue
        out += flow.files[n][min(kind, len(flow.files[n]) - 1):][:1] + flow.inner[n]
    return list(dict.fromkeys(out))


def check_deliver(flow):
    """工程「渡す」の確かめ。全部の工程を開けば抜け無しになり、途中の1つを開かなければ気づくか"""
    for path in routes(flow):
        prev = None
        if path[0] not in flow.starts:
            before = [n for n in flow.names if path[0] in successors(flow, n)]
            if not before:
                continue  # たどり着けない工程。check_flow が知らせる
            prev = (flow.name, {before[0]}, False)

        def ask(files):
            given = set(files) | {k for q in files if q.startswith("steps/") for k in required(q)}  # 渡しきれない分は check_amount が見る
            info = deliver.compose_deliver(files, given, ["/work/doc.md"], prev)[1]
            return info["ready"], info["ready"] and not info.get("unfinished")

        said = f"工程表「{flow.name}」を工程{'→'.join(map(str, path))} と進んだとき"
        for kind in range(max((len(flow.files[n]) for n in path), default=1) or 1):
            if not ask(opened_on(flow, path, kind))[0]:
                broken.append(f"{said}、全部の工程を開いても、「渡す」が抜けがあると言う")
        for i, n in enumerate(path[1:-1], 1):
            same = any(set(flow.files[n]) & set(flow.files[m]) for m in path if m != n)
            optional = path[i + 1] in successors(flow, path[i - 1])  # 飛ばしてよい工程（見直しが要るときだけの工程など）
            if n in flow.others or not flow.files[n] or same or optional:
                continue
            if ask(opened_on(flow, path, 0, skip=n))[1]:
                broken.append(f"{said}、工程{n}（{flow.names[n]}）を開かなくても、「渡す」が気づかない")


def check_amount():
    """渡すノウハウが、1回の上限に収まるか"""
    def add(key, text):
        if key not in [o["key"] for o in over]:
            over.append({"key": key, "text": text})

    for s in steps:
        if s == deliver.DELIVER:
            continue
        whole = len(gk.compose(s, []))
        if whole > HOOK_LIMIT:
            add(f"{s}|whole", f"{s}：hook の文が {whole:,}字で、Claude Code の上限 {HOOK_LIMIT:,}字を超える")
        if gk.gives_checks(s):
            continue
        size = sum(len(gk.split_checks(read(CORE / q))[0]) for q in required(s)[1:])
        if cell(s, "書く前に渡す点検の項目"):
            size += sum(len(body) for _, body in gk._check_items(gk.check_targets(s)))
        rest = gk.compose_knowledge(s)[3]
        for q in rest:
            add(f"{s}|{q}", f"{s}：{q} が入りきらない（全部で {size:,}字、上限 {gk.LIMIT:,}字）")
        if not rest and gk.LIMIT - size < NEAR:
            near.append(f"{s}：残り {gk.LIMIT - size}字（{size:,}字／上限 {gk.LIMIT:,}字）")
    for flow in flows.values():
        for path in routes(flow):
            files = opened_on(flow, path, 0)
            for i, q in enumerate(files):
                if q.startswith("steps/") and gk.gives_checks(q):
                    for k in gk.compose_checks(q, files[:i])[3]:
                        add(f"{flow.name}|{q}|{k}", f"工程表「{flow.name}」の {q}：{k} が入りきらない")


def check_hooks():
    """hook を、Claude Code と Copilot の入力の形で動かし、読める形の文が出るか。手元のログや設定に触らないよう、空の仮のホームで動かす"""
    conf = json.loads(read(PLUGIN / "hooks" / "hooks.json"))
    for name in sorted(set(re.findall(r"hooks/[\w.-]+\.sh", json.dumps(conf)))):
        if not (PLUGIN / name).is_file():
            broken.append(f"hooks.json が指す {name} が無い")
    sample = next((s for s in steps if s != deliver.DELIVER and gk.compose_knowledge(s)[2]), None)
    calls = [("check.sh", "応答の確かめ", {"last_assistant_message": "テスト"}, False)]
    if sample:
        path = (CORE / sample).as_posix()
        calls += [("knowledge.sh", "ノウハウを渡す（Claude Code）", {"tool_name": "Read", "tool_input": {"file_path": path}}, True),
                  ("knowledge.sh", "ノウハウを渡す（Copilot）", {"tool_name": "view", "tool_input": {"path": path}}, True)]
    with tempfile.TemporaryDirectory() as home:
        env = {**os.environ, "HOME": home, "USERPROFILE": home, "CLAUDE_PLUGIN_ROOT": PLUGIN.as_posix(),
               "DEV_MANAGEMENT_TRIAL_LOG": os.path.join(home, "log"), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
        for file, name, data, speaks in calls:
            if not (PLUGIN / "hooks" / file).is_file():
                continue
            r = subprocess.run(["sh", (PLUGIN / "hooks" / file).as_posix()], input=json.dumps({"session_id": "test", "cwd": home, **data}),
                               capture_output=True, text=True, encoding="utf-8", env=env, cwd=home, timeout=60)
            if r.returncode:
                broken.append(f"hook「{name}」（{file}）が失敗した：{r.stderr.strip()[-300:]}")
                continue
            if not speaks:
                continue
            try:
                out = json.loads(r.stdout)
                text = out["additionalContext"]
                same = out["hookSpecificOutput"]["additionalContext"] == text
            except (ValueError, KeyError, TypeError):
                broken.append(f"hook「{name}」（{file}）の出力を、エージェントが読める JSON として読めない")
                continue
            if not text.strip() or not same or "{{ROOT}}" in text:
                broken.append(f"hook「{name}」（{file}）の文が空か、置き換え残しがある")
        check_entry(conf, home, env)


def check_entry(conf, home, env):
    """依頼の判定の全文と合図が、道具と時機ごとに正しく入るか。hooks.json に書かれた命令を、そのとおりに動かす。
    Claude Code で全文が入らない時機があると、要約の後の会話が合図だけになり、判定が抜ける。Copilot では、
    最初の発言と、要約の後の最初の発言に全文が入り、ほかの発言には合図が入る。cases は上から順に動かし、控えが次の発言に効くことも見る"""
    full, cue = (read(CORE / f).replace("{{ROOT}}", str(PLUGIN)) for f in ("ENTRY.md", "ENTRY_CUE.md"))
    title = full.splitlines()[0].lstrip("# ")
    if not cue.startswith(title + "：") or f"「{title}」" not in cue or str(CORE / "ENTRY.md") not in cue:
        broken.append(f"合図（ENTRY_CUE.md）が、依頼の判定の見出し「{title}」と、全文のファイルの場所を指していない")
    claude = {"transcript_path": f"{home}/.claude/projects/p/test.jsonl"}
    cases = [("Claude Code", "SessionStart", s, claude, full) for s in ("startup", "clear", "compact")]
    cases += [("Claude Code", "SessionStart", s, claude, "") for s in ("resume", "fork")]  # 前の会話の記録に、全文が残っている
    cases += [("Claude Code", "UserPromptSubmit", None, claude, cue), ("Claude Code", "PreCompact", None, claude, "")]
    cases += [("Copilot", "SessionStart", s, {}, "") for s in ("startup", "resume", "new")]
    said = "UserPromptSubmit"
    cases += [("Copilot", said, None, {}, full), ("Copilot", said, None, {}, cue), ("Copilot", said, None, {"session_id": "other"}, full),
              ("Copilot", "PreCompact", None, {"transcript_path": f"{home}/.copilot/session-state/test/events.jsonl", "trigger": "auto"}, ""),
              ("Copilot", said, None, {"session_id": "other"}, cue), ("Copilot", said, None, {}, full), ("Copilot", said, None, {}, cue),
              ("Copilot", said, None, {"session_id": None}, full), ("Copilot", said, None, {"session_id": None}, full)]
    env = {**env, "TMPDIR": home, "TEMP": home, "TMP": home, "CLAUDE_PLUGIN_DATA": os.path.join(home, "data")}  # 控えと議事録の状態を、手元に残さない
    names = {full: "全文", cue: "合図", "": "何も入らない"}
    for n, (tool, event, source, extra, want) in enumerate(cases, 1):
        data = {"hook_event_name": event, "session_id": "test", "cwd": home, **extra, **({"source": source} if source else {"prompt": "テスト"})}
        where = f"{tool} の {event}" + (f"（{source}）" if source else "") + f"（{n}番目の確かめ）"
        got = []
        for group in conf["hooks"].get(event, []):
            # Copilot は SessionStart の matcher を見ないので、いつも動くものとして調べる
            if tool == "Claude Code" and source and not re.fullmatch(group.get("matcher") or ".*", source):
                continue
            for hook in group["hooks"]:
                r = subprocess.run(["sh", "-c", hook["command"]], input=json.dumps(data), capture_output=True, text=True,
                                   encoding="utf-8", env=env, cwd=home, timeout=60)
                if r.returncode:
                    broken.append(f"依頼の判定の hook が、{where}で失敗した：{r.stderr.strip()[-300:]}")
                if not r.stdout.strip():
                    continue
                try:
                    out = json.loads(r.stdout)
                    inner = out["hookSpecificOutput"]
                    if inner["additionalContext"] != out["additionalContext"] or inner["hookEventName"] != event:
                        raise ValueError
                    got.append(out["additionalContext"])
                except (ValueError, KeyError, TypeError):
                    broken.append(f"依頼の判定の hook の出力を、{where}で、エージェントが読める JSON として読めない")
        text = "".join(got)
        if want and text.startswith(want + "\n\n") and text[len(want) + 2:].startswith(("# 議事録を残すかを尋ねる", "議事録を残すかについて")):
            text = want  # 後に、議事録を残すかどうかの文（core/scripts/gijiroku.py）が付く。その中身は test_gijiroku.py が調べる
        if text != want:
            broken.append(f"依頼の判定の hook が、{where}で違う文を入れる：{names[want]}のはずが、{names.get(text, f'{len(text):,}字の別の文')}")
    if len(full) > HOOK_LIMIT:
        broken.append(f"依頼の判定の文が {len(full):,}字で、Claude Code の上限 {HOOK_LIMIT:,}字を超える")


def dependencies():
    names = {core_path(f.file.as_posix()): f.name for f in flows.values()}
    users = {name: sorted(f.name for f in flows.values() if path in f.subflows()) for path, name in names.items()}
    needs = {s: required(s) for s in steps}
    out = {}
    for q in [*names, *steps, *knowledge, *(p.relative_to(CORE).as_posix() for p in (CORE / "steps").rglob("FAMILY.md"))]:
        readers = [s for s in steps if q in needs[s] and s != q]
        inside = {names[q]} if q in names else {f.name for s in [*readers, q] for f, _ in positions(s)}
        out[q] = {"steps": readers, "flows": sorted(inside), "outer": sorted({u for n in inside for u in users[n]} - inside)}
    return out


check_links()
check_entrance()
for one in flows.values():
    check_flow(one)
if not broken:  # 表がつながっていないと、道をたどる確かめは意味を持たない
    for one in flows.values():
        check_deliver(one)
check_traces()
deps = {}
try:
    check_amount()
    deps = dependencies()
except Exception:
    if not broken:  # 壊れている所があれば、それが原因なので、そちらだけを知らせる
        raise
check_hooks()
used = {k for s in steps for k in required(s)}
print(json.dumps({"broken": list(dict.fromkeys(broken)), "over": over, "near": near, "unused": [k for k in knowledge if k not in used],
                  "deps": deps, "flows": sorted(flows)}, ensure_ascii=False))
