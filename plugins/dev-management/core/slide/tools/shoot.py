#!/usr/bin/env python3
"""スライドの各ページを画像にする（確かめ用）。

使い方：python3 <core の場所>/slide/tools/shoot.py <ファイル>.html [...]
画像は、エージェントが確かめるためのもので、ユーザーは見ない。置き場は次のとおり。
- 試行の report/ の中の HTML：その試行の outputs/shots/<ファイル名>/p<番号>.png（Git に入らない）
- それ以外（形のフォルダの例など）：HTML と同じフォルダの shots/<ファイル名>/p<番号>.png（.gitignore で外す）

数式の描画と、語のかたまりの境目で折り返す処理が終わるのを待ってから撮る。
そのため、ブラウザで開いたときと同じ位置で改行される。
編集用の HTML（.src/ の中）か、編集用がある1ファイルの HTML を渡すと、始めに1ファイルの方を作り直して（single.py）、そちらを撮る。
画像の置き場は、1ファイルの HTML を渡したときと同じである。
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _gecko import Browser
from single import Fail, prepare


def shots_dir(html, name):
    d = os.path.dirname(html)
    if os.path.basename(d) == "report" and os.path.basename(os.path.dirname(os.path.dirname(d))) == "trials":
        return os.path.join(os.path.dirname(d), "outputs", "shots", name)
    return os.path.join(d, "shots", name)


def main(paths):
    try:
        paths = [prepare(p) for p in paths]
    except Fail as e:
        print(f"1ファイルの HTML を作り直せないので、撮らない：{e}", file=sys.stderr)
        return 1
    b = Browser()
    try:
        for p in paths:
            html = os.path.realpath(p)
            name = os.path.splitext(os.path.basename(html))[0]
            out = shots_dir(html, name)
            os.makedirs(out, exist_ok=True)
            for f in os.listdir(out):
                if re.fullmatch(r"p\d+\.png", f):
                    os.remove(os.path.join(out, f))
            n = b.open_deck(html)
            for k in range(1, n + 1):
                b.show(k)
                open(os.path.join(out, f"p{k}.png"), "wb").write(b.screenshot())
            print(f"{n} ページ：{out}")
    finally:
        b.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
