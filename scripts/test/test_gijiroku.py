#!/usr/bin/env python3
"""議事録のオンとオフのうち、hook だけで決まることのテスト。エージェントは動かさない。
hook と同じ呼び方（hooks/entry.sh に、標準入力で JSON を渡す）で動かす。
使い方：python3 scripts/test/test_gijiroku.py。コミットの直前には、run.py が、これからコミットする中身を環境変数 DEV_MANAGEMENT_PLUGIN で指して動かす
"""
import json
import os
import pathlib
import re
import shlex
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(os.environ.get("DEV_MANAGEMENT_PLUGIN") or pathlib.Path(__file__).resolve().parents[2] / "plugins/dev-management")
sys.path.insert(0, str(ROOT / "core/scripts"))
from gijiroku import ASK  # noqa: E402
ASK_LINE = "**この会話の議事録を残しますか？**"


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name).resolve()
        self.cwd = self.dir / "project"
        self.cwd.mkdir()
        self.data = self.dir / "data"

    def tearDown(self):
        self.tmp.cleanup()

    def hook(self, event="", sid="s1", **more):
        env = {**os.environ, "CLAUDE_PLUGIN_ROOT": str(ROOT), "CLAUDE_PLUGIN_DATA": str(self.data),
               "DEV_MANAGEMENT_TRIAL_LOG": str(self.dir / "log"), "TMPDIR": str(self.dir), "PYTHONDONTWRITEBYTECODE": "1"}
        inp = {"session_id": sid, "cwd": str(self.cwd), "transcript_path": f"/x/.claude/projects/p/{sid}.jsonl", **more}
        r = subprocess.run(["sh", str(ROOT / "hooks/entry.sh"), *([event] if event else [])], input=json.dumps(inp),
                           capture_output=True, text=True, env=env)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout)["additionalContext"] if r.stdout else ""

    def say(self, prompt, sid="s1", **more):
        """発言を送り、合図の後に足された文を返す"""
        text = self.hook(sid=sid, prompt=prompt, **more)
        cue = (ROOT / "core/ENTRY_CUE.md").read_text(encoding="utf-8").replace("{{ROOT}}", str(ROOT))
        self.assertTrue(text.startswith(cue))
        return text[len(cue):].strip()

    def state(self, sid="s1"):
        return json.loads((self.data / "gijiroku" / f"{sid}.json").read_text(encoding="utf-8"))

    def run_command(self, text, act, path=None):
        """渡された文の中のコマンドを、そのまま動かす"""
        line = next(ln.strip() for ln in text.splitlines() if re.search(rf"\.json'? {act}\b", ln) and ln.startswith("    "))
        if path is not None:
            line = re.sub(r"<[^>]*>", lambda _: shlex.quote(str(path)), line)
        return subprocess.run(line, shell=True, capture_output=True, text=True, cwd=self.cwd)

    def wrote(self, path, tool="Write", sid="s1", **more):
        """エージェントが道具でファイルを書いた後の hook を、hooks.json のとおりに動かす。文を渡さないことも確かめる"""
        groups = json.loads((ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]["PostToolUse"]
        self.assertTrue(any(re.fullmatch(g["matcher"], tool) and "gijiroku.sh" in g["hooks"][0]["command"] for g in groups))
        env = {**os.environ, "CLAUDE_PLUGIN_ROOT": str(ROOT), "CLAUDE_PLUGIN_DATA": str(self.data), "PYTHONDONTWRITEBYTECODE": "1"}
        inp = {"session_id": sid, "cwd": str(self.cwd), "tool_name": tool, "tool_input": {"file_path": str(path)}, **more}
        r = subprocess.run(["sh", str(ROOT / "hooks/gijiroku.sh")], input=json.dumps(inp), capture_output=True, text=True, env=env)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))

    def minutes(self, n=1, name=None):
        f = self.cwd / "discuss_wip" / "話題 A" / (name or f"議事録{n}.md")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("x", encoding="utf-8")
        return f


class Ask(Case):
    def test_asks_only_once(self):
        first = self.say("こんにちは")
        self.assertIn(ASK, first)
        self.assertEqual([self.say("次"), self.say("その次")], ["", ""])
        self.assertEqual(self.state()["state"], "asked")

    def test_no_ask_when_the_first_prompt_switches(self):
        for sid, word, st in (("a", "議事録オン", "on"), ("b", "議事録オフ", "off")):
            text = self.say(word, sid)
            self.assertNotIn(ASK_LINE, text)
            self.assertEqual(self.state(sid)["state"], st)
            self.assertIn(".json off", text)  # 後で、自由な言葉で切り替えられる

    def test_continue(self):
        for name in ("議事録1.md", "記録.md"):
            text = self.say("前の続き", name)
            f = self.minutes(name=name)
            r = self.run_command(text, "continue", f)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(self.say("次", name), f"議事録：オン（`discuss_wip/話題 A/{name}`）")


class Switch(Case):
    ON = ["議事録オン", "議事録オン。続けて", "  議事録オン", "用件です\n議事録オン\n続き", "議事録オン 次へ", "議事録オン！", "議事録オン\r\n次へ",
          "/dev-management:gijiroku-on", "/dev-management:gijiroku-on 次へ", "<ide_opened_file>a.md を開いた</ide_opened_file>\n議事録オン",
          'The user explicitly invoked the "/dev-management:gijiroku-on" skill.\n\n# 議事録をオンにする', "議事録オフ\n議事録オン"]
    NOT = ["議事録オンにした会話では、どうなる？", "この会話は議事録オンですか", "「議事録オン」と書くと？", "議事録オンライン", "議事録オン？",
           "/dev-management:gijiroku-online", "コマンド /dev-management:gijiroku-on とは", "議事録", "<ide_selection>\n議事録オン\n</ide_selection>\nこれは何？",
           '<pasted_content id="1">\n議事録オン\n</pasted_content id="1">\nこれは何？', ""]

    def test_on(self):
        for i, p in enumerate(self.ON):
            self.say("始め", f"n{i}")
            self.assertIn("オンに切り替わった", self.say(p, f"n{i}"), p)
            self.assertEqual(self.state(f"n{i}")["state"], "on", p)

    def test_off(self):
        for i, p in enumerate(self.ON[:-1]):
            self.say("議事録オン", f"f{i}")
            p = p.replace("オン", "オフ").replace("gijiroku-on", "gijiroku-off")
            self.assertIn("オフに切り替わった", self.say(p, f"f{i}"), p)
            self.assertEqual(self.say("次", f"f{i}"), "", p)

    def test_mention_does_not_switch(self):
        self.say("始め")
        for p in self.NOT:
            self.assertEqual(self.say(p), "", p)
            self.assertEqual(self.state()["state"], "asked", p)


class Flow(Case):
    def test_on_off_on(self):
        self.say("始め")
        text = self.say("議事録オン")
        self.assertIn("会話の最初からすべて含める", text)
        self.assertNotIn("要約されている", text)
        self.assertNotIn("gijiroku.py", text)  # 場所を書き込む命令は渡さない
        self.assertIn("まだ覚えていない", self.say("作る前"))
        one = self.minutes(1)
        self.wrote(one)
        cue = "議事録：オン（`discuss_wip/話題 A/議事録1.md`）"
        self.assertEqual([self.say("次"), self.say("議事録オン")], [cue, cue])  # オンの間にもう一度書いても、数えない
        self.assertIn("消さずにそのまま残す", self.say("議事録オフ"))
        self.assertIn("すでにオフ", self.say("議事録オフ"))
        self.assertEqual(self.say("次"), "")
        text = self.say("議事録オン")
        self.assertIn("2回目", text)
        self.assertIn("議事録1.md` には書き足さず", text)
        self.assertNotIn("会話の最初からすべて", text)
        self.assertEqual(self.state()["path"], "")
        self.wrote(self.minutes(2))
        self.assertIn("議事録2.md", self.say("次"))
        self.assertTrue(one.is_file())

    def test_free_words(self):
        text = self.say("始め")
        r = self.run_command(text, "on")
        self.assertIn("オンに切り替わった", r.stdout)
        self.wrote(self.minutes(1))
        self.assertIn("議事録1.md", self.say("次"))
        self.assertIn("オフに切り替わった", self.run_command(text, "off").stdout)
        self.assertEqual(self.say("次"), "")
        self.assertIn("2回目", self.run_command(text, "on").stdout)

    def test_which_writes_are_remembered(self):
        self.say("始め")
        one, two, old = self.minutes(1), self.minutes(2), self.minutes(name="記録.md")
        self.wrote(one)
        self.assertEqual(self.state().get("path", ""), "")  # オンでない間は覚えない
        self.say("議事録オン")
        other = self.cwd / "議事録1.md"
        other.write_text("x", encoding="utf-8")
        report = self.minutes(name="報告資料.md")
        for p in (other, report, self.cwd / "discuss_wip/話題 A/議事録9.md"):
            self.wrote(p)  # 置き場所が違う、名前が違う、ファイルが無い
        self.wrote(one, agent_id="a1")
        self.wrote(one, sid="s2")
        self.assertEqual(self.state()["path"], "")
        self.wrote(one, "Edit")
        self.assertEqual(self.state()["path"], str(one))
        self.wrote(two, "Edit")
        self.assertEqual(self.state()["path"], str(one))  # ほかの議事録を1か所直しただけでは、覚え直さない
        self.wrote(two)
        self.assertEqual(self.state()["path"], str(two))
        self.say("議事録オフ")
        self.wrote(one)
        self.assertEqual(self.state()["path"], "")
        self.say("議事録オン")
        self.wrote(old, "Edit")
        self.assertEqual(self.state()["path"], str(old))

    def test_compact(self):
        self.say("始め")
        self.assertEqual(self.hook("PreCompact", trigger="manual"), "")
        full = self.hook("SessionStart", source="compact")
        self.assertNotIn("議事録：オン（`", full.split("## 問い4")[1].split("# ")[-1][-600:])
        self.assertIn(".json on", full)
        text = self.say("議事録オン")
        self.assertIn("途中で要約されている", text)
        self.assertIn("/x/.claude/projects/p/s1.jsonl", text)
        self.wrote(self.minutes(1))
        self.hook("PreCompact", trigger="auto")
        self.assertIn("議事録：オン（`discuss_wip/話題 A/議事録1.md`）", self.hook("SessionStart", source="compact"))
        self.assertEqual(self.say("次"), "議事録：オン（`discuss_wip/話題 A/議事録1.md`）")

    def test_other_session(self):
        self.say("議事録オン", "s1")
        self.assertIn(ASK_LINE, self.say("始め", "s2"))
        self.assertEqual(self.say("次", "s2"), "")
        self.assertEqual((self.state("s1")["state"], self.state("s2")["state"]), ("on", "asked"))

    def test_subagent(self):
        self.assertEqual(self.say("議事録オン", agent_id="a1"), "")
        self.assertFalse((self.data / "gijiroku").exists())


class Trouble(Case):
    def test_unwritable(self):
        self.data.write_text("フォルダではない", encoding="utf-8")
        self.assertEqual(self.say("始め"), "")
        self.assertIn("保存できなかった", self.say("議事録オン"))

    def test_broken_state(self):
        self.say("始め")
        (self.data / "gijiroku" / "s1.json").write_text("{", encoding="utf-8")
        self.assertEqual(self.say("次"), "")
        self.assertIn("オンに切り替わった", self.say("議事録オン"))

    def test_copilot(self):
        """Copilot は、会話の全文のパスを渡さない。最初の発言には、依頼の判定の全文の後に、尋ねる文が入る"""
        text = self.hook(prompt="始め", transcript_path=None)
        self.assertIn("## 問い4", text)
        self.assertIn(ASK_LINE, text)
        text = self.hook(prompt="次", transcript_path=None)
        self.assertNotIn(ASK_LINE, text)
        self.assertNotIn(".json on", text)
        self.hook("PreCompact", trigger="manual", transcript_path=None)
        text = self.hook(prompt="要約の後", transcript_path=None)  # 全文と一緒に、切り替えのコマンドを入れ直す
        self.assertIn("## 問い4", text)
        self.assertIn(".json on", text)
        self.assertNotIn(ASK_LINE, text)
        self.assertNotIn(".json on", self.hook(prompt="次", transcript_path=None))
        self.assertIn("途中で要約されている", self.hook(prompt="議事録オン", transcript_path=None))


if __name__ == "__main__":
    unittest.main()
