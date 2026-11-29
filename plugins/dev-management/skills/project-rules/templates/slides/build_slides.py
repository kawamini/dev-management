"""報告資料の元のファイルから、ファイル1つで開ける報告資料を作る。使い方は project-rules の guides/03_slides.md の6節。

- 図の周りの白い余白を切り詰める（図の縁から PAD 画素だけ残す）
- 図を base64 で HTML に埋め込む。HTML だけを別の場所に移しても、図が出る

試行の code/ に写して使う：
  python code/build_slides.py                          # code/slides_src.html → report/03_slides.html
  python code/build_slides.py --src A.html --out B.html
"""
import argparse
import base64
import io
import re
from pathlib import Path

from PIL import Image, ImageChops

HERE = Path(__file__).resolve().parent
PAD = 12          # 切り詰めた後に残す余白（画素）
WHITE_TOL = 8     # これより白に近い画素を余白とみなす


def trim(path: Path) -> bytes:
    if not path.exists():
        raise FileNotFoundError(f"図が見つからない：{path}")
    im = Image.open(path).convert("RGB")
    bg = Image.new("RGB", im.size, (255, 255, 255))
    mask = ImageChops.difference(im, bg).convert("L").point(lambda v: 255 if v > WHITE_TOL else 0)
    box = mask.getbbox()
    if box:
        l, t, r, b = box
        im = im.crop((max(l - PAD, 0), max(t - PAD, 0), min(r + PAD, im.width), min(b + PAD, im.height)))
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, default=HERE / "slides_src.html")
    ap.add_argument("--out", type=Path, default=HERE.parent / "report" / "03_slides.html")
    a = ap.parse_args()

    html = a.src.read_text(encoding="utf-8")

    def embed(m: re.Match) -> str:
        data = trim((a.src.parent / m.group(1)).resolve())
        return 'src="data:image/png;base64,' + base64.b64encode(data).decode() + '"'

    html, n = re.subn(r'src="([^"]+\.png)"', embed, html)
    note = f"<!-- このファイルは build_slides.py が {a.src.name} から作る。直すときは元の方を直す -->\n"
    html = html.replace("<!doctype html>\n", "<!doctype html>\n" + note, 1)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(html, encoding="utf-8")
    print(f"{n} 枚の図を埋め込んだ：{a.out}（{a.out.stat().st_size / 1e6:.1f} MB）")


if __name__ == "__main__":
    main()
