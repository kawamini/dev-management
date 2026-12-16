#!/usr/bin/env python3
"""スライド用の文の書き方（WRITING.md）を、プラグインの core/ の知識のファイルから作る。

作るエージェント（サブエージェント）は Skill も段のファイルも読まないので、文の書き方の規則を写して渡す。
知識のファイルから、次の節を写す。

- 文書の組み立て（core/knowledge/doc-structure.md）：想定する読み手と目指す理解、到達基準、前提を補う、
  論理の流れを示す、文の書き方、書かないもの、点検の項目
- 語の規則（core/knowledge/terms.md）：言い換え、説明しない語、抽象的な語の扱い、英語の用語の添え方、
  合成語の分解、点検の項目
- 辞書・表現の辞書・教訓（core/knowledge/refdata.md）：点検の項目
- 出典の規則（共通、core/knowledge/citation.md）：主張を広げない
- 点検する段（core/steps/check.md）：読み返しの手順（進め方の3）

教訓（lessons.md）、表現の辞書、概念の辞書の中身は写さない。個人設定（~/.claude/CLAUDE.md）が、
説明を書く前にそれらを読ませるので、写すと重なる。

知識のファイルを直したら、このスクリプトを動かして WRITING.md を作り直す。
WRITING.md が古いかどうかは、check.py が知らせる（写した元のファイルの中身のハッシュを比べる）。

使い方：python3 tools/make_writing.py
"""
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE = ROOT.parent.parent / "core"  # 同じプラグインの core/
OUT = ROOT / "WRITING.md"

# (ファイル, 写す節の見出し) の並び。見出しは「## 」の後ろの文
TAKE = [
    ("knowledge/doc-structure.md", ["想定する読み手と、目指す理解", "到達基準", "前提を補う", "論理の流れを示す", "文の書き方"]),
    ("knowledge/terms.md", ["言い換え", "説明しない語", "抽象的な語の扱い", "英語の用語の添え方", "合成語の分解"]),
]
CHECKS = ["knowledge/terms.md", "knowledge/refdata.md", "knowledge/doc-structure.md"]
DONT = [("knowledge/doc-structure.md", "書かないもの"), ("knowledge/citation.md", "主張を広げない")]
READ_BACK = "steps/check.md"
SOURCES = sorted({f for f, _ in TAKE} | set(CHECKS) | {f for f, _ in DONT} | {READ_BACK})


def source_sha() -> str:
    h = hashlib.sha256()
    for f in SOURCES:
        h.update((CORE / f).read_bytes())
    return h.hexdigest()[:16]


def sections(path: str) -> dict:
    """知識のファイルの「## 」の節を、見出し → 本文（見出しの行を除く）に分ける。コードの囲みの中の見出しは数えない"""
    out, name, buf, fence = {}, None, [], False
    for ln in (CORE / path).read_text(encoding="utf-8").splitlines():
        if ln.startswith("```"):
            fence = not fence
        if not fence and ln.startswith("## "):
            if name:
                out[name] = "\n".join(buf).strip()
            name, buf = ln[3:].strip(), []
        elif name:
            buf.append(ln)
    if name:
        out[name] = "\n".join(buf).strip()
    return out


def take(path: str, name: str) -> str:
    s = sections(path)
    if name not in s:
        sys.exit(f"core/{path} に「## {name}」の節が見つからない。知識の見出しが変わったので、このスクリプトを直す")
    return s[name]


def checklist(path: str) -> str:
    body = take(path, "点検の項目")
    return "\n".join(l for l in body.splitlines() if l.startswith("- "))


def read_back() -> str:
    text = (CORE / READ_BACK).read_text(encoding="utf-8")
    m = re.search(r"^3\. 読み手の立場で読み返す。.*?(?=^4\. )", text, flags=re.S | re.M)
    if not m:
        sys.exit(f"core/{READ_BACK} の進め方の3（読み返し）が見つからない。段のファイルが変わったので、このスクリプトを直す")
    return re.sub(r"^ +- ", "- ", re.sub(r"^3\. ", "", m.group(0).strip()), flags=re.M)


def main():
    body = []
    for path, names in TAKE:
        for name in names:
            body.append(f"### {name}\n\n{take(path, name)}")
    checks = "\n".join(checklist(p) for p in CHECKS)
    dont = "\n\n".join(f"### {name}\n\n{take(p, name)}" for p, name in DONT)

    out = f"""# スライドの文の書き方

<!-- tools/make_writing.py が作る。手で直さない。src-sha={source_sha()} -->

スライドの文を書くときに従う書き方である。プラグインの `core/` の知識のファイル（文書の組み立て・語の規則・辞書・出典の規則）と、点検する段から、スライドの文に要るところを写した。教訓・表現の辞書・概念の辞書の中身は、個人設定に従って読むので、ここには写していない。文の中に出てくる `refdata.md`・`terms.md` などは、写した元の知識のファイルの名前である。

## 書き方

{chr(10).join(chr(10) + b for b in body).strip()}

## しないこと

{dont}

## 書き終えたら確かめること

次の項目を順に確かめる。

{checks}

続けて、次のとおりに読み返す。

{read_back()}
"""
    OUT.write_text(out, encoding="utf-8")
    print(f"{OUT.relative_to(ROOT)} を作った（{len(out.encode())} バイト）")


if __name__ == "__main__":
    main()
