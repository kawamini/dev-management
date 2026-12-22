#!/usr/bin/env python3
"""dev-management のファイルどうしのつながりを、ブラウザで見る HTML（map.html）にする。

使い方：python3 scripts/map/make_map.py [出力.html]
出力を省くと、このスクリプトと同じフォルダの map.html に書く（Git には入れない）。core/ のファイルを直したら、動かし直す。

つながりは、すべてファイルから読み取る。

箱は、仕事（試行、スライド、論文解説など）ごとの枠に分けて並べる。core/ のフォルダはまだ仕事で分かれていないので、
どのファイルがどの仕事のものかは、下の PLACE に書く（提案の段階の分け方で、ファイルは動かしていない）。工程表・工程・ひな形を足したら
PLACE にも足す。足し忘れたものは「複数の仕事で使うもの」の枠に入り、「確かめた方がよい所」に出る。
ノウハウは PLACE に書かず、使う工程から決める。1つの仕事の工程だけが使うものはその仕事に、2つ以上の仕事で使うものは common に置く。

- 工程表・工程・ノウハウの表の読み取りは、hook と同じ core/scripts/parts.py を使う。画面に出るつながりは、hook が見るものと同じになる
- 箱の並び順と一言の説明は、core/README.md のファイルの一覧から取る
- ひな形・スライドの資料・担当（templates/・slide/・agents/）は、ほかのファイルから指されているものだけを箱にする

つながりの種類（EDGE の kind）
- route：依頼の判定（ENTRY.md）が、工程表か工程を指す。札は問いの番号
- order：工程表が、工程を順に並べる。札は工程の番号。工程「渡す」は表に載らないので、「応答の区切り」の節から取る
- sub：工程表が、中で別の工程表を使う
- use：工程の表の「使うノウハウ」「足すノウハウ」がノウハウを指す
- family：種類のファイルが、系統の共通の部分（FAMILY.md）を指す
- via：系統の共通の部分を通して使うノウハウ
- material：資料・ひな形・担当のファイルを指す
- run：hook とスクリプトの呼び出し
- mention：上のどれでもなく、本文の中でファイルの名前を挙げている
"""
import ast
import datetime
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
PLUGIN = HERE.parent.parent / "plugins" / "dev-management"
CORE = PLUGIN / "core"
sys.dont_write_bytecode = True
sys.path.insert(0, str(CORE / "scripts"))
from parts import cell, load_flows, next_steps, required  # noqa: E402

OUTSIDE = ("hooks/", "agents/", "skills/")  # core/ の外で、箱にするフォルダ。それ以外の箱の id は core/ からのパス
SKILL = "skills/research-explainer-style/SKILL.md"

AREAS = [  # 仕事：フォルダの名前（案）と、枠の見出し。並びは画面の上からの順
    ("answer", "止まった質問に答える"),
    ("paper", "論文解説を作る"),
    ("slide", "スライドを作る"),
    ("trial", "試行を進める"),
    ("conversation", "会話を記録し、振り返る"),
    ("common", "複数の仕事で使うもの"),
]
PLACE = {  # 仕事 → その仕事に置くもの。「/」で終わるものは、そのフォルダの下の全部
    "answer": """flows/answer-stuck-question.md steps/confirm-intent.md steps/choose-answer.md steps/propose-fix.md steps/record.md""",
    "paper": """flows/make-paper.md steps/structure.md steps/paper-design.md steps/write/paper.md steps/write/summary.md
        steps/verify/paper.md""",
    # slide-upkeep.md は、どの工程の表も「使うノウハウ」に挙げていないので、使う工程からは決まらない
    "slide": """flows/make-slide.md steps/slide-outline.md steps/slide-design.md steps/write/slide.md steps/verify/slide.md
        knowledge/slide-upkeep.md slide/""",
    "trial": """flows/start-trial.md flows/plan-trial.md flows/run-step.md flows/finish-trial.md
        steps/read-trials.md steps/decide-purpose.md steps/make-node.md steps/show-progress.md steps/survey.md
        steps/split-steps.md steps/make-plan-page.md steps/step-goal.md steps/agree-step.md steps/write-instructions.md
        steps/ask-implementer.md steps/execute.md steps/close-step.md steps/revise-plan.md steps/record-result.md
        steps/update-index.md steps/review-goal.md steps/write/purpose.md steps/write/step.md steps/write/report.md
        steps/new-project.md steps/revoke.md steps/migrate-trial.md steps/multi-project.md
        templates/node/ templates/project/ templates/private/ templates/workspace/""",
    "conversation": """flows/retrospect.md steps/track-conversation.md steps/write/retrospect.md steps/write/branch-doc.md
        steps/write/report-parts.md templates/discuss/""",
    "common": """steps/check.md steps/deliver.md steps/commit.md steps/delegate.md steps/write/FAMILY.md steps/write/chat.md
        steps/verify/FAMILY.md templates/decision.md""",
}


def area_of(node, edges):
    """箱が入る仕事。PLACE に無いノウハウは、使う工程の仕事から決める。決まらなければ None"""
    for area, text in PLACE.items():
        if any(node == p or (p.endswith("/") and node.startswith(p)) for p in text.split()):
            return area
    if node.startswith("knowledge/"):
        users = {area_of(s, edges) for (s, t), e in edges.all.items() if t == node and e["kind"] in ("use", "via")}
        if users:
            return users.pop() if len(users) == 1 else "common"
    return None


def path_of(node):
    return (PLUGIN if node.startswith(OUTSIDE) else CORE) / node


def read(node):
    return path_of(node).read_text(encoding="utf-8")


def listing(folder, pattern):
    return [p.relative_to(CORE).as_posix() for p in sorted((CORE / folder).glob(pattern))]


def readme_index():
    """core/README.md のファイルの一覧から、ファイル → 一言の説明。並びは一覧の順"""
    out, stack = {}, []
    for ln in read("README.md").splitlines():
        m = re.match(r"([│ ]*[├└]── )(\S+)(?:\s+#\s*(.*))?$", ln)
        if m:
            depth = len(m.group(1)) // 4 - 1
            stack[depth:] = [m.group(2)]
            out["".join(stack)] = m.group(3) or ""
    return out


def title_of(node):
    """最初の見出しから、種類の名前（「工程：」など）を除いたもの。見出しが無ければファイルの名前"""
    if node.endswith("/"):
        return node
    if node.endswith(".md") and not node.startswith(("templates/", "agents/")):
        m = re.search(r"^# (.+)$", read(node), re.M)
        if m:
            return re.sub(r"^(工程表：|工程の系統：|工程：|種類：|ノウハウ：|図の種類：|dev-management の)", "", m.group(1)).strip()
    return pathlib.PurePosixPath(node).name


def describe(node, index):
    """一言の説明。core/README.md の一覧に無い hook は、ファイルの冒頭のコメントの1文目を使う"""
    if node.endswith(".sh"):
        m = re.search(r"^# (.+)$", read(node), re.M)
        return re.sub(r"（core/[^）]*）", "", m.group(1)).split("。")[0] if m else ""
    return index.get(node, "")


def resolve(token, source):
    """本文に書かれたパスが指す箱の id。どのファイルも指していなければ None"""
    token = re.sub(r"^<[^>]*>/", "", token.strip("。、")).removeprefix("core/")
    if "<" in token:  # slide/forms/<形>/FORM.md のように種類で変わるパスは、変わる手前のフォルダを指すとみなす
        token = token.split("<", 1)[0]
        token = token[: token.rfind("/") + 1]
    if not token or token.startswith(("/", "~", ".")):
        return None
    if token.endswith("/"):
        return token if token.count("/") > 1 and path_of(token).is_dir() else None
    if "/" in token:
        return token if path_of(token).is_file() else None
    if token.endswith(".py"):
        hits = [p for p in listing("scripts", "*.py") + listing("slide", "tools/*.py") if p.endswith("/" + token)]
        return hits[0] if len(hits) == 1 else None
    if token.endswith(".md") and source.startswith(("steps/", "knowledge/")):
        for base in (pathlib.PurePosixPath(source).parent.as_posix(), "knowledge"):
            if (CORE / base / token).is_file():
                return f"{base}/{token}"
    return None


def references(node):
    """本文の ` ` の中とコードの囲みの中に出るパスを、(どの見出しの下か, 書かれた文字列, 指す箱の id か None) で返す"""
    out, heading, fence = [], "", False
    for ln in read(node).splitlines():
        if ln.startswith("```"):
            fence = not fence
        elif not fence and ln.startswith("## "):
            heading = ln[3:].strip()
        for span in [ln] if fence else re.findall(r"`([^`]+)`", ln):
            # 「<core の場所>/slide/…」のように、< > の中に空白があるパスも1つに読む
            for token in re.findall(r"(?:<[^>]*>|[^\s<>])+", span):
                out.append((heading, token, resolve(token, node)))
    return out


def script_targets(node):
    """スクリプトが使うファイル：読み込むスクリプトと、文字列で名指ししている core/ のファイル"""
    out = set()
    for x in ast.walk(ast.parse(read(node))):
        names = [x.module] if isinstance(x, ast.ImportFrom) else [a.name for a in x.names] if isinstance(x, ast.Import) else []
        out |= {f"scripts/{n}.py" for n in names if n and (CORE / "scripts" / f"{n}.py").is_file()}
        if isinstance(x, ast.Constant) and isinstance(x.value, str) and re.fullmatch(r"[\w./-]+\.md", x.value):
            if (CORE / x.value).is_file():
                out.add(x.value)
    return out - {node}


def table_rows(node):
    """工程のファイルの最初の表を、(項目, 中身) の並びにする"""
    rows = []
    for ln in read(node).splitlines():
        if ln.startswith("|"):
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if len(cells) == 2 and cells[0] != "項目" and not set(cells[0]) <= set("-: "):
                rows.append(cells)
        elif rows:
            break
    return rows


def flow_detail(flow):
    """工程表の中身：工程ごとの出口と、応答の区切り"""
    steps = []
    for n in sorted(flow.names):
        exits = [{"label": label.replace("`", ""), "to": to, "text": target.replace("`", "")}
                 for label, to, target in next_steps(flow, n)]
        steps.append({"n": n, "name": flow.names[n], "files": flow.files[n] + flow.inner[n], "exits": exits,
                      "leads": sorted({to for _, to, _ in flow.edges(n)}), "needs": sorted(flow.needs[n]),
                      "other": n in flow.others})
    responses = []
    for ln in flow.file.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) >= 3 and re.fullmatch(r"\d+つ目", cells[0]):
            responses.append({"nth": cells[0], "steps": cells[1], "end": cells[2].replace("`", "")})
    return {"steps": steps, "responses": responses, "starts": sorted(flow.starts)}


class Edges:
    """(元, 先) ごとに、種類と札をまとめる。先に足した種類を残す"""

    def __init__(self):
        self.all = {}

    def add(self, s, t, kind, label=None):
        if s == t or not t:
            return
        e = self.all.setdefault((s, t), {"s": s, "t": t, "kind": kind, "labels": []})
        if e["kind"] == kind and label and label not in e["labels"]:
            e["labels"].append(label)

    def has(self, s, t):
        return (s, t) in self.all


def used_by_line(node):
    """ノウハウの「使う工程」の行に書かれた工程の名前。「書く／A・B」は「書く／A」「書く／B」に分ける"""
    m = re.search(r"^\*\*使う工程\*\*：(.+)$", read(node), re.M)
    if not m:
        return None
    names = []
    for item in re.sub(r"（[^）]*）", "", m.group(1)).split("。")[0].split("、"):
        family, _, kinds = item.strip().partition("／")
        names += [f"{family}／{k}" for k in kinds.split("・")] if kinds else [family]
    return set(names)


def find_problems(nodes, edges, refs, index):
    """つながりの上で、確かめた方がよい所"""
    out = []
    for node, rs in refs.items():
        for _, token, target in rs:
            token = token.removeprefix("core/")
            if target is None and "<" not in token and re.fullmatch(r"(flows|steps|knowledge|scripts|slide)/.+\.\w+", token):
                out.append({"node": node, "kind": "指す先のファイルが無い", "text": token})
    main = [n for n in nodes if n.startswith(("flows/", "steps/", "knowledge/"))]
    pointed = {t for _, t in edges.all}
    for n in main:
        if n not in pointed:
            out.append({"node": n, "kind": "どのファイルからも指されていない", "text": ""})
        if n not in index:
            out.append({"node": n, "kind": "core/README.md の一覧に無い", "text": ""})

    plain = {n: re.sub(r"（[^）]*）", "", title_of(n)) for n in main if n.startswith("steps/")}
    for k in (n for n in main if n.startswith("knowledge/")):
        said = used_by_line(k)
        if said is None:
            continue
        said -= {"点検する"}  # 点検する工程は、前に開いた工程からノウハウを集めるので、表では指していない
        linked = {plain[s] for (s, t) in edges.all if t == k and s in plain}
        used = {plain[s] for (s, t), e in edges.all.items() if t == k and s in plain and e["kind"] == "use"}
        extra = sorted(x for x in said if x not in linked and not any(a.startswith(x + "／") for a in linked))
        missing = sorted(x for x in used if x not in said and x.split("／")[0] not in said)
        if extra:
            out.append({"node": k, "kind": "「使う工程」の行にあるのに、その工程のファイルが指していない", "text": "、".join(extra)})
        if missing:
            out.append({"node": k, "kind": "工程の表が指しているのに、「使う工程」の行に無い", "text": "、".join(missing)})
    return out


def build():
    index = readme_index()
    order = {n: i for i, n in enumerate(index)}
    rank = lambda n: (order.get(n, len(order)), n)
    flows = {f.file.relative_to(CORE).as_posix(): f for f in load_flows().values()}
    steps = sorted(listing("steps", "**/*.md"), key=rank)
    knowledge = sorted(listing("knowledge", "*.md"), key=rank)
    scripts = sorted(listing("scripts", "*.py"), key=rank)
    hooks = [p.relative_to(PLUGIN).as_posix() for p in sorted((PLUGIN / "hooks").glob("*.sh"))]
    entry = ["ENTRY.md"] + ([SKILL] if path_of(SKILL).is_file() else [])
    agents = [p.relative_to(PLUGIN).as_posix() for p in sorted((PLUGIN / "agents").glob("*.md"))]
    texts = entry + sorted(flows, key=rank) + steps + knowledge + agents
    refs = {n: references(n) for n in texts}
    edges = Edges()

    for heading, _, t in refs["ENTRY.md"]:
        if t and t.startswith(("flows/", "steps/")):
            m = re.match(r"問い\d+", heading)
            edges.add("ENTRY.md", t, "route", m.group(0) if m else heading)
    for f, flow in flows.items():
        for n in sorted(flow.names):
            for s in flow.files[n]:
                edges.add(f, s, "order", f"工程{n}")
            for sub in flow.inner[n] + [sub for _, _, sub in flow.edges(n) if sub]:
                edges.add(f, sub, "sub", f"工程{n} の中")
        for heading, _, t in refs[f]:
            if heading == "応答の区切り" and t and t.startswith("steps/"):
                edges.add(f, t, "order", "応答の最後")
    for s in steps:
        direct = {t for name in ("系統", "使うノウハウ", "足すノウハウ") for p in re.findall(r"`([^`]+\.md)`", cell(s, name) or "")
                  if (t := resolve(p, s))}
        for t in required(s)[1:]:
            edges.add(s, t, "via" if t not in direct else "family" if t.startswith("steps/") else "use",
                      "系統から" if t not in direct else None)
    for h in hooks:
        for name in re.findall(r"^\s*exec python3 .*?core/(scripts/\w+\.py)", read(h), re.M):
            edges.add(h, name, "run")
    for s in scripts:
        for t in sorted(script_targets(s)):
            edges.add(s, t, "run")
    edges.add(SKILL, "ENTRY.md", "route")
    known = set(texts + hooks + scripts) - set(agents)
    for n in texts:
        for _, _, t in refs[n]:
            if t and not edges.has(n, t):
                edges.add(n, t, "mention" if t in known else "material")

    extra = sorted({t for _, t in edges.all if t not in known} - set(agents))
    left = [("入口", entry + hooks), ("スクリプト", scripts), ("担当", agents)]  # 仕事の枠の外に、縦に並べる
    roles = [("工程表", sorted(flows, key=rank)), ("工程", steps), ("ノウハウ", knowledge), ("資料・ひな形", extra)]
    areas = {n: area_of(n, edges) for _, members in roles for n in members}
    groups = [{"area": None, "role": None, "name": name, "nodes": members} for name, members in left]
    for a, _ in AREAS:
        for r, (name, members) in enumerate(roles):
            mine = [n for n in members if (areas[n] or "common") == a]
            if mine:
                groups.append({"area": a, "role": r, "name": f"{name} {len(mine)}", "nodes": mine})
    nodes = {}
    for g, group in enumerate(groups):
        for n in group["nodes"]:
            p = path_of(n)
            text = p.suffix in (".md", ".py", ".sh", ".js", ".css")
            nodes[n] = {"id": n, "title": title_of(n), "group": g, "area": areas.get(n), "desc": describe(n, index), "path": str(p),
                        "body": read(n) if text else ""}
            if n.startswith("steps/"):
                nodes[n]["table"] = table_rows(n)
            if n in flows:
                nodes[n]["flow"] = flow_detail(flows[n])
    return {
        "version": json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"],
        "made": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "areas": [{"id": a, "name": name} for a, name in AREAS],
        "groups": [{k: g[k] for k in ("area", "role", "name")} for g in groups],
        "nodes": list(nodes.values()),
        "edges": list(edges.all.values()),
        "problems": find_problems(nodes, edges, refs, index)
        + [{"node": n, "kind": "どの仕事のものか決まっていない", "text": ""} for n, a in areas.items() if a is None],
    }


def main():
    out = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "map.html"
    data = build()
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    out.write_text((HERE / "template.html").read_text(encoding="utf-8").replace("/*DATA*/null", text), encoding="utf-8")
    print(f"{out}\n箱 {len(data['nodes'])}、つながり {len(data['edges'])}、確かめた方がよい所 {len(data['problems'])}")


if __name__ == "__main__":
    main()
