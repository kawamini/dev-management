"""shoot.py と check.py が使う、Firefox を外から動かす部分。

geckodriver（Firefox を外から動かすプログラム）を起動し、画面の外で Firefox を開く。
ページを表示する範囲は 1306 × 735 にする（1280 × 720 のスライドが、ほぼ等倍で入る大きさ）。
"""
import json, os, re, socket, subprocess, time, urllib.request

W, H = 1306, 735


class Browser:
    def __init__(self):
        s = socket.socket(); s.bind(("127.0.0.1", 0)); self.port = s.getsockname()[1]; s.close()
        self.proc = subprocess.Popen(["geckodriver", "--port", str(self.port)],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            try:
                self._req("GET", "/status"); break
            except Exception:
                time.sleep(0.2)
        sid = self._req("POST", "/session", {"capabilities": {"alwaysMatch": {
            "moz:firefoxOptions": {"args": ["-headless"]}}}})["sessionId"]
        self.base = f"/session/{sid}"
        # 窓の枠の分を足して、ページを表示する範囲を W × H にする
        self._req("POST", self.base + "/window/rect", {"width": W, "height": H})
        self.open_url("about:blank")
        iw, ih = self.js("return [innerWidth, innerHeight];")
        self._req("POST", self.base + "/window/rect", {"width": 2 * W - iw, "height": 2 * H - ih})

    def _req(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, method=method,
                                   headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=60) as f:
            return json.loads(f.read())["value"]

    def open_url(self, url):
        self._req("POST", self.base + "/url", {"url": url})

    def js(self, script, *args):
        return self._req("POST", self.base + "/execute/sync", {"script": script, "args": list(args)})

    def open_deck(self, html):
        """スライドの HTML を開き、数式の描画と改行の処理が終わるまで待つ。ページ数を返す"""
        self.open_url("file://" + os.path.realpath(html) + "#1")
        for _ in range(100):
            if self.js("return document.body.innerText.includes('\\u200b') || !!document.querySelector('.nophrase');"):
                break
            time.sleep(0.1)
        time.sleep(0.3)
        return self.js("return document.querySelectorAll('.slide').length;")

    def show(self, k):
        """k ページ目（1 から数える）を表示する"""
        self.js("location.hash = '#' + arguments[0]; window.dispatchEvent(new HashChangeEvent('hashchange'));", k)
        time.sleep(0.15)

    def screenshot(self):
        import base64
        return base64.b64decode(self._req("GET", self.base + "/screenshot"))

    def close(self):
        try:
            self._req("DELETE", self.base)
        finally:
            self.proc.terminate()
