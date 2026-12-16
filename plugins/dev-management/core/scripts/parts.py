"""流れ・段・知識のファイルを読み取る部分と、会話ごとの記録。check_response.py と give_knowledge.py が使う。

会話ごとの記録は、一時フォルダの dev-management/<会話の ID>.json に置く。中身は、エージェントが開いたファイル
（read、絶対パス）と、hook がエージェントに渡した知識のファイル（given、core/ からのパス）。
"""
import json
import pathlib
import re
import tempfile

CORE = pathlib.Path(__file__).resolve().parent.parent


class Flow:
    """流れのファイルから読み取ったもの。

    - steps：段の番号 → 段のファイル（core/ からのパス。1つに決まるときだけ。決まらなければ None）
    - files：段の番号 → ファイルの欄に書かれた段のファイルすべて（直す対象の種類で分かれる段では複数）
    - names：段の番号 → 段の名前
    - exits：段の番号 → 出口の欄の文（「`合意した` → 6。…」）
    - responses：応答の区切りの表の「含む段」。応答ごとの段の番号の集合
    """

    def __init__(self, name, file):
        self.name, self.file = name, file
        self.steps, self.files, self.names, self.exits, self.responses = {}, {}, {}, {}, []


def _numbers(cell):
    """「2〜5」「6〜8」「1」のような欄を、段の番号の集合にする"""
    nums = set()
    for a, b in re.findall(r"(\d+)\s*(?:[〜~～-]\s*(\d+))?", cell):
        nums |= set(range(int(a), int(b or a) + 1))
    return nums


def load_flows():
    """流れの名前 → Flow"""
    flows = {}
    for f in sorted((CORE / "flows").glob("*.md")):
        lines = f.read_text(encoding="utf-8").splitlines()
        m = re.match(r"#\s*流れ：(.+)", lines[0]) if lines else None
        if not m:
            continue
        flow = Flow(m.group(1).strip(), f)
        for ln in lines:
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if len(cells) >= 4 and cells[0].isdigit():
                n = int(cells[0])
                paths = re.findall(r"`((?:steps|knowledge)/[^`]+\.md)`", cells[2])
                flow.steps[n] = paths[0] if len(paths) == 1 else None
                flow.files[n] = paths
                flow.names[n] = cells[1]
                flow.exits[n] = cells[3]
            elif len(cells) >= 3 and re.fullmatch(r"\d+つ目", cells[0]):
                flow.responses.append(_numbers(cells[1]))
        flows[flow.name] = flow
    return flows


def next_steps(flow, n):
    """段n の出口の欄を、出口ごとに (出口の名前, 次の段の番号か None, 欄の → の後ろの文) に分ける"""
    out = []
    for part in re.split(r"。", flow.exits.get(n, "")):
        if "→" not in part:
            continue
        label, target = (x.strip() for x in part.split("→", 1))
        to = int(target) if target.isdigit() else None
        out.append((label, to, target))
    return out


def positions(step):
    """段のファイル（core/ からのパス）が、どの流れの何番の段で使われるか。(Flow, 番号) の一覧"""
    return [(f, n) for f in load_flows().values() for n, paths in f.files.items() if step in paths]


def same_response(flow, n, m):
    """段n と段m が、応答の区切りの表で同じ応答に含まれるか"""
    return any(n in r and m in r for r in flow.responses)


def required(path, found=None):
    """段のファイルを行うときに読むファイル。段のファイル自身と、その表の「系統」「使う知識」「足す知識」の
    欄が指すファイル（指された先の欄もたどる）。パスは core/ からのパス"""
    found = [] if found is None else found
    if path in found or not (CORE / path).is_file():
        return found
    found.append(path)
    base = pathlib.PurePosixPath(path).parent
    for ln in (CORE / path).read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) >= 2 and cells[0] in ("系統", "使う知識", "足す知識"):
            for p in re.findall(r"`([^`]+\.md)`", cells[1]):
                required(p if p.startswith(("steps/", "knowledge/")) else str(base / p), found)
    return found


def core_path(path):
    """絶対パスが core/ の下なら、core/ からのパス。そうでなければ None"""
    path = str(path).replace("\\", "/")
    return path.split("/core/", 1)[1] if "/core/" in path else None


def _record_file(session_id):
    d = pathlib.Path(tempfile.gettempdir()) / "dev-management"
    d.mkdir(exist_ok=True)
    return d / (re.sub(r"[^0-9A-Za-z_-]", "_", str(session_id)) + ".json")


def load_record(session_id):
    try:
        return json.loads(_record_file(session_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"read": [], "given": []}


def save_record(session_id, record):
    _record_file(session_id).write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")


def read_files(session_id):
    """この会話で読んだことになっている、core/ の下のファイル（core/ からのパス）。
    エージェントが開いたものと、hook が渡したもの"""
    rec = load_record(session_id)
    return {q for q in (core_path(p) for p in rec["read"]) if q} | set(rec["given"])
