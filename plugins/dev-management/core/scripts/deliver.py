"""回答を書く直前に、この応答で行うはずの工程を行ったかを調べ、エージェントに知らせる文を作る。

工程「渡す」（core/steps/deliver.md）のファイルを開いた直後に、give_knowledge.py が使う。回答は書いた時点で画面に出て取り消せないので、
抜けを見つけるのは、書いた後ではなく、書く前にする。

調べる手がかりは、この応答でファイルを読む道具で開いた core/ のファイル、書き換えたファイル、前の応答の工程表の印である。
工程ごとの決まりはこのスクリプトに書かず、工程表のファイルの表と「応答の区切り」、工程のファイルの表を読んで決める。

- 工程表の中の応答：始まる工程（前の応答の続きなら、印の最後の工程）から、開いた工程のファイルをいちばんよく説明する道を、
  「応答の区切り」の1つの応答に収まる範囲で選ぶ。その道の途中で、ファイルを開いていない工程が、抜けている工程である
- 工程表の外の応答：説明を含む回答を書くための工程（書く／チャット、点検する）のファイルを開いたかを見る

抜けがあれば、行う工程と、「前提の工程」から決まるやり直す工程を書く。無ければ、工程表の印と、回答に入れる見出しを書く。
"""
import re

from harness import events
from parts import cell, core_path, load_flows, next_steps, required, traces

DELIVER = "steps/deliver.md"
CHAT = ("steps/write/chat.md", "steps/check.md")  # 工程表の外で、説明を含むチャットの回答を書くときに行う工程
MARK = re.compile(r"[［\[](?:工程表|流れ)[：:](?P<flow>[^｜|］\]]+)[｜|](?:工程|段)[：:](?P<steps>[0-9,，、\s]+)(?P<end>[｜|]\s*終わり\s*)?[］\]]")  # 半角の括弧も受ける。版 1.1.0 までの「流れ」「段」の印も受ける
SCRATCH = ("/tmp/", "/private/tmp/", "/var/folders/", "/scratchpad/")  # 作業用の一時フォルダ


def read_mark(text):
    """最後に出てくる工程表の印（工程表の名前, 工程の番号の集合, 工程表が終わったか）。無ければ None"""
    found = list(MARK.finditer(text or ""))
    if not found:
        return None
    m = found[-1]
    nums = {int(x) for x in re.split(r"[,，、\s]+", m.group("steps")) if x.strip().isdigit()}
    return m.group("flow").strip(), nums, bool(m.group("end"))


def doc_writes(writes):
    """書き換えたファイルのうち、文書のファイル（~/dev-management-private/ と作業用の一時フォルダの外）"""
    return [w for w in writes if w and "/dev-management-private/" not in w.replace("\\", "/")
            and not any(s in w.replace("\\", "/") for s in SCRATCH)]


def responses(transcript):
    """ユーザーの発言ごとの応答の一覧。応答は dict で、text（最後に道具を使った後の文）、reads（読んだファイル）、
    writes（書き換えたファイル）、creates（新しく作ったファイル）、pending（結果がまだ記録に無い呼び出しの、読む・書き換えるファイル。同時に呼んだ道具）"""
    out, pending = [], {}
    for e in events(transcript):
        if e[0] == "prompt":
            out.append({"text": [], "reads": [], "writes": [], "creates": [], "pending": []})
            pending = {}
            continue
        if not out:
            continue
        r = out[-1]
        if e[0] == "text":
            r["text"].append(e[1])
        elif e[0] == "call":
            pending.setdefault(e[1], []).append((e[2], e[3]))
            r["pending"] = [p for calls in pending.values() for _, p in calls]
        elif e[0] == "result":
            r["text"] = []  # 道具を使った後の文だけを、最後の文として残す
            # 読んだ・書き換えたとするのは、道具が失敗しなかったときだけ（許可が無くて断られた書き換えなど）
            for kind, path in pending.pop(e[1], []):
                if not e[2]:
                    r["creates" if kind == "writes" and len(e) > 3 and e[3] else kind].append(path)
            r["pending"] = [p for calls in pending.values() for _, p in calls]
    for r in out:
        r["text"] = "\n".join(r["text"])
    return out


def last_mark(earlier):
    """前の応答の印。文の無い応答（会話の圧縮やコマンドの記録など）は飛ばして、文のあるいちばん近い応答を見る"""
    for r in reversed(earlier):
        if r["text"].strip():
            return read_mark(r["text"])
    return None


def current_flow(flows, prev, opened, edited=()):
    """この応答が、どの工程表の中にあるか。(Flow か None, 前の応答の続きなら前の印の最後の工程か None)。
    ほかの工程表の中から使う工程表（スライドを作る）は、元の工程表の方を返す。
    同じ応答でそのファイルを書き換えていれば、工程表を直す作業で、工程表に入ったのではない"""
    ongoing = flows.get(prev[0]) if prev and not prev[2] else None
    by_path = {core_path(f.file): f for f in flows.values()}
    entered = [by_path[q] for q in opened if q in by_path and q not in edited]
    inner = {p for f in entered + ([ongoing] if ongoing else []) for p in f.subflows()}
    entered = [f for f in entered if core_path(f.file) not in inner] or ([] if ongoing else entered)
    flow = entered[-1] if entered else ongoing
    return flow, (max(prev[1]) if flow and flow is ongoing and prev[1] else None)


def best_path(flow, last, opened):
    """開いた工程のファイルをいちばんよく説明する、工程の番号の並び。
    選ぶ順は、説明できないファイルが少ない、開いていない工程が少ない、短い。
    途中で使う工程表（スライドを作る）の工程のファイルは、その工程表を使う工程か出口を通る道だけが説明できる"""
    inner = {p: {q for g in load_flows().values() if core_path(g.file) == p for paths in g.files.values() for q in paths}
             for p in flow.subflows() if p in opened}
    seen = {q for paths in [*flow.files.values(), *inner.values()] for q in paths if q in opened}
    edges = {n: [(t, sub) for _, t, sub in flow.edges(n)] for n in flow.names}
    starts = flow.starts if last is None else {last} | {t for t, _ in edges.get(last, [])}
    rows = flow.responses or [set(flow.names)]
    best = None

    def used(path):
        """道が使う、途中の工程表の工程のファイル"""
        subs = {p for m in path for p in flow.inner[m]}
        route = ([last] if last is not None and path[0] != last else []) + path  # 前の応答の最後の工程から、出口を通って始めた道も含める
        for a, b in zip(route, route[1:]):
            subs |= {sub for t, sub in edges.get(a, []) if t == b and sub}
        return {q for p in subs for q in inner.get(p, ())}

    def walk(path, row, cost):
        nonlocal best
        n = path[-1]
        cost += not flow.opened(n, opened)
        told = {q for m in path for q in flow.files[m]}
        score = (len(seen - told - used(path)), cost, len(path), path)
        if best is None or score < best:
            best = score
        for to, sub in edges[n]:
            if to in row and to not in path:
                # 別の工程表を通る出口は、その工程表のファイルを開いていなければ選ばない
                walk(path + [to], row, cost + (100 if sub and sub not in opened else 0))

    for row in rows:
        for s in sorted(starts & row):
            walk([s], row, 0)
    return best[3] if best else []


def redo_text(flow, todo, done):
    """これから行う工程 todo と、その出したものが変わったときにやり直す工程（todo を前提にする、すでに行った工程）を書いた文"""
    pairs = [(p, sorted(q for q in done - todo if p in flow.needs.get(q, set()))) for p in sorted(todo)]
    pairs = [(p, qs) for p, qs in pairs if qs]
    if not pairs:
        return "ほかの工程は、やり直さない（すでに行った工程に、これらを前提にするものが無い）。"
    return ("行った工程の出したものが変わったら、それを前提にする工程もやり直す（工程表の表の「前提の工程」）："
            + "、".join(f"工程{p} が変わったら工程{'・'.join(map(str, qs))}" for p, qs in pairs) + "。")


def _again(lines):
    return ("工程に抜けがある。まだ回答を書かない。次のことを行ってから、core/" + DELIVER + " を開き直す。\n"
            + "\n".join(f"- {x}" for x in lines)
            + "\nこのファイルと同時に開いたファイルは、まだ数えられていないことがある。上のファイルをすでに開いているなら、その工程を行ってから、"
              "このファイルだけを開き直す。")


READY = "回答を1回だけ書いて、応答を終える。この後に道具は使わない。"


def _knowledge_left(path, given):
    return [q for q in required(path) if q not in given]


def compose_deliver(opened, given, writes=(), prev=None, edited=()):
    """「渡す」のファイルを開いたときに渡す文と、試用のログに書く内訳。
    opened は、この応答で開いた core/ のファイル。given は、それに hook が中身を渡したファイルを加えたもの。
    writes は、この応答で書き換えたファイル（分からなければ None）。prev は前の応答の印"""
    flows = load_flows()
    flow, last = current_flow(flows, prev, opened, edited)
    if flow is None:
        lines = [f"core/{q} を開いて、書いてあるとおりに行う" for q in CHAT if q not in opened]
        lines += [f"core/{k} は、hook では渡していない。開いて読む" for q in CHAT if q in opened for k in _knowledge_left(q, given)]
        if lines:
            return _again(lines), {"flow": None, "missing": [q for q in CHAT if q not in opened], "ready": False}
        return "この応答で行う工程に、抜けは無い。" + READY, {"flow": None, "missing": [], "ready": True}

    file = core_path(flow.file)
    if file not in opened and not any(q in opened for paths in flow.files.values() for q in paths):
        return (_again([f"前の応答は、工程表「{flow.name}」の工程{last}（{flow.names[last]}）で、ユーザーの返事を待っていた。"
                        f"core/{file} を開き、返事に合う出口から続ける（依頼の判定の問い0）"]),
                {"flow": flow.name, "missing": [file], "ready": False})

    path = best_path(flow, last, opened)
    lines, notes, todo = [], [], set()
    for a, b in zip(path, path[1:]):
        for _, to, sub in flow.edges(a):
            if to == b and sub and sub not in opened and not any(t == b and not s for _, t, s in flow.edges(a)):
                lines.append(f"工程{a} の出口が指す工程表 core/{sub} を開いて行う")
    for n in path:
        if flow.opened(n, opened):
            continue
        todo.add(n)
        where = "・".join(f"core/{q}" for q in flow.files[n] or flow.inner[n])
        pick = "のうち、直す対象の種類のもの" if len(flow.files[n]) > 1 else ""
        lines.append(f"工程{n}（{flow.names[n]}）：{where} {pick}を開いて、書いてあるとおりに行う")
    told = set()
    for n in path:
        for q in flow.files[n]:
            left = [k for k in _knowledge_left(q, given) if k not in told] if q in opened else []
            if left:
                told.update(left)
                lines.append(f"工程{n} で読むファイル {'、'.join(f'core/{k}' for k in left)} は、hook では渡していない。開いて読む")
        # 書き換えだけが跡になる工程で、ファイルを編集する道具の書き換えが見当たらない
        kinds = [{k for k, _, _ in alt} for q in flow.files[n] if q in opened for alt in traces(q)]
        if n not in todo and writes is not None and kinds and all(k == {"write"} for k in kinds) and not doc_writes(writes):
            notes.append(f"- 工程{n}（{flow.names[n]}）で書き換えるはずの文書のファイルに、ファイルを編集する道具での書き換えが見つからない。"
                         "まだ書き換えていなければ、書き換えてから、このファイルを開き直す")
    info = {"flow": flow.name, "path": path, "missing": sorted(todo), "ready": not lines, "unfinished": unfinished(flow, path)}
    aside = "".join("\n" + x for x in notes) + f"\n\n工程表「{flow.name}」のファイルを、調べるために開いただけで、工程表に入っていないなら、ここに書いた工程と印は要らない。"
    if lines:
        if todo:
            lines.append(redo_text(flow, todo, set(path)))
        return _again(lines) + aside, info
    return ready_text(flow, path, opened) + aside, info


def unfinished(flow, path):
    """道の最後の工程が、「応答の区切り」のどの応答の終わりでもなく、工程表の終わりでもないか"""
    rows = [r for r in flow.responses if set(path) <= r]
    return bool(rows) and path[-1] not in {max(r) for r in rows} and not any(t.startswith("終わり") for _, _, t in next_steps(flow, path[-1]))


def ready_text(flow, path, opened):
    """抜けが無いときの文：続きの工程があるか、工程表の印、回答に入れる見出し"""
    mine = [n for n in path if n not in flow.others or any(q in opened for q in flow.files[n])]  # サブエージェントが行った工程は、印に書かない
    n = path[-1]
    rows = [r for r in flow.responses if set(path) <= r]
    onward = sorted({to for _, to, _ in flow.edges(n) if to not in path and any(to in r for r in rows)})
    names = "・".join(f"工程{m}（{flow.names[m]}）" for m in onward)
    did = f"開いたファイルから見ると、この応答で行った工程は、工程表「{flow.name}」の工程{'・'.join(map(str, mine))} である。"
    if unfinished(flow, path):
        out = [did + f"工程表では、この応答の中で、返事を待たずに、{names} {'のどれか' if len(onward) > 1 else ''}へ続ける。"
               f"まだ行っていないので、回答を書かずに行い、core/{DELIVER} を開き直す。"
               f"工程{n} でユーザーの返事を待つと決まっているとき（工程表の「応答の区切り」の「終わり方」）だけ、このまま回答を1回だけ書いて、応答を終える"]
    else:
        out = [did + "抜けは無い。" + READY]
        if onward:
            out.append(f"- 返事を待つところでなければ、{names} も、回答を書く前に行い、このファイルを開き直す")
    mark = f"［工程表：{flow.name}｜工程：{','.join(map(str, mine))}"
    exits = next_steps(flow, n)
    ends = [label for label, to, target in exits if to is None and target.startswith("終わり")]
    if ends and len(ends) == len(exits):
        out.append(f"- 最後の行に、工程表の印を付ける：{mark}｜終わり］")
    elif ends:
        out.append(f"- 最後の行に、工程表の印を付ける。返事を待つなら {mark}］、出口が {'・'.join(ends)} なら {mark}｜終わり］")
    else:
        out.append(f"- 最後の行に、工程表の印を付ける：{mark}］")
    for m in mine:
        for q in flow.files[m]:
            need = cell(q, "行った跡") or ""
            if "見出し" in need:
                out.append(f"- 工程{m}（{flow.names[m]}）の見出しを、次の名前のまま入れる：{need}")
    return "\n".join(out)
