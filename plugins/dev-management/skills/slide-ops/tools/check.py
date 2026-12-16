#!/usr/bin/env python3
"""解説スライドを機械で点検する。知らせる規則の本文は ../RULES.md の「4. check.py が見ること」を縮めたもの。

使い方：python3 tools/check.py <ファイル>.html [...]

ブラウザで開いて、表示された位置と大きさを測る。見つけたものを、ページごとに
  [誤り] 直さないと渡せないもの
  [注意] 見て、直すかを決めるもの
の2つに分けて出す。誤りが1つでもあれば、終了コードを 1 にする。
ページ数は知らせるだけで、誤りにしない（目安は1つの形につき3ページ以内。超えた訳は確かめる役が読む）。

機械で分かるのは見た目の誤りだけである。説明の中身が正しいか、分かりやすいかは、
確かめる役が画像と文を読んで判断する（../REVIEW.md）。
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _gecko import Browser

# 使ってよい class（../PARTS.md の部品）。KaTeX が作る要素の中は見ない
ALLOWED = """slide active nophrase band foot pg body3 lay-lr even lay-tb panel quiet phead ptag h def sub pair wide stack
svgfig fig-main fig-sub fig-flow chain rows lb eqrow eq card vs ar vflow keybox note sum3 k1 k2 sk key mark txt from-2 from-3 from-4 from-5 from-6 from-7 from-8 from-9""".split()

CHECK_JS = r"""
const k = arguments[0], ALLOWED = new Set(arguments[1]);
const slide = document.querySelectorAll('.slide')[k];
const sr = slide.getBoundingClientRect(), sc = sr.width / 1280;
const R = el => { const r = el.getBoundingClientRect();
  return {l: (r.left - sr.left) / sc, t: (r.top - sr.top) / sc, r: (r.right - sr.left) / sc, b: (r.bottom - sr.top) / sc, w: r.width / sc, h: r.height / sc}; };
const txt = el => (el.textContent || '').replace(/​/g, '').replace(/\s+/g, ' ').trim().slice(0, 40);
const out = [];
const E = (rule, msg, el) => out.push(['誤り', rule, msg, el ? txt(el) : '']);
const W = (rule, msg, el) => out.push(['注意', rule, msg, el ? txt(el) : '']);
const inKatex = el => !!el.closest('.katex');

// S-1 使ってよい部品だけを使う
slide.querySelectorAll('*').forEach(el => {
  if (inKatex(el) || el.closest('svg')) return;
  const cls = (typeof el.className === 'string') ? el.className.split(/\s+/).filter(Boolean) : [];
  cls.forEach(c => { if (!ALLOWED.has(c) && !c.startsWith('katex')) E('S-1', `PARTS.md に無い class「${c}」を使っている`, el); });
  if (el.hasAttribute('style') && !el.classList.contains('sk')) E('S-1', 'style="" で見た目を指定している（骨組みの灰色の箱の高さだけ許す）', el);
  if (['P', 'H1', 'H2', 'H3', 'UL'].includes(el.tagName)) E('S-1', `<${el.tagName.toLowerCase()}> を使っている。文は PARTS.md の部品に入れる`, el);
});

// S-2 区画の頭、keybox の数
slide.querySelectorAll('.panel').forEach(p => {
  const first = p.firstElementChild;
  if (!first || !first.classList.contains('phead')) E('S-2', '区画の最初に、区画の頭（.phead）が無い', p);
  if (p.querySelectorAll('.keybox').length > 1) E('S-2', '1つの区画に keybox が2つ以上ある', p);
});

// S-3 はみ出し：区画の中身が区画の外に出ていないか。区画がページの下の端を越えていないか
const LIMIT = 720 - 30;
slide.querySelectorAll('.panel').forEach(p => {
  const pr = R(p);
  if (pr.b > LIMIT + 1) E('S-3', `区画がページの下の端を ${Math.round(pr.b - LIMIT)}px 越えている`, p);
  // 区画の内側の余白（padding）の内側を、中身が収まるべき範囲とする
  const cs = getComputedStyle(p), bw = parseFloat(cs.borderBottomWidth) || 0;
  const inB = pr.b - (parseFloat(cs.paddingBottom) || 0) - bw, inR = pr.r - (parseFloat(cs.paddingRight) || 0), inL = pr.l + (parseFloat(cs.paddingLeft) || 0);
  let worst = null, over = 0;
  p.querySelectorAll('*').forEach(c => {
    if (inKatex(c) || (c.closest('svg') && c.tagName.toLowerCase() !== 'svg')) return;
    const cr = R(c); if (cr.w === 0 || cr.h === 0) return;
    const d = Math.max(cr.b - inB, cr.r - inR, inL - cr.l);
    if (d > over + 2) { over = d; worst = c; }
  });
  if (worst) E('S-3', `区画の中身が、区画の内側の余白か外に ${Math.round(over)}px かかっている`, worst);
  const kids = Array.from(p.children); const last = kids[kids.length - 1];
  // 区画の下の余り：高さが中身で決まる区画（上下に並べたときの上の区画）を除き、余りが少ないと、
  // 文字の幅や行の高さが少し違う別のブラウザ（Chrome など）で、中身が区画の外に出る
  const fitsContent = p.parentElement.classList.contains('lay-tb') && p === p.parentElement.querySelector(':scope > .panel');
  if (!worst && last && !fitsContent) {
    const slack = inB - Math.max(...kids.map(c => R(c).b));
    if (slack < 12) E('S-3', `区画の下の余りが ${Math.round(slack)}px しかない。別のブラウザでは中身が区画の外に出ることがあるので、12px 以上空ける`, last);
  }
  // 区画の下の空き
  if (last) { const gap = pr.b - R(last).b; if (gap > 140) W('S-3', `区画の下が ${Math.round(gap)}px 空いている。中身を大きくするか、区画をまとめる`, p); }
});

// S-4 図：svg は図の枠（.svgfig.fig-main か .svgfig.fig-sub）の直下に置く。図の中の文字は 15px 以上に見えること
slide.querySelectorAll('svg').forEach(svg => {
  if (inKatex(svg)) return;
  const par = svg.parentElement;
  if (!(par.classList.contains('svgfig') && (par.classList.contains('fig-main') || par.classList.contains('fig-sub') || par.classList.contains('fig-flow'))))
    E('S-4', 'svg が図の枠（.svgfig.fig-main／.svgfig.fig-sub）の直下に無い', svg);
  const vb = svg.viewBox && svg.viewBox.baseVal; if (!vb || !vb.width) { E('S-4', 'svg に viewBox が無い', svg); return; }
  const s = R(svg).w / vb.width;
  let small = null, min = 99;
  svg.querySelectorAll('text').forEach(t => { const f = parseFloat(getComputedStyle(t).fontSize) * s; if (f < min) { min = f; small = t; } });
  if (small && min < 15) E('S-4', `図の中の文字が ${min.toFixed(1)}px に縮んでいる（15px 以上にする）`, small);
});

// S-5 文字の大きさ（図の外）：16px 以上
const walker = document.createTreeWalker(slide, NodeFilter.SHOW_TEXT);
const texts = []; while (walker.nextNode()) texts.push(walker.currentNode);
texts.forEach(n => {
  const el = n.parentElement; if (!n.nodeValue.trim() || inKatex(el) || el.closest('svg') || el.closest('.foot')) return;
  const f = parseFloat(getComputedStyle(el).fontSize); if (f < 16) E('S-5', `文字が ${f}px と小さい（16px 以上）`, el);
});

// S-6 句読点は「，」「．」
const all = slide.innerText.replace(/\u200b/g, '');
if (/[、。]/.test(all)) { const m = all.match(/.{0,12}[、。].{0,4}/); E('S-6', `「、」か「。」を使っている：…${m ? m[0] : ''}…`, null); }

// S-7 改行：行の頭に句読点や閉じ括弧が来ない。開き括弧で行が終わらない。英数字の語や数の途中で改行しない
const HEAD = '，．、。）」』：・', TAIL = '（「『';
texts.forEach(n => {
  const el = n.parentElement; if (!n.nodeValue.trim() || inKatex(el) || el.closest('svg')) return;
  const s = n.nodeValue; let prevTop = null, prevCh = '';
  for (let i = 0; i < s.length; i++) {
    const ch = s[i]; if (ch === '​' || ch === ' ') { continue; }
    const r = document.createRange(); r.setStart(n, i); r.setEnd(n, i + 1);
    const rects = r.getClientRects(); if (!rects.length) continue;
    const top = rects[0].top / sc;
    if (prevTop !== null && top - prevTop > 8) {
      if (HEAD.includes(ch)) E('S-7', `行の頭に「${ch}」が来ている`, el);
      if (TAIL.includes(prevCh)) E('S-7', `「${prevCh}」で行が終わっている`, el);
      if (/[A-Za-z0-9.]/.test(ch) && /[A-Za-z0-9.]/.test(prevCh)) E('S-7', `英数字の語の途中「${prevCh}|${ch}」で改行している`, el);
    }
    prevTop = top; prevCh = ch;
  }
});

// S-8 長すぎる文の塊（段落のように読める）
slide.querySelectorAll('.chain li, .rows > span:not(.lb), .card, .keybox, .sum3 > div').forEach(el => {
  const cs = getComputedStyle(el), lh = parseFloat(cs.lineHeight) || 30;
  let h = R(el).h - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom) - parseFloat(cs.borderTopWidth) - parseFloat(cs.borderBottomWidth);
  const h4 = el.querySelector(':scope > h4'); if (h4 && !el.closest('.vflow')) h -= R(h4).h + parseFloat(getComputedStyle(h4).marginBottom);
  const lines = Math.round(h / lh);
  if (lines >= 4) W('S-8', `1つの項目が ${lines} 行ある（3行までにする）`, el);
});
slide.querySelectorAll('.phead .h').forEach(el => {
  const lh = parseFloat(getComputedStyle(el).lineHeight) || 34; const lines = Math.round(R(el).h / lh);
  if (lines >= 4) W('S-8', `区画の頭の文が ${lines} 行ある（3行までにする）`, el);
});

// C-1 質問を受けた文脈を入れない
const m2 = all.match(/.{0,10}(ユーザー|ご質問|質問|疑問|分からない点).{0,10}/);
if (m2) W('C-1', `質問を受けた文脈に読める語がある：…${m2[0]}…`, null);

// 数式の誤り
slide.querySelectorAll('.katex-error').forEach(el => E('S-9', '数式を描けていない（KaTeX の誤り）', el));
return out;
"""


# 点検の中で使う短い記号と、知らせる規則の本文（../RULES.md の「4. check.py が見ること」）
RULE = {
    "S-1": "部品は PARTS.md にあるものだけを使い，style を書かない",
    "S-2": "区画の最初に区画の頭を置く．keybox は1区画に1つまで",
    "S-3": "はみ出させず，区画の下に 12px 以上残す．大きな空きは説明を詳しくして埋める",
    "S-4": "図は図の枠の直下に置き，図の中の文字は 15px 以上",
    "S-5": "図の外の文字は 16px 以上",
    "S-6": "句読点は「，」と「．」",
    "S-7": "改行は語のかたまりの境目だけ",
    "S-8": "1つの項目と区画の頭の文は3行まで",
    "S-9": "数式は KaTeX で描ける形で書く",
    "C-1": "質問を受けたことを前提にした文を入れない",
}


def writing_is_current():
    """WRITING.md が、いまの core/ の知識のファイルから作られたものかを確かめる。"""
    import re
    from pathlib import Path
    import make_writing as mw
    root = Path(__file__).resolve().parent.parent
    w = root / "WRITING.md"
    if not w.exists():
        print("[知らせ] WRITING.md が無い．python3 tools/make_writing.py で作る")
        return
    m = re.search(r"src-sha=(\w+)", w.read_text(encoding="utf-8"))
    if not all((mw.CORE / f).exists() for f in mw.SOURCES):
        return
    if not m or m.group(1) != mw.source_sha():
        print("[知らせ] WRITING.md が，いまの core/ の知識より古い．python3 tools/make_writing.py で作り直す")


def main(argv):
    writing_is_current()
    if argv[:1] == ["--pages"]:  # 前の版の引数。いまは使わない
        argv = argv[2:]
    b = Browser()
    bad = 0
    try:
        for html in argv:
            n = b.open_deck(html)
            print(f"== {html}（{n} ページ）")
            print(f"  [知らせ] ページ数は {n}．1つの形は3ページ以内が目安．超えたら，報告に訳を書く")
            for k in range(n):
                b.show(k + 1)
                for kind, rule, msg, where in b.js(CHECK_JS, k, ALLOWED):
                    print(f"  p{k+1} [{kind}] 【{RULE.get(rule, rule)}】 {msg}" + (f"　場所：「{where}」" if where else ""))
                    bad += kind == "誤り"
        print(f"誤り {bad} 件" if bad else "誤りなし")
    finally:
        b.close()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
