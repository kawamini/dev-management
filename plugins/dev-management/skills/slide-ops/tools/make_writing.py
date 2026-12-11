#!/usr/bin/env python3
"""スライド用の文の書き方（WRITING.md）を、Skill の research-explainer-style から作る。

Skill から次の部分を写す。
- 想定する読み手、到達基準
- 原則1〜5（「教訓」の行と、改訂の経緯の行は除く）
- 出力前セルフチェックのうち、作るエージェントに要る項目（1〜5、8）
- 禁止事項のうち、スライドの文に効くもの

教訓（lessons.md）、表現の辞書、概念の辞書は写さない。個人設定（~/.claude/CLAUDE.md）が、
説明を書く前にそれらを読ませるので、写すと重なる。

Skill を直したら、このスクリプトを動かして WRITING.md を作り直す。
WRITING.md が古いかどうかは、check.py が知らせる（Skill の中身のハッシュを比べる）。

使い方：python3 tools/make_writing.py [--skill <SKILL.md のパス>]
"""
import argparse
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# 同じプラグインの skills/ に並んでいる research-explainer-style を使う
DEFAULT_SKILL = ROOT.parent / "research-explainer-style" / "SKILL.md"
OUT = ROOT / "WRITING.md"

SELF_CHECK_ITEMS = [1, 2, 3, 4, 5, 8]
PROHIBIT_KEEP = ["拡大解釈", "断片的な単語列", "合成語を未定義", "既にイメージできる語", "個人事情", "必要以上に長く", "セルフチェックを飛ばさない"]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def section(text: str, start: str, end: str) -> str:
    """start の見出しから end の見出しの手前までを返す。見つからなければ止まる。"""
    a = text.find(start)
    b = text.find(end, a + 1)
    if a < 0 or b < 0:
        sys.exit(f"Skill の中に「{start}」か「{end}」が見つからない。Skill の見出しが変わったので、このスクリプトを直す")
    return text[a:b].strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", type=Path, default=DEFAULT_SKILL)
    args = ap.parse_args()
    skill = args.skill.read_text(encoding="utf-8")

    reader = section(skill, "## 想定する読み手", "## 読み手に合わせた参照データ")
    reader = re.sub(r"\n\n読み手が\*\*どの語を.*$", "", reader, flags=re.S)
    goal = section(skill, "## 到達基準", "## コア原則")

    # 原則1〜5
    principles = section(skill, "### 原則1", "### 原則6")
    principles = re.sub(r"^\*\*教訓\*\*：.*\n?", "", principles, flags=re.M)
    principles = re.sub(r"^（\d{4}-\d\d-\d\d.*）\n?", "", principles, flags=re.M)
    parts = re.split(r"(?=^### 原則\d)", principles, flags=re.M)
    parts = [p.strip() for p in parts if p.strip()]

    body = parts

    # セルフチェック
    sc = section(skill, "## 出力前セルフチェック", "## 禁止事項")
    items = {int(m.group(1)): m.group(0).strip()
             for m in re.finditer(r"^(\d)\. \*\*.*?(?=^\d\. \*\*|\Z)", sc, flags=re.S | re.M)}
    missing = [i for i in SELF_CHECK_ITEMS if i not in items]
    if missing:
        sys.exit(f"セルフチェックの項目 {missing} が見つからない。Skill の番号が変わったので、このスクリプトを直す")
    checks = "\n".join(items[i] for i in SELF_CHECK_ITEMS)

    # 禁止事項
    pro = section(skill, "## 禁止事項", "## このSkillの改訂方針")
    keep = [l for l in pro.splitlines() if l.startswith("- ") and any(k in l for k in PROHIBIT_KEEP)]
    if len(keep) != len(PROHIBIT_KEEP):
        sys.exit("禁止事項の行が変わった。このスクリプトの PROHIBIT_KEEP を直す")

    out = f"""# スライドの文の書き方

<!-- tools/make_writing.py が作る。手で直さない。skill-sha={sha(args.skill)} -->

スライドの文を書くときに従う書き方である。Skill の research-explainer-style の原則1〜5と、出力前セルフチェック、禁止事項のうちスライドの文に効くものを写した。教訓・表現の辞書・概念の辞書は、個人設定に従って読むので、ここには写していない。

{reader}

{goal}

## 原則

{chr(10).join(chr(10) + b for b in body).strip()}

## 出力前セルフチェック

書き終えたら、次の項目を順に確かめる。番号は Skill のものである。6（検証マーク）と7（指摘への対応）は、作るエージェントには要らないので写していない。

{checks}

## しないこと

{chr(10).join(keep)}
"""
    OUT.write_text(out, encoding="utf-8")
    print(f"{OUT.relative_to(ROOT)} を作った（{len(out.encode())} バイト）")


if __name__ == "__main__":
    main()
