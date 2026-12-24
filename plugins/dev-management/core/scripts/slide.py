#!/usr/bin/env python3
"""スライドの編集用の HTML（.src/ の直下）をエージェントが書き換えた後に、1ファイルの HTML を作り直す部分（hooks/slide.sh）。
作る中身は core/slide/tools/single.py にある。サブエージェントの中で書いたときも動く（スライドはサブエージェントが作る）。
うまくいったときは何も渡さず、作り直せなかったときだけ、原因を短く渡す。
"""
import json
import os
import pathlib
import sys

from harness import WRITE_TOOLS, _files, context_output

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "slide" / "tools"))
LIMIT = 600  # 渡す原因の文の長さの上限


def on_write(data):
    """書いたファイルのうち、スライドの編集用の HTML を作り直す。作り直せなかったものを知らせる文を返す。無ければ空"""
    if data.get("tool_name") not in WRITE_TOOLS:
        return ""
    cwd = pathlib.Path(data.get("cwd") or os.getcwd())
    failures = []
    for _, name in _files(data["tool_name"], data.get("tool_input")):
        path = (cwd / name).resolve()
        if path.parent.name != ".src" or path.suffix.lower() != ".html" or not path.is_file():
            continue
        import single
        if not single.is_slide(path):
            continue
        try:
            single.make(path)
        except Exception as e:
            if not isinstance(e, single.Fail):
                import trial_log
                trial_log.error("slide", data)
            cause = str(e) if len(str(e)) <= LIMIT else str(e)[:LIMIT] + "…"
            out = single.output_of(path)
            state = "古いままである" if out.is_file() else "まだできていない"
            failures.append(f"スライドの1ファイルの HTML を作り直せなかった。`{out}` は{state}。原因を直す。\n原因：{cause}")
    return "\n\n".join(failures)


def main():
    """hook の入口。何が起きても、エージェントの作業は止めない"""
    data = {}
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        text = on_write(data)
        if text:
            sys.stdout.buffer.write(context_output("PostToolUse", text).encode("utf-8"))
    except Exception:
        import trial_log
        trial_log.error("slide", data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
