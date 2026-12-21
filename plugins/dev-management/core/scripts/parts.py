"""工程表・工程・ノウハウのファイルを読み取る部分。give_knowledge.py・deliver.py・check_response.py が使う。"""
import pathlib
import re

CORE = pathlib.Path(__file__).resolve().parent.parent


class Flow:
    """工程表のファイルから読み取ったもの。

    - steps：工程の番号 → 工程のファイル（core/ からのパス。1つに決まるときだけ。決まらなければ None）
    - files：工程の番号 → ファイルの欄に書かれた工程のファイルすべて（直す対象の種類で分かれる工程では複数）
    - names：工程の番号 → 工程の名前
    - exits：工程の番号 → 出口の欄の文（「`合意した` → 6。…」）
    - needs：工程の番号 → 前提の工程（その工程が使うものを出す工程）の番号の集合。表の「前提の工程」の欄
    - responses：応答の区切りの表の「含む工程」。応答ごとの工程の番号の集合
    - others：表の「行う」の欄が主のエージェントでない工程（サブエージェントが行う工程）の番号の集合。主の工程表の印には書かない
    - inner：工程の番号 → ファイルの欄に書かれた、中で使う工程表のファイル（core/ からのパス。「スライドを作る」を行う工程など）
    - starts：工程表を始めてよい工程の番号の集合。「**始まる工程**：」の行に書いた番号。行が無ければ、いちばん小さい番号の工程だけ
    """

    def __init__(self, name, file):
        self.name, self.file = name, file
        self.steps, self.files, self.names, self.exits, self.needs, self.responses = {}, {}, {}, {}, {}, []
        self.starts, self.others, self.inner = set(), set(), {}

    def edges(self, n):
        """工程n の出口を、(出口の名前, 次の工程の番号, 途中で行う工程表のファイルか None) に分ける。次の工程の無い出口は除く。
        → の後ろが文のとき（「…、終わったら 5」）は、文の最後の番号を読む"""
        out = []
        for label, to, target in next_steps(self, n):
            if to is None:
                m = re.search(r"(\d+)\s*$", target)
                to = int(m.group(1)) if m else None
            if to is not None:
                out.append((label, to, (_flow_files(target) or [None])[0]))
        return out

    def subflows(self):
        """この工程表の中で使う、ほかの工程表のファイルの集合"""
        return {p for ps in self.inner.values() for p in ps} | {sub for n in self.names for _, _, sub in self.edges(n) if sub}

    def opened(self, n, files):
        """工程n のファイル（種類で分かれる工程では、どれか1つ）が、files の中にあるか。サブエージェントが行う工程は、あるとみなす"""
        need = self.files[n] or self.inner[n]
        return n in self.others or not need or any(q in files for q in need)


def _flow_files(text):
    return re.findall(r"`(flows/[^`]+\.md)`", text)


def _numbers(cell):
    """「2〜5」「6〜8」「1」のような欄を、工程の番号の集合にする"""
    nums = set()
    for a, b in re.findall(r"(\d+)\s*(?:[〜~～-]\s*(\d+))?", cell):
        nums |= set(range(int(a), int(b or a) + 1))
    return nums


def load_flows():
    """工程表の名前 → Flow。工程の表の欄は、見出しの行（「順」で始まる行）の欄の名前で探す"""
    flows = {}
    for f in sorted((CORE / "flows").glob("*.md")):
        lines = f.read_text(encoding="utf-8").splitlines()
        m = re.match(r"#\s*工程表：(.+)", lines[0]) if lines else None
        if not m:
            continue
        flow, cols = Flow(m.group(1).strip(), f), None
        for ln in lines:
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            start = re.match(r"\*\*始まる工程\*\*[：:](.+)", ln.strip())
            if start:
                flow.starts = _numbers(start.group(1))
            elif cells and cells[0] == "順":
                cols = {c: i for i, c in enumerate(cells)}
            elif cols and len(cells) >= len(cols) and cells[0].isdigit():
                n = int(cells[0])
                paths = re.findall(r"`((?:steps|knowledge)/[^`]+\.md)`", cells[cols["ファイル"]])
                flow.steps[n] = paths[0] if len(paths) == 1 else None
                flow.files[n] = paths
                flow.inner[n] = _flow_files(cells[cols["ファイル"]])
                flow.names[n] = cells[cols["工程"]]
                flow.exits[n] = cells[cols["出口 → 次"]]
                flow.needs[n] = _numbers(cells[cols["前提の工程"]]) if "前提の工程" in cols else set()
                if "行う" in cols and not cells[cols["行う"]].startswith("主"):
                    flow.others.add(n)
            elif len(cells) >= 3 and re.fullmatch(r"\d+つ目", cells[0]):
                flow.responses.append(_numbers(cells[1]))
        flow.starts = (flow.starts & set(flow.names)) or ({min(flow.names)} if flow.names else set())
        flows[flow.name] = flow
    return flows


def next_steps(flow, n):
    """工程n の出口の欄を、出口ごとに (出口の名前, 次の工程の番号か None, 欄の → の後ろの文) に分ける"""
    out = []
    for part in re.split(r"。", flow.exits.get(n, "")):
        if "→" not in part:
            continue
        label, target = (x.strip() for x in part.split("→", 1))
        to = int(target) if target.isdigit() else None
        out.append((label, to, target))
    return out


def successors(flow, n):
    """工程n の出口から進める工程の番号の集合"""
    return {to for _, to, _ in flow.edges(n)}


def positions(step):
    """工程のファイル（core/ からのパス）が、どの工程表の何番の工程で使われるか。(Flow, 番号) の一覧"""
    return [(f, n) for f in load_flows().values() for n, paths in f.files.items() if step in paths]


def same_response(flow, n, m):
    """工程n と工程m が、応答の区切りの表で同じ応答に含まれるか"""
    return any(n in r and m in r for r in flow.responses)


def required(path, found=None):
    """工程のファイルを行うときに読むファイル。工程のファイル自身と、その表の「系統」「使うノウハウ」「足すノウハウ」の
    欄が指すファイル（指された先の欄もたどる）。パスは core/ からのパス"""
    found = [] if found is None else found
    if path in found or not (CORE / path).is_file():
        return found
    found.append(path)
    base = pathlib.PurePosixPath(path).parent
    for ln in (CORE / path).read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) >= 2 and cells[0] in ("系統", "使うノウハウ", "足すノウハウ"):
            for p in re.findall(r"`([^`]+\.md)`", cells[1]):
                required(p if p.startswith(("steps/", "knowledge/")) else str(base / p), found)
    return found


def cell(path, name):
    """工程のファイル（core/ からのパス）の表で、項目が name の行の中身。行が無ければ None"""
    if not (CORE / path).is_file():
        return None
    for ln in (CORE / path).read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) >= 2 and cells[0] == name:
            return cells[1]
    return None


def core_path(path):
    """絶対パスが core/ の下なら、core/ からのパス。そうでなければ None"""
    path = str(path).replace("\\", "/")
    return path.split("/core/", 1)[1] if "/core/" in path else None


def _split(text, sep):
    """括弧（（）と「」）の外にある sep で区切る"""
    out, depth, cur, i = [], 0, "", 0
    while i < len(text):
        if depth == 0 and text.startswith(sep, i):
            out.append(cur); cur = ""; i += len(sep); continue
        ch = text[i]
        depth += ch in "（「"
        depth -= ch in "）」"
        cur += ch; i += 1
    return out + [cur]


def traces(path):
    """工程のファイルの表の「行った跡」を読む。跡の組の一覧で、組は (種類, 名前の並び, 欄の文) の一覧。
    組どうしは「。または、」で区切る。種類は次の4つ。読めない跡は ("?", [], 文) にする

    - heading：応答に、名前の見出しがすべてある
    - quote：名前の見出しの中に、引用（「」か >）がある
    - not_contain：1つ目の名前の見出しの中に、2つ目の名前の見出しの中の文を丸ごと含まない
    - write：文書のファイル（~/dev-management-private/ の外）を書き換えた
    """
    if not (CORE / path).is_file():
        return []
    for ln in (CORE / path).read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) >= 2 and cells[0] == "行った跡":
            alts = []
            for alt in _split(cells[1], "。または、"):
                items = []
                for item in (x.strip() for x in _split(alt, "。")):
                    if not item:
                        continue
                    names = re.findall(r"「([^」]+)」", item)
                    if "丸ごと含まない" in item and len(names) >= 2:
                        items.append(("not_contain", names[:2], item))
                    elif "の中に引用" in item and names:
                        items.append(("quote", names[:1], item))
                    elif "見出し" in item and names:
                        items.append(("heading", names, item))
                    elif "書き換え" in item:
                        items.append(("write", [], item))
                    else:
                        items.append(("?", [], item))
                alts.append(items)
            return alts
    return []
