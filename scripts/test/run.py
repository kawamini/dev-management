#!/usr/bin/env python3
"""dev-management のテスト。工程表・工程・ノウハウ・hook が壊れていないかを、エージェントを動かさずに調べる。

使い方
  python3 scripts/test/run.py            今の作業フォルダの中身を調べる
  python3 scripts/test/run.py --staged   これからコミットする中身だけを調べる（コミットの直前に scripts/git-hooks/pre-commit が使う）

調べることは3つある（中身は examine.py。議事録のオンとオフの切り替えは test_gijiroku.py、スライドを1ファイルにする道具は test_slide.py）
1. 壊れていないか：あれば、終了コード 1 で終わる（コミットが止まる）
2. 渡す量が上限に収まるか：known.txt に無いはみ出しがあれば、終了コード 1 で終わる。known.txt にあるものは表示だけする
   （前のコミットを調べて比べる形にしないのは、スクリプトの構成を変えたコミットでは、前の版を調べられないことがあるため）
3. 前のコミットから変えたファイルを、どの工程と工程表が使うか：一覧を出すだけで、止めない。その影響でよいかは、人が見て決める

分からないこと：エージェントが正しい工程表を選ぶか、書いた文が分かりやすいか。
標準ライブラリだけで動く。作業フォルダにも Git の状態にも、何も書かない。
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
PLUGIN = "plugins/dev-management"
WATCHED = ("core/ENTRY.md", "core/ENTRY_CUE.md", "core/flows/", "core/steps/", "core/knowledge/", "core/scripts/", "hooks/")  # 影響の一覧に出すもの


def git(*args, **env):
    r = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, encoding="utf-8", env={**os.environ, **env})
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)}：{r.stderr.strip()}")
    return r.stdout


def export(folder, commit=None):
    """コミットの中身（commit が None なら、これからコミットする中身）を folder に書き出し、プラグインのフォルダを返す"""
    env = {}
    if commit:
        env["GIT_INDEX_FILE"] = str(folder) + ".index"  # 本物のインデックスを変えないよう、仮のものに読み込む
        git("read-tree", commit, **env)
    git("checkout-index", "--all", f"--prefix={folder.as_posix()}/", **env)
    return folder / PLUGIN


def examine(plugin):
    r = subprocess.run([sys.executable, "-B", str(HERE / "examine.py"), str(plugin)], capture_output=True, text=True,
                       encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[-1500:])
    return json.loads(r.stdout)


def unit_tests(plugin, folder):
    """部分ごとのテスト。通らなければ、その内容を返す。これからコミットする中身にテストがあれば、それを使う"""
    broken = []
    for name, title in (("test_gijiroku.py", "議事録のオンとオフの切り替え"), ("test_slide.py", "スライドを1ファイルにする道具")):
        test = folder / name
        r = subprocess.run([sys.executable, "-B", str(test if test.is_file() else HERE / name)], capture_output=True, text=True, encoding="utf-8",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8", "DEV_MANAGEMENT_PLUGIN": str(plugin)})
        if r.returncode:
            broken.append(f"{title}：" + r.stderr.strip()[-1500:])
    return broken


def contents(plugin):
    return {p.relative_to(plugin).as_posix(): p.read_bytes() for p in plugin.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts} if plugin.is_dir() else {}


def known(folder):
    """認めている問題の一覧。コミットする中身に known.txt がまだ無ければ、このスクリプトの隣のものを使う"""
    folder = folder if (folder / "known.txt").is_file() else HERE
    lines = (folder / "known.txt").read_text(encoding="utf-8").splitlines()
    return {x.strip() for x in lines if x.strip() and not x.startswith("#")}


def impact(changed, gone, now):
    """変えたファイルごとに、影響する工程と工程表を1行で書く"""
    lines, total = [], len(now["flows"])
    for path in changed:
        q = path.removeprefix("core/")
        if path.startswith(("hooks/", "core/scripts/")) or q in ("ENTRY.md", "ENTRY_CUE.md"):
            lines.append(f"{path}：全部の工程表")
            continue
        d = now["deps"].get(q)
        if not d:
            if path in gone:
                lines.append(f"{path}：消した")
            continue
        parts = [f"工程 {len(d['steps'])}個"] if d["steps"] else []
        parts.append(f"工程表 {len(d['flows'])}/{total}（{'、'.join(d['flows'])}）" if d["flows"] else "工程表には入っていない")
        if d["outer"]:
            parts.append(f"それを中で使う工程表（{'、'.join(d['outer'])}）")
        lines.append(f"{path}：" + "、".join(parts))
    return lines


def show(title, lines):
    if lines:
        print(f"\n{title}")
        for x in lines:
            print(f"  - {x}")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    staged = "--staged" in sys.argv[1:]
    print("dev-management のテスト（" + ("これからコミットする中身" if staged else "作業フォルダの中身") + "）")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp).resolve()
        plugin = export(tmp / "now") if staged else REPO / PLUGIN
        try:
            now = examine(plugin)
        except Exception as e:
            print(f"\n× 調べている途中で失敗した。core/scripts/ か scripts/test/ の誤りである\n{e}")
            return 1
        now["broken"] += unit_tests(plugin, tmp / "now" / "scripts" / "test" if staged else HERE)
        before, after = contents(export(tmp / "old", "HEAD")), contents(plugin)
        ok = known(tmp / "now" / "scripts" / "test" if staged else HERE)

    added = [o["text"] for o in now["over"] if o["key"] not in ok]
    stay = [o["text"] for o in now["over"] if o["key"] in ok]
    unused = {f"unused|{k}": k for k in now["unused"]}
    fixed = [] if now["broken"] else sorted(ok - {o["key"] for o in now["over"]} - unused.keys())
    changed = [p for p in sorted(before.keys() | after.keys()) if before.get(p) != after.get(p) and p.startswith(WATCHED)]

    show("× 壊れている所", now["broken"])
    show("× hook が渡しきれないもの（文を減らすか、ノウハウを分ける）", added)
    show("前から分かっている、hook が渡しきれないもの（エージェントが自分で開いて読む）", stay)
    show("渡す量が上限に近い工程（文を足すと、渡しきれなくなる）", now["near"])
    show("どの工程も使わないノウハウ", [k for key, k in unused.items() if key not in ok])
    show("直っているので、scripts/test/known.txt から消してよい行", fixed)
    show("この変更が影響する所（これでよいかを確かめる）", impact(changed, before.keys() - after.keys(), now))
    failed = bool(now["broken"] or added)
    print("\n結果：" + ("直す所がある" if failed else "通った"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
