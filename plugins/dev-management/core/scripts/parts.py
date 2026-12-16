"""流れ・段・知識のファイルを読み取る部分と、会話ごとの記録。check_response.py と give_knowledge.py が使う。

会話ごとの記録は、一時フォルダの dev-management/<会話の ID>.json に置く。中身は、エージェントが開いたファイル
（read、絶対パス）と、hook がエージェントに渡した知識のファイル（given、core/ からのパス）。
"""
import json
import pathlib
import re
import tempfile

CORE = pathlib.Path(__file__).resolve().parent.parent


def load_flows():
    """流れの名前 → (流れのファイル, {段の番号: そのファイル（1つに決まるときだけ）})"""
    flows = {}
    for f in sorted((CORE / "flows").glob("*.md")):
        lines = f.read_text(encoding="utf-8").splitlines()
        m = re.match(r"#\s*流れ：(.+)", lines[0]) if lines else None
        if not m:
            continue
        steps = {}
        for ln in lines:
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if len(cells) >= 3 and cells[0].isdigit():
                paths = re.findall(r"`((?:steps|knowledge)/[^`]+\.md)`", cells[2])
                steps[int(cells[0])] = paths[0] if len(paths) == 1 else None
        flows[m.group(1).strip()] = (f, steps)
    return flows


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
