"""試行の台帳（trials/INDEX.md）の「試行の一覧」の表から、試行のグラフ（Mermaid）を作り、同じファイルの印の間に書き込む。

使い方：
  python3 draw_trials.py <プロジェクト>/trials/INDEX.md

- 表の1行が箱、「元にした試行」が矢印になる。図は手で直さず、表を直してから動かす
- 表に誤りがあれば、何も書き換えずに、誤りをすべて示して終了コード 1 で終わる
- 隣にある試行のフォルダと見比べ、表に無い試行と、状態の違う試行を知らせる（図は作る）

書式は core/knowledge/trial-index.md にある。標準ライブラリだけで動く。
"""
import pathlib
import re
import sys

STATUS = {  # 表に書く状態 → 図に出す言葉と、箱の見た目
    "running": ("進行中", "fill:#fff,stroke:#0072b2,stroke-width:3px,color:#111"),
    "valid": ("終了", "fill:#fff,stroke:#111,color:#111"),
    "invalid": ("誤りあり", "fill:#eee,stroke:#8a8a8a,stroke-dasharray:5 4,color:#555"),
    "abandoned": ("中断", "fill:#eee,stroke:#8a8a8a,color:#555"),
}
OUTSIDE = "fill:#fff,stroke:#8a8a8a,stroke-dasharray:2 3,color:#555"  # 別のプロジェクトの試行
COLUMNS = ["試行", "元にした試行", "確かめること", "状態", "分かったこと"]
MARK = re.compile(r"(<!-- graph:start.*?-->\n).*?(<!-- graph:end -->)", re.S)


def cells(line):
    return [c.strip() for c in line.strip().removeprefix("|").removesuffix("|").split("|")]


def read_table(text):
    """「試行の一覧」の表の行と、見つけた誤りを返す"""
    m = re.search(r"^## 試行の一覧\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        return [], ["「## 試行の一覧」の節が無い"]
    lines = [ln for ln in re.sub(r"<!--.*?-->", "", m[1], flags=re.S).splitlines() if ln.strip().startswith("|")]
    if len(lines) < 2 or cells(lines[0]) != COLUMNS:
        return [], ["表の見出しが「" + " | ".join(COLUMNS) + "」ではない"]
    rows, errors, seen = [], [], set()
    for ln in lines[2:]:
        c = cells(ln)
        tid = re.match(r"\W*(T\d{3,})", c[0])
        if len(c) != len(COLUMNS):
            errors.append(f"列の数が {len(COLUMNS)} ではない（セルの中に | を書かない）：{ln.strip()}")
        elif not tid:
            errors.append(f"試行の番号（T001 の形）で始まっていない：{ln.strip()}")
        elif tid[1] in seen:
            errors.append(f"{tid[1]}：同じ番号の行が2つある")
        elif c[3] not in STATUS:
            errors.append(f"{tid[1]}：状態「{c[3]}」は使えない（{' / '.join(STATUS)}）")
        else:
            seen.add(tid[1])
            parents = [p.strip() for p in re.split(r"[、,]", c[1]) if p.strip() and p.strip() != "なし"]
            rows.append({"id": tid[1], "parents": parents, "aim": c[2], "status": c[3], "found": c[4]})
    for r in rows:
        for i, p in enumerate(r["parents"]):
            inside = re.fullmatch(r"\W*(T\d{3,})[\w-]*\W*", p)
            if inside and inside[1] in seen and inside[1] != r["id"]:
                r["parents"][i] = inside[1]
            elif "/" not in p:
                errors.append(f"{r['id']}：元にした試行「{p}」が表に無い")
    return rows, errors


def safe(s):
    """Mermaid の箱の文の中で、記号として読まれる文字を置き換える"""
    return s.translate(str.maketrans({"&": "#amp;", "#": "#35;", '"': "#quot;", "<": "#lt;", ">": "#gt;", "`": "#96;"}))


def draw(rows):
    if not rows:
        return "まだ試行が無い。"
    nodes, edges, outside = [], [], {}
    for r in rows:
        label = [f"<b>{r['id']}</b> {STATUS[r['status']][0]}", safe(r["aim"])] + ([f"→ {safe(r['found'])}"] if r["found"] else [])
        nodes.append(f'  {r["id"]}["{"<br/>".join(label)}"]:::{r["status"]}')
        for p in r["parents"]:
            if "/" in p:
                p = outside.setdefault(p, f"X{len(outside) + 1}")
            edges.append(f"  {p} --> {r['id']}")
    nodes += [f'  {i}["{safe(p)}"]:::outside' for p, i in outside.items()]
    used = [s for s in STATUS if any(r["status"] == s for r in rows)]
    styles = [f"  classDef {s} {STATUS[s][1]}" for s in used] + ([f"  classDef outside {OUTSIDE}"] if outside else [])
    return "\n".join(["```mermaid", "flowchart LR", *nodes, *edges, *styles, "```"])


def differences(rows, folder):
    """試行のフォルダと表の違い。一時中断（paused）は、表では running のままにする決まりなので、違いとしない"""
    table, out = {r["id"]: r["status"] for r in rows}, []
    for d in sorted(p for p in folder.iterdir() if p.is_dir() and re.match(r"T\d{3,}-", p.name)):
        tid, body = d.name.split("-")[0], d / f"{d.name}.md"
        m = re.search(r"^status:\s*(\w+)", body.read_text(encoding="utf-8"), re.M) if body.is_file() else None
        status = {"paused": "running"}.get(m[1], m[1]) if m else None
        if tid not in table:
            out.append(f"{d.name}：フォルダはあるが、表に無い")
        elif status and status != table[tid]:
            out.append(f"{tid}：表の状態は {table[tid]}、ノード本体の status は {m[1]}")
    return out


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    path = pathlib.Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")
    rows, errors = read_table(text)
    if len(MARK.findall(text)) != 1:
        errors.append("図を書き込む印（graph:start と graph:end）が1組ではない。ひな形の「試行のグラフ」の節を写す")
    if errors:
        sys.exit("図を作らなかった。INDEX.md を直してから、もう一度動かす\n" + "\n".join(f"- {e}" for e in errors))
    body = draw(rows)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(MARK.sub(lambda m: f"{m[1]}\n{body}\n\n{m[2]}", text))
    print(f"{path} に、{len(rows)}個の試行のグラフを書いた")
    for d in differences(rows, path.resolve().parent):
        print(f"⚠️ {d}")


if __name__ == "__main__":
    main()
