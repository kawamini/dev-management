"""議事録（議事録<番号>.md）から、フロー図の HTML を作る。

使い方：
  python3 make_flow.py <議事録> <出力.html> <図の番号> <所属する md の名前>
  例：（discuss_wip/ で）python3 make_flow.py 会話の幹と枝の管理/議事録1.md 会話の幹と枝の管理/figures/報告資料_fig1_flow.html 図1 報告資料.md

議事録の書式は、議事録のひな形（core/templates/discuss/議事録.md）の冒頭のコメントにある。
"""
import html
import re
import sys

SRC, OUT, FIGNO, MDNAME = sys.argv[1:5]

FS = 13
LH = FS * 1.6
PAD = 9
GAP = 34
BLUE, GRAY, BLACK = "#0072b2", "#8a8a8a", "#111"
CIRCLED = {chr(0x2460 + i): i + 1 for i in range(20)}
CIRCLED.update({chr(0x3251 + i): 21 + i for i in range(15)})
CIRCLED.update({chr(0x32B1 + i): 36 + i for i in range(15)})
NUM_RE = r"[\u2460-\u2473\u3251-\u325f\u32b1-\u32bf]|〔\d+〕"  # ①〜㊿、51 からは〔51〕


def num(tok):
    """発言の番号の文字列を数にする。番号でなければ 0"""
    if tok in CIRCLED:
        return CIRCLED[tok]
    m = re.fullmatch(r"〔(\d+)〕", tok)
    return int(m.group(1)) if m else 0


# ---------- 記録を読む ----------
def read_record(path):
    text = open(path, encoding="utf-8").read()
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    sec, cur_br = None, None
    rec = {"title": "", "goal": [], "now": [], "agree": {}, "trunk": [], "branches": [], "other": []}
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("# "):
            rec["title"] = line[2:].split("：", 1)[-1]
        elif line.startswith("## "):
            sec, cur_br = line[3:].strip(), None
        elif line.startswith("### ") and sec == "枝":
            bid, q = line[4:].split(" ", 1)
            cur_br = {"id": bid, "q": q, "steps": [], "meta": {}}
            rec["branches"].append(cur_br)
        elif not line.strip():
            continue
        elif sec == "幹の目的":
            rec["goal"].append(line)
        elif sec == "現在地":
            rec["now"].append(line)
        elif sec == "合意した点":
            m = re.match(r"(\d+)\. \*\*(.+?)\*\*：(.*)", line)
            if m:
                src = re.search(r"枝([A-Z])から", m.group(3))
                rec["agree"][int(m.group(1))] = (m.group(2), src.group(1) if src else None)
        elif sec == "幹" and line.startswith("- "):
            n, rest = line[2:].split(" ", 1)
            rec["trunk"].append((num(n), n, parse_paras(rest)))
        elif sec == "枝" and cur_br and line.startswith("- "):
            body = line[2:]
            m = re.match(r"(分かれた所|状態|戻した所|結論)：(.*)", body)
            if m:
                cur_br["meta"][m.group(1)] = m.group(2)
            else:
                n, rest = body.split(" ", 1)
                cur_br["steps"].append((num(n), n, parse_paras(rest)))
        elif sec == "その他" and line.startswith("- ") and re.match(NUM_RE, line[2:]):
            # 「- ⑦ 1行」。枝に移したものは「 → 枝G へ移した（㉕）」が付く
            n, rest = line[2:].split(" ", 1)
            rec["other"].append((n, rest, "→" in rest))
    return rec


def parse_paras(s):
    out = []
    for p in s.split(" ／ "):
        p = p.strip()
        if p.startswith("あなた："):
            out.append(("u", p))
        elif p.startswith("私："):
            out.append(("m", p))
        elif p.startswith("合意："):
            out.append(("a", [int(x) for x in re.findall(r"\d+", p)]))
        elif p.startswith("戻す："):
            out.append(("back", p[3:]))
        elif p.startswith("論点："):
            out.append(("h", p[3:]))
        elif p == "今ここ":
            out.append(("now", p))
        else:
            out.append(("p", p))
    return out


rec = read_record(SRC)


# ---------- 文字の幅と折り返し ----------
def tw(s, fs=FS):
    w = 0
    for c in s:
        if ord(c) > 0x2000:
            w += fs
        elif c in "il.,:;'|! ":
            w += fs * 0.3
        elif c.isupper() or c in "mw":
            w += fs * 0.68
        else:
            w += fs * 0.55
    return w


def wrap(s, width):
    toks = re.findall(r"[A-Za-z0-9_.\-/]+|.", s)
    lines, cur = [], ""
    for t in toks:
        if tw(cur + t) > width and cur.strip():
            if t in "、。」）』，．":
                cur += t
                continue
            carry = ""
            while cur and cur[-1] in "（「『":
                carry = cur[-1] + carry
                cur = cur[:-1]
            lines.append(cur.rstrip())
            cur = carry + t.lstrip()
        else:
            cur += t
    if cur:
        lines.append(cur)
    return lines


# ---------- 段落を、描く行にする ----------
def expand(paras):
    """('u'|'m'|'p'|'t'|'ag'|'n', text) の並びにする。'now' はタグとして返す"""
    out, tag = [], None
    for kind, v in paras:
        if kind == "a":
            for k in v:
                name, src = rec["agree"].get(k, ("?", None))
                out.append((f"ag:{k}", f"✓ {name}"))
        elif kind == "now":
            tag = "今ここ"
        elif kind == "back":
            pass
        else:
            out.append((kind, v))
    return out, tag


def layout(paras, width):
    lay, h = [], PAD * 2
    for kind, text in paras:
        bold = kind in ("t", "h") or kind.startswith("ag")
        ls = wrap(text, width - 2 * PAD - (12 if bold else 0))  # 太字は幅が広いので、余白を多めに取る
        lay.append((kind, ls))
        h += len(ls) * LH + 3
    return lay, h


# ---------- 列の割り当て ----------
branches = rec["branches"]
for b in branches:
    src0 = b["meta"].get("分かれた所", "")
    if b["steps"]:
        b["start"], b["end"] = b["steps"][0][0], b["steps"][-1][0]
    else:
        # 開いたばかりで、まだやり取りが無い枝は、分かれた所の行に札だけを置く
        m0 = re.match(NUM_RE, src0)
        b["start"] = b["end"] = num(m0.group(0)) if m0 else 0
    b["closed"] = b["meta"].get("状態", "").startswith("閉じた")
lanes_end = []
for b in sorted(branches, key=lambda b: b["start"]):
    for i, e in enumerate(lanes_end):
        if e < b["start"]:
            b["lane"], lanes_end[i] = i, b["end"] if b["closed"] else 10**9
            break
    else:
        b["lane"] = len(lanes_end)
        lanes_end.append(b["end"] if b["closed"] else 10**9)
NL = max(1, len(lanes_end))

LEFT, RIGHT = 50, 1080
TW = 270
LX0 = LEFT + TW + 25
LW = min(330, (RIGHT - LX0 - (NL - 1) * 20) / NL)


def lane_x(i):
    return LX0 + i * (LW + 20)


def cx_lane(i):
    return lane_x(i) + LW / 2


TCX = LEFT + TW / 2

# ---------- 行を組む ----------
real_rows = sorted({n for n, _, _ in rec["trunk"]} | {n for b in branches for n, _, _ in b["steps"]}
                   | {b["start"] for b in branches})
label = {n: s for n, s, _ in rec["trunk"]}
for b in branches:
    for n, s, _ in b["steps"]:
        label[n] = s
trunk_by = {n: p for n, _, p in rec["trunk"]}

rows = []  # ("pill", n, [branches]) | ("real", n)
for n in real_rows:
    starting = [b for b in branches if b["start"] == n]
    if starting:
        rows.append(("pill", n, starting))
    rows.append(("real", n, None))

svg_lines, svg_boxes = [], []
agree_y = {}


def text(x, y, s, color=BLACK, bold=False, size=FS, anchor="start"):
    svg_boxes.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}" '
                     f'{"font-weight=" + chr(34) + "700" + chr(34) + " " if bold else ""}'
                     f'text-anchor="{anchor}">{html.escape(s)}</text>')


def rect(x, y, w, h, fill, stroke, sw=2, dash=None, rx=8):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    svg_boxes.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
                     f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')


def line_path(d, color, sw=2.5, dash=None, arrow=False):
    da = f' stroke-dasharray="{dash}"' if dash else ""
    m = f' marker-end="url(#ah-{ {BLUE: "b", BLACK: "k", GRAY: "g"}[color] })"' if arrow else ""
    svg_lines.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}"{da}{m}/>')


def dot(x, y, color):
    svg_lines.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="{color}"/>')


def draw_box(x, y, w, h, lay, style, nid=None, tag=None):
    stroke = {"trunk": BLACK, "branch": BLUE, "pill": BLUE, "merge": BLUE, "goal": BLACK, "note": GRAY}[style]
    fill = {"pill": "#e8f2f9", "merge": "#e8f2f9", "goal": "#f2f2f2"}.get(style, "#fff")
    rect(x, y, w, h, fill, stroke, 3 if style == "trunk" else 2, "6 4" if style == "note" else None)
    yy = y + PAD
    for kind, ls in lay:
        if kind.startswith("ag:"):
            agree_y[int(kind[3:])] = yy + len(ls) * LH / 2 + 1
            kind = "ag"
        if kind == "ag":
            svg_boxes.append(f'<rect x="{x + 4:.1f}" y="{yy:.1f}" width="{w - 8:.1f}" height="{len(ls) * LH + 2:.1f}" rx="4" fill="#efefef"/>')
        color = {"u": BLUE, "n": "#555"}.get(kind, BLACK)
        if style == "note":
            color = "#555"
        bold = kind in ("t", "ag", "h") or style == "pill"
        for i, ln in enumerate(ls):
            text(x + PAD, yy + LH * (i + 1) - 5, ln, color, bold)
        yy += len(ls) * LH + 3
    if nid:
        cw = tw(nid, 12) + 12
        rect(x + 10, y - 10, cw, 20, BLUE, BLUE, 0, rx=5)
        text(x + 10 + cw / 2, y + 4.5, nid, "#fff", True, 12, "middle")
    if tag:
        cw = tw(tag) + 16
        rect(x + w - cw - 8, y - 11, cw, 22, BLACK, BLACK, 0, rx=5)
        text(x + w - cw / 2 - 8, y + 4.5, tag, "#fff", True, FS, "middle")


# 目的の箱
y = 16
goal_lay, goal_h = layout([("t", "幹の目的")] + [("p", g) for g in rec["goal"]], RIGHT - LEFT)
draw_box(LEFT, y, RIGHT - LEFT, goal_h, goal_lay, "goal")
goal_bottom = y + goal_h
y = goal_bottom + GAP

pos = {}          # ("T", n) / (bid, n) / ("pill", bid) -> (x, y, w, h)
row_y = {}        # n -> (top, bottom)
for kind, n, starting in rows:
    if kind == "pill":
        cells = []
        for b in starting:
            src = b["meta"].get("分かれた所", "")
            if "その他から" in src:
                src = f"（{src[:1]}で出て、その他から移した）"
            elif "の" in src:
                src = f"（{src}から）"
            else:
                src = f"（{src}で出た）"
            lay, h = layout([("t", f"枝{b['id']}：{b['q']}{src}")], LW)
            cells.append((b, lay, h))
        hmax = max(h for _, _, h in cells)
        for b, lay, h in cells:
            x = lane_x(b["lane"])
            draw_box(x, y, LW, hmax, lay, "pill")
            pos[("pill", b["id"])] = (x, y, LW, hmax)
        y += hmax + GAP
        continue
    # 1つの列（幹、または枝1本）に、この行の箱を上から積む。同じ枝に同じ番号の行が2つあれば、2つの箱を上下に並べる
    cols = []
    if n in trunk_by:
        paras, tag = expand(trunk_by[n])
        lay, h = layout(paras, TW)
        cols.append([(("T", n), LEFT, TW, lay, h, "trunk", None, tag)])
    for b in branches:
        col = []
        for k, (sn, s, paras) in enumerate(b["steps"]):
            if sn != n:
                continue
            ex, _ = expand(paras)
            style = "branch"
            if b["closed"] and k == len(b["steps"]) - 1:
                style = "merge"
            lay, h = layout(ex, LW)
            col.append(((b["id"], k), lane_x(b["lane"]), LW, lay, h, style, f"{b['id']}{k + 1}", None))
        if col:
            cols.append(col)
    if not cols:
        continue
    INNER = GAP * 0.8
    hmax = max(sum(c[4] for c in col) + INNER * (len(col) - 1) for col in cols)
    for col in cols:
        yy = y
        for i, (key, x, w, lay, h, style, nid, tag) in enumerate(col):
            hh = h if i < len(col) - 1 else y + hmax - yy  # 最後の箱は、行の下の端まで伸ばす
            draw_box(x, yy, w, hh, lay, style, nid, tag)
            pos[key] = (x, yy, w, hh)
            yy += hh + INNER
    text(26, y + hmax / 2 + 6, label[n], BLACK, True, 17, "middle")
    row_y[n] = (y, y + hmax)
    y += hmax + GAP

# 現在地の箱
now_paras = [("t", "現在地")]
for ln in rec["now"]:
    if ln.startswith("- "):
        now_paras.append(("p", "・" + ln[2:]))
    else:
        now_paras.append(("p", ln))
waiting = [(n, t) for n, t, moved in rec["other"] if not moved]
if waiting:
    now_paras.append(("p", "その他に集めた発言（枝に移すかを、話に出たときに提案する）："))
    now_paras += [("p", f"・{n} {t}") for n, t in waiting]
now_lay, now_h = layout(now_paras, RIGHT - LEFT)
now_y = y
draw_box(LEFT, now_y, RIGHT - LEFT, now_h, now_lay, "goal")
H = now_y + now_h + 16

# ---------- 線を引く ----------
# 幹
trunk_rows = [n for n, _, _ in rec["trunk"]]
line_path(f"M{TCX},{goal_bottom} V{pos[('T', trunk_rows[0])][1] - 2}", BLACK, 4, arrow=True)
for a, b in zip(trunk_rows, trunk_rows[1:]):
    pa, pb = pos[("T", a)], pos[("T", b)]
    y1, y2 = pa[1] + pa[3], pb[1]
    skipped = [n for n in real_rows if a < n < b]
    if skipped:
        note = [("t", "幹はここで止まっている"), ("n", "枝の議論が進むのを待っている")]
        lay, nh = layout(note, TW - 40)
        ny = (y1 + y2) / 2 - nh / 2
        line_path(f"M{TCX},{y1} V{ny}", GRAY, 3, "8 6")
        line_path(f"M{TCX},{ny + nh} V{y2 - 2}", GRAY, 3, "8 6", arrow=True)
        draw_box(LEFT + 20, ny, TW - 40, nh, lay, "note")
    else:
        line_path(f"M{TCX},{y1} V{y2 - 2}", BLACK, 4, arrow=True)
last = pos[("T", trunk_rows[-1])]
line_path(f"M{TCX},{last[1] + last[3]} V{now_y - 2}", BLACK, 4, arrow=True)

# 枝
merge_count = {}
bus = {}


def arrow_to_trunk(b, cell, n, k_agree):
    # 枝のやり取りから、幹のノードの中の、その結論の ✓ の行へ矢印を引く
    t = pos[("T", n)]
    ty = agree_y.get(k_agree, t[1] + t[3] - 16)
    between = [bb for bb in branches if bb is not b and bb["lane"] < b["lane"]
               and any(m == n for m, _, _ in bb["steps"])]
    if not between:
        line_path(f"M{cell[0]},{ty} H{t[0] + t[2] + 2}", BLUE, 2.5, arrow=True)
    else:
        # 間の列に箱があれば、下の隙間を回る。遠い列ほど、下を通って内側で上がる
        i = bus.get(n, 0)
        bus[n] = i + 1
        ym = cell[1] + cell[3] + GAP * 0.22 + i * 8
        xr = t[0] + t[2] + 24 - i * 10
        line_path(f"M{cell[0] + 22},{cell[1] + cell[3]} V{ym} H{xr} V{ty} H{t[0] + t[2] + 2}", BLUE, 2.5, arrow=True)


for b in branches:
    pill = pos[("pill", b["id"])]
    # 分かれる線：枝の札の上の隙間に、幹から横に線を引く
    yb = pill[1] - GAP * 0.3
    line_path(f"M{TCX},{yb} H{cx_lane(b['lane'])} V{pill[1] - 2}", BLUE, 2.5, arrow=True)
    dot(TCX, yb, BLUE)
    seq = [pill] + [pos[(b["id"], k)] for k in range(len(b["steps"]))]
    for p, q in zip(seq, seq[1:]):
        line_path(f"M{cx_lane(b['lane'])},{p[1] + p[3]} V{q[1] - 2}", BLUE, 2.5, arrow=True)
    lastb = seq[-1]
    for k, (sn, _, paras) in enumerate(b["steps"][:-1]):
        for kind, v in paras:
            if kind == "back" and ("T", sn) in pos:
                arrow_to_trunk(b, pos[(b["id"], k)], sn, int(re.findall(r"\d+", v)[0]))
    endn = b["steps"][-1][0] if b["steps"] else None
    if b["closed"] and ("T", endn) in pos:
        arrow_to_trunk(b, lastb, endn, int(re.findall(r"\d+", b["meta"].get("戻した所", "0"))[0]))
    elif b["closed"]:
        # 閉じた行に幹のノードが無いときは、下の隙間を通って幹の線へ戻す
        ym = lastb[1] + lastb[3] + GAP * 0.3
        line_path(f"M{cx_lane(b['lane'])},{lastb[1] + lastb[3]} V{ym} H{TCX + 6}", BLUE, 2.5, arrow=True)
        dot(TCX, ym, BLUE)
    else:
        line_path(f"M{cx_lane(b['lane'])},{lastb[1] + lastb[3]} V{now_y - 2}", GRAY, 3, "8 6", arrow=True)

# ---------- 図の主張 ----------
n_agree = len(rec["agree"])
n_br = len(branches)
n_closed = sum(b["closed"] for b in branches)
n_open = n_br - n_closed
claim = (f"この幹では、{n_agree}点に合意した。枝は{n_br}本出て、"
         + (f"すべて結論を幹に戻した。" if n_open == 0 else f"{n_closed}本は結論を幹に戻し、{n_open}本が開いている。"))

defs = f'''<defs>
<marker id="ah-b" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{BLUE}"/></marker>
<marker id="ah-k" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{BLACK}"/></marker>
<marker id="ah-g" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{GRAY}"/></marker>
</defs>'''

page = f'''<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<title>{FIGNO} {html.escape(rec["title"])}</title>
<style>
  body {{ margin: 0; background: #fff; color: #111; font-family: "Noto Sans CJK JP", "Noto Sans JP", sans-serif; }}
  .fig {{ width: 1100px; padding: 22px 0 10px; box-sizing: border-box; }}
  .hd {{ padding: 0 24px; }}
  .src {{ font-size: 14px; color: #444; margin-bottom: 6px; }}
  h1 {{ font-size: 20px; margin: 0 0 8px; line-height: 1.55; }}
  .lead {{ font-size: 15px; margin: 0 0 4px; line-height: 1.65; }}
  .k {{ font-weight: 700; }}
  .kb {{ color: {BLUE}; font-weight: 700; }}
  .kg {{ color: #666; font-weight: 700; }}
  svg text {{ font-family: "Noto Sans CJK JP", "Noto Sans JP", sans-serif; }}
</style>
</head>
<body>
<div class="fig">
 <div class="hd">
  <div class="src">{FIGNO} ／ {html.escape(MDNAME)}（議事録から作った図。話題：{html.escape(rec["title"])}）</div>
  <h1>{html.escape(claim)}</h1>
  <p class="lead">上から下へ、会話の順に並べた。左端の番号は、この幹でのあなたの発言の順である。<span class="k">左の黒い枠と太い線が幹</span>で、枠の1行目の太字が、そのとき幹で話していた論点、灰色の帯の ✓ の行が、そこで決まったことである。<span class="kb">右の青い枠と線が枝</span>で、枠の左上の A1 などは、枝の中の順番である。枝の枠は、どれも、あなたの発言と、それへの私の答えの組である。枝から幹への矢印は、その枝で出た結論が、矢印の先の幹のノードで決まったことを表す。薄い青で塗った枠は、枝の最後のやり取りである。<span class="kg">灰色の点線</span>は、幹が止まっている区間を表す。</p>
 </div>
 <svg width="1100" height="{H:.0f}" viewBox="0 0 1100 {H:.0f}">
{defs}
{chr(10).join(svg_lines)}
{chr(10).join(svg_boxes)}
 </svg>
</div>
</body>
</html>
'''
open(OUT, "w", encoding="utf-8").write(page)
print("height", round(H), "lanes", NL, "lane width", round(LW))
