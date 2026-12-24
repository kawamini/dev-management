#!/usr/bin/env python3
"""スライドを1ファイルにする道具（single.py）、作り直しの hook、check.py と shoot.py がブラウザを開く前の部分のテスト。
ブラウザもエージェントも動かさない。hook は、hooks/slide.sh に標準入力で JSON を渡して動かす。
使い方：python3 scripts/test/test_slide.py。コミットの直前には、run.py が、これからコミットする中身を環境変数 DEV_MANAGEMENT_PLUGIN で指して動かす
"""
import base64
import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(os.environ.get("DEV_MANAGEMENT_PLUGIN") or pathlib.Path(__file__).resolve().parents[2] / "plugins/dev-management")
TOOLS = ROOT / "core/slide/tools"
sys.path.insert(0, str(TOOLS))
import check  # noqa: E402
import shoot  # noqa: E402
import single  # noqa: E402

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhWpcvQAAAABJRU5ErkJggg==")
KATEX = "https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/"


def slide(common, body="本文", head=""):
    """PARTS.md の「ファイルの外側」の形の HTML。common は、HTML の場所から common/ へのパス"""
    return f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<title>テスト</title>
<link rel="stylesheet" href="{KATEX}katex.min.css">
<script defer src="{KATEX}katex.min.js"></script>
<script defer src="{KATEX}contrib/auto-render.min.js"></script>
<link rel="stylesheet" href="{common}/slides.css">
{head}</head>
<body>
<div id="deck">
<section class="slide">{body}<span class="pg"></span></section>
</div>
<script src="{common}/slides.js"></script>
<script defer src="{common}/phrase.js"></script>
</body>
</html>
"""


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name).resolve()
        self.report = self.dir / "trials" / "T001-x" / "report"
        self.steps = self.report / "steps"
        self.steps.mkdir(parents=True)
        shutil.copytree(ROOT / "core/slide/common", self.report / "common")
        self.src = self.steps / ".src" / "01_a.html"
        self.out = self.steps / "01_a.html"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def edit(self, body="本文", **more):
        return self.write(self.src, slide("../../common", body, **more))

    def text(self, path=None):
        return (path or self.out).read_text(encoding="utf-8")

    def cli(self, *args):
        return subprocess.run([sys.executable, "-B", str(TOOLS / "single.py"), *map(str, args)],
                              capture_output=True, text=True, encoding="utf-8")

    def files(self):
        return sorted(p.relative_to(self.steps).as_posix() for p in self.steps.rglob("*"))


class Make(Case):
    def test_no_external_refs_and_no_katex_without_math(self):
        self.edit()
        r = self.cli(self.src)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertEqual(single.external_refs(self.text()), [])
        self.assertNotIn("KaTeX", self.text())
        self.assertNotIn("cdn.jsdelivr.net", self.text())
        self.assertIn("BudouX", self.text())
        self.assertLess(self.out.stat().st_size, 200_000)

    def test_katex_with_math(self):
        self.edit("式 $x$")
        self.assertEqual(self.cli(self.src).returncode, 0)
        self.assertEqual(single.external_refs(self.text()), [])
        self.assertIn("KaTeX 0.16.11", self.text())
        self.assertIn("data:font/woff2;base64,", self.text())
        self.assertIn("The MIT License", self.text())

    def test_unchanged_is_not_rewritten(self):
        self.edit()
        self.cli(self.src)
        os.utime(self.out, (1000, 1000))
        self.assertIn("変わりなし", self.cli(self.src).stdout)
        self.assertEqual(self.out.stat().st_mtime, 1000)

    def test_failure_keeps_the_previous_file(self):
        self.edit("前の中身")
        self.cli(self.src)
        before, names = self.out.read_bytes(), self.files()
        for body in ('<img src="https://example.com/a.png">', '<img src="../img/none.png">',
                     "<style>@import 'x.css';</style>"):
            self.edit(body)
            r = self.cli(self.src)
            self.assertEqual(r.returncode, 1, body)
            self.assertIn("single.py:", r.stderr)
            self.assertEqual((self.out.read_bytes(), self.files()), (before, names), body)


class Convert(Case):
    def old(self, body):
        return self.write(self.out, slide("../common", body, head="<style>.a{background:url('img/p.png')}</style>\n"))

    def test_relative_paths(self):
        for f in (self.steps / "img/p.png", self.report / "img/q.png"):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(PNG)
        self.old('<img src="img/p.png"><svg><image href="../img/q.png"/><rect fill="url(#g)"/></svg>'
                 '<div class="sk" style="background:url(./img/p.png)"></div><a href="../01_purpose.md">目的</a>')
        r = self.cli("--convert", self.out)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        src = self.text(self.src)
        for part in ('href="../../common/slides.css"', 'src="../../common/slides.js"', 'src="../../common/phrase.js"',
                     'src="../img/p.png"', 'href="../../img/q.png"', 'url(#g)', "url('../img/p.png')",
                     'url(../img/p.png)', '<a href="../01_purpose.md">', f'href="{KATEX}katex.min.css"'):
            self.assertIn(part, src)
        self.assertEqual(single.external_refs(self.text()), [])
        self.assertIn('<a href="../01_purpose.md">', self.text())
        # できた編集用から作り直しても同じになる
        self.assertIn("変わりなし", self.cli(self.src).stdout)

    def test_failure_keeps_the_original(self):
        self.old('<img src="img/none.png">')
        before, names = self.out.read_bytes(), self.files()
        r = self.cli("--convert", self.out)
        self.assertEqual(r.returncode, 1)
        self.assertEqual((self.out.read_bytes(), self.files()), (before, names))

    def test_stops_when_the_source_exists(self):
        self.old("本文")
        self.write(self.src, "先にある")
        before = self.out.read_bytes()
        r = self.cli("--convert", self.out)
        self.assertEqual(r.returncode, 1)
        self.assertIn(".src/ に同じ名前がある", r.stderr)
        self.assertEqual((self.out.read_bytes(), self.text(self.src)), (before, "先にある"))

    def test_single_file_is_not_converted_again(self):
        self.old("本文")
        (self.steps / "img").mkdir()
        (self.steps / "img/p.png").write_bytes(PNG)
        self.assertEqual(self.cli("--convert", self.out).returncode, 0)
        shutil.rmtree(self.src.parent)
        self.assertEqual(self.cli("--convert", self.out).returncode, 1)
        self.assertFalse(self.src.parent.exists())


class Hook(Case):
    def hook(self, tool, tool_input, **more):
        env = {**os.environ, "CLAUDE_PLUGIN_ROOT": str(ROOT), "DEV_MANAGEMENT_TRIAL_LOG": str(self.dir / "log"),
               "PYTHONDONTWRITEBYTECODE": "1"}
        inp = {"session_id": "s1", "cwd": str(self.dir), "tool_name": tool, "tool_input": tool_input, **more}
        r = subprocess.run(["sh", str(ROOT / "hooks/slide.sh")], input=json.dumps(inp, ensure_ascii=False),
                           capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout)["additionalContext"] if r.stdout else ""

    def test_registered(self):
        conf = json.loads((ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))
        matchers = [g["matcher"] for g in conf["hooks"]["PostToolUse"] if any("slide.sh" in h["command"] for h in g["hooks"])]
        self.assertEqual(matchers, ["Write|Edit|MultiEdit"])

    def test_each_tool(self):
        rel = self.src.relative_to(self.dir).as_posix()
        patch = f"*** Begin Patch\n*** Update File: {rel}\n@@\n-a\n+b\n*** End Patch\n"
        cases = [("Edit", {"file_path": str(self.src)}, {}), ("Write", {"file_path": str(self.src)}, {}),
                 ("MultiEdit", {"file_path": str(self.src)}, {"agent_id": "a1"}), ("edit", {"path": str(self.src)}, {}),
                 ("create", {"path": rel}, {}), ("apply_patch", patch, {}), ("apply_patch", {"patch": patch}, {})]
        for i, (tool, tool_input, more) in enumerate(cases):
            self.edit(f"中身{i}番")
            self.assertEqual(self.hook(tool, tool_input, **more), "")
            self.assertIn(f"中身{i}番", self.text(), f"{tool} {tool_input}")

    def test_nothing_outside(self):
        other = self.write(self.steps / "x.html", slide("../common"))
        self.write(self.src.parent / "plain.html", "<p>スライドでない</p>")
        self.write(self.src.parent / "sub" / "deep.html", slide("../../../common"))
        self.edit()
        names = self.files()
        for path in (other, self.src.parent / "plain.html", self.src.parent / "sub" / "deep.html", self.src.parent / "none.html"):
            self.assertEqual(self.hook("Write", {"file_path": str(path)}), "")
        self.assertEqual(self.hook("Read", {"file_path": str(self.src)}), "")
        self.assertEqual(self.files(), names)

    def test_failure_is_told(self):
        self.edit("前")
        self.hook("Write", {"file_path": str(self.src)})
        before = self.out.read_bytes()
        self.edit('<img src="none.png">')
        text = self.hook("Edit", {"file_path": str(self.src)})
        self.assertIn("古いままである", text)
        self.assertIn("none.png", text)
        self.assertEqual(self.out.read_bytes(), before)


class Fake:
    """開いたファイルを覚えるだけのブラウザ"""
    opened = []

    def open_deck(self, html):
        Fake.opened.append(str(pathlib.Path(html).resolve()))
        return 1

    def show(self, k):
        pass

    def js(self, *args):
        return []

    def screenshot(self):
        return PNG

    def close(self):
        pass


class Tools(Case):
    """check.py と shoot.py が、どのファイルを開くか"""

    def run_tool(self, module, path):
        Fake.opened, real = [], module.Browser
        module.Browser = Fake
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = module.main([str(path)]) or 0
        finally:
            module.Browser = real
        return code, Fake.opened

    def test_prepare(self):
        self.edit("一")
        self.assertEqual(single.prepare(str(self.src)), str(self.out))
        self.edit("二")
        self.assertEqual(single.prepare(str(self.out)), str(self.out))
        self.assertIn("二", self.text())
        plain = self.write(self.dir / "forms" / "01.html", slide("../common"))
        before = plain.read_bytes()
        self.assertEqual((single.prepare(str(plain)), plain.read_bytes()), (str(plain), before))

    def test_open_the_single_file(self):
        for module in (check, shoot):
            for path in (self.src, self.out):
                self.edit(f"{module.__name__} {path.parent.name}")
                self.assertEqual(self.run_tool(module, path), (0, [str(self.out)]))
                self.assertIn(f"{module.__name__} {path.parent.name}", self.text())
        self.assertTrue((self.steps / "shots" / "01_a" / "p1.png").is_file())
        self.assertFalse((self.src.parent / "shots").exists())

    def test_stops_when_it_cannot_be_made(self):
        self.edit('<img src="none.png">')
        for module in (check, shoot):
            self.assertEqual(self.run_tool(module, self.src), (1, []))


if __name__ == "__main__":
    unittest.main()
