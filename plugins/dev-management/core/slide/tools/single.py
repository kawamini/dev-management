#!/usr/bin/env python3
"""解説スライドの編集用の HTML から、ほかのファイルもネットも読まない1ファイルの HTML（渡すファイル）を作る。

使い方：
  python3 single.py <.src/ の HTML> …             .src/ の1つ上に、同じ名前の1ファイルの HTML を作る。中身が同じなら書き換えない
  python3 single.py --convert <古い形の HTML> …   common/ を読む HTML を同じフォルダの .src/ に移し、元の場所に1ファイルの HTML を作る
失敗したら、前のファイルを変えずに、終了コード 1 で終わる。標準ライブラリだけを使い、ネットは読まない。
埋め込む道具は、隣の vendor/ にある（KaTeX は MIT License、BudouX は Apache License 2.0）。
"""
import base64
import html
import mimetypes
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

VENDOR = Path(__file__).resolve().parent / 'vendor'
KATEX_CDN = 'https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/'
# phrase.js の中の、BudouX をネットから読み込む行
BUDOUX_IMPORT = re.compile(
    r"^([ \t]*)const \{ loadDefaultJapaneseParser \} = await import\('https://cdn\.jsdelivr\.net/npm/budoux@0\.10\.3/\+esm'\);",
    re.M)
BUDOUX_LOCAL = r"\1const loadDefaultJapaneseParser = () => document.createElement('budoux-ja').parser;"
URL_FUNC = re.compile(r'url\(\s*(["\']?)(.*?)\1\s*\)', re.S)
RESOURCE_ATTRS = ('src', 'href', 'xlink:href', 'poster', 'data', 'srcset')
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}


class Fail(Exception):
    pass


class Tags(HTMLParser):
    """開始タグと終了タグの、元の文字列の中の位置を集める。#deck の中の文に $ があるかも調べる。"""

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.text = text
        self.lines = [0]
        for m in re.finditer('\n', text):
            self.lines.append(m.end())
        self.starts = []        # (開始位置, 終了位置, タグ名, 属性)
        self.ends = []          # (開始位置, 終了位置, タグ名)
        self.stack = []         # 開いている要素の (タグ名, id)
        self.raw = []           # <style> と <script> の中身 (タグ名, 文字列)
        self.deck_has_dollar = False
        self.feed(text)
        self.close()

    def _pos(self):
        line, col = self.getpos()
        return self.lines[line - 1] + col

    def _start(self, tag, attrs, closed):
        begin = self._pos()
        self.starts.append((begin, begin + len(self.get_starttag_text()), tag, dict(attrs)))
        if not closed and tag not in VOID:
            self.stack.append((tag, dict(attrs).get('id')))

    def handle_starttag(self, tag, attrs):
        self._start(tag, attrs, False)

    def handle_startendtag(self, tag, attrs):
        self._start(tag, attrs, True)

    def handle_endtag(self, tag):
        begin = self._pos()
        self.ends.append((begin, self.text.index('>', begin) + 1, tag))
        for k in range(len(self.stack) - 1, -1, -1):
            if self.stack[k][0] == tag:
                del self.stack[k:]
                break

    def handle_data(self, data):
        if self.stack and self.stack[-1][0] in ('style', 'script'):
            self.raw.append((self.stack[-1][0], data))
        elif '$' in data and any(i == 'deck' for _, i in self.stack):
            self.deck_has_dollar = True


def read(path):
    """UTF-8 のテキストを読む。読めなければ Fail"""
    try:
        return path.read_text(encoding='utf-8-sig')
    except FileNotFoundError:
        raise Fail(f'読み込むファイルが無い：{path}')
    except (OSError, UnicodeError) as e:
        raise Fail(f'ファイルを読めない：{path}（{e}）')


def data_uri(path):
    if not path.is_file():
        raise Fail(f'埋め込むファイルが無い：{path}')
    mime = 'font/woff2' if path.suffix == '.woff2' else mimetypes.guess_type(path.name)[0]
    if not mime:
        mime = {'.webp': 'image/webp', '.avif': 'image/avif'}.get(path.suffix.lower())
    if not mime:
        raise Fail(f'種類の分からないファイル：{path}')
    return f'data:{mime};base64,' + base64.b64encode(path.read_bytes()).decode('ascii')


def is_inside(url):
    """HTML の中で完結する参照（SVG の中の #…、data URI）か。"""
    return url.startswith('#') or url.startswith('data:')


def local_path(url, base):
    if re.match(r'[a-zA-Z][a-zA-Z0-9+.-]*:|//', url):
        raise Fail(f'置き換えられない外への参照：{url}')
    return base / unquote(url.split('#')[0].split('?')[0])


def inline_urls(css, base):
    def repl(m):
        url = m.group(2)
        if is_inside(url):
            return m.group(0)
        return f'url({data_uri(local_path(url, base))})'
    return URL_FUNC.sub(repl, css)


def script_tag(js, note=''):
    js = re.sub(r'</(script)', r'<\\/\1', js, flags=re.I)
    return f'<script>\n{note}{js.rstrip()}\n</script>'


def style_tag(css, note=''):
    if re.search(r'</style', css, re.I):
        raise Fail('CSS の中に </style がある')
    return f'<style>\n{note}{css.rstrip()}\n</style>'


def license_comment(title, body):
    body = body.strip().replace('*/', '* /')
    return f'/*! {title}\n\n{body}\n*/\n'


def katex_css():
    css = read(VENDOR / 'katex.min.css')
    css, n = re.subn(r',url\(fonts/[^)]+\.(?:woff|ttf)\) format\("(?:woff|truetype)"\)', '', css)
    if not n:
        raise Fail('katex.min.css の woff と ttf の指定が見つからない')
    note = license_comment('KaTeX 0.16.11（CSS、書体、JavaScript）', read(VENDOR / 'LICENSE'))
    return style_tag(inline_urls(css, VENDOR), note)


def vendor_js(name, note):
    return script_tag(read(VENDOR / name), note)


def build(src):
    text = read(src)
    base = src.parent
    doc = Tags(text)
    use_katex = doc.deck_has_dollar
    edits = []            # (開始位置, 終了位置, 置き換える文字列)
    deferred = {}         # KaTeX の2つと phrase.js。slides.js の後にまとめて置く
    slides_js_end = None

    def whole_line(begin, end):
        """タグだけの行は、行ごと取り除く。"""
        head = text.rfind('\n', 0, begin) + 1
        if not text[head:begin].strip() and text[end:end + 1] == '\n':
            return head, end + 1
        return begin, end

    def script_end(end_of_start):
        for b, e, tag in doc.ends:
            if tag == 'script' and b >= end_of_start:
                return e
        raise Fail('</script> が無い')

    for begin, end, tag, attrs in doc.starts:
        if tag == 'link' and 'stylesheet' in (attrs.get('rel') or ''):
            href = attrs.get('href') or ''
            if href == KATEX_CDN + 'katex.min.css':
                if use_katex:
                    edits.append((begin, end, katex_css()))
                else:
                    edits.append((*whole_line(begin, end), ''))
            else:
                path = local_path(href, base)
                edits.append((begin, end, style_tag(inline_urls(read(path), path.parent))))
        elif tag == 'script' and attrs.get('src'):
            url, close = attrs['src'], script_end(end)
            if url in (KATEX_CDN + 'katex.min.js', KATEX_CDN + 'contrib/auto-render.min.js'):
                edits.append((*whole_line(begin, close), ''))
                if use_katex:
                    deferred[url.rsplit('/', 1)[1]] = vendor_js(url[len(KATEX_CDN):], '/*! KaTeX 0.16.11 — MIT License（全文は上の <style> にある） */\n')
                continue
            path = local_path(url, base)
            js = read(path)
            if path.name == 'phrase.js':
                js, n = BUDOUX_IMPORT.subn(BUDOUX_LOCAL, js)
                if n != 1:
                    raise Fail(f'BudouX を読み込む行が見つからない：{path}')
                deferred['phrase.js'] = script_tag(js)
                edits.append((*whole_line(begin, close), ''))
            elif 'defer' in attrs:
                raise Fail(f'順番の決まっていない defer のスクリプト：{url}')
            else:
                edits.append((begin, close, script_tag(js)))
                if path.name == 'slides.js':
                    slides_js_end = close
        else:
            new = start_tag = text[begin:end]
            if tag != 'a':
                for name in RESOURCE_ATTRS:
                    url = attrs.get(name)
                    if url is None or is_inside(url):
                        continue
                    if name == 'srcset':
                        raise Fail('srcset には対応していない')
                    uri = data_uri(local_path(url, base))
                    new, n = re.subn(r'(?<=\s)' + re.escape(name) + r'\s*=\s*(["\'])' + re.escape(html.escape(url, quote=False)) + r'\1',
                                     lambda m: f'{name}="{uri}"', new)
                    if n != 1:
                        raise Fail(f'属性を置き換えられない：{start_tag[:100]}')
            new = inline_urls(new, base)
            if new != start_tag:
                edits.append((begin, end, new))
            if tag == 'style':
                for b, e, t in doc.ends:
                    if t == 'style' and b >= end:
                        edits.append((end, b, inline_urls(text[end:b], base)))
                        break

    if slides_js_end is None or 'phrase.js' not in deferred:
        raise Fail('slides.js と phrase.js の読み込みが見つからない')
    order = []
    if use_katex:
        order += [deferred['katex.min.js'], deferred['auto-render.min.js']]
    order.append(vendor_js('budoux-ja.min.js', '/*! BudouX 0.10.3 — Copyright 2021 Google LLC — Apache License 2.0（表示はこのスクリプトの末尾） */\n'))
    order.append(deferred['phrase.js'])
    edits.append((slides_js_end, slides_js_end, '\n' + '\n'.join(order)))

    out, last = [], 0
    for begin, end, new in sorted(edits, key=lambda x: (x[0], x[1])):
        if begin < last:
            raise Fail('置き換える範囲が重なった')
        out += [text[last:begin], new]
        last = end
    out.append(text[last:])
    return ''.join(out), use_katex


def external_refs(text):
    """できた HTML に残っている、外を読み込む参照。人が押すリンク <a href> は除く。"""
    doc = Tags(text)
    found = []
    for _, _, tag, attrs in doc.starts:
        for name, value in attrs.items():
            value = value or ''
            if name in RESOURCE_ATTRS and tag != 'a' and not is_inside(value):
                found.append(f'<{tag} {name}="{value[:100]}">')
            found += [f'<{tag} {name}> の url({u[:100]})' for _, u in URL_FUNC.findall(value) if not is_inside(u)]
    for tag, body in doc.raw:
        if tag == 'style':
            body = re.sub(r'/\*.*?\*/', '', body, flags=re.S)
            found += [f'<style> の url({u[:100]})' for _, u in URL_FUNC.findall(body) if not is_inside(u)]
            found += re.findall(r'@import[^;]*', body)
        else:
            found += [m for m in re.findall(r'\bimport\s*\([^)]*\)?|^\s*import\s[^\n]*', body, re.M)]
    return found


def write_atomic(path, data):
    """書きかけのファイルを残さないよう、同じフォルダの一時ファイルに書いてから置き換える"""
    tmp = path.with_name(f'{path.name}.{os.getpid()}.tmp')
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    except OSError as e:
        raise Fail(f'書き込めない：{path}（{e}）')
    finally:
        if tmp.exists():
            tmp.unlink()


def render(src):
    """src から作る1ファイルの HTML の中身と、KaTeX を埋め込んだか。何も書かない"""
    try:
        text, use_katex = build(src)
        left = external_refs(text)
    except (OSError, ValueError, KeyError) as e:
        raise Fail(f'HTML を処理できない：{src}（{type(e).__name__}: {e}）')
    if left:
        raise Fail(f'外への参照が残っている：{src}\n  ' + '\n  '.join(left))
    return text, use_katex


def output_of(src):
    """編集用の HTML に対する、1ファイルの HTML の場所"""
    return src.parent.parent / src.name


def make(src):
    """.src/ の HTML から1ファイルの HTML を作る。(出力の場所, KaTeX を埋め込んだか, 書き換えたか) を返す。
    中身が変わらないときは書き換えない。失敗したら Fail を投げ、前の1ファイルは変えない"""
    src = Path(src).resolve()
    if src.parent.name != '.src':
        raise Fail(f'.src/ の中の HTML を指定する：{src}')
    text, use_katex = render(src)
    out = output_of(src)
    # 改行の形だけの違い（Windows の Git が CRLF にした場合など）では書き換えない
    if out.is_file() and out.read_bytes().replace(b'\r\n', b'\n') == text.encode('utf-8').replace(b'\r\n', b'\n'):
        return out, use_katex, False
    write_atomic(out, text.encode('utf-8'))
    return out, use_katex, True


def is_slide(path):
    """slides.js を読んでいる HTML か"""
    try:
        doc = Tags(read(Path(path)))
    except (Fail, ValueError):
        return False
    return any(tag == 'script' and re.split(r'[?#]', attrs.get('src') or '')[0].rsplit('/', 1)[-1] == 'slides.js'
               for _, _, tag, attrs in doc.starts)


def prepare(path):
    """check.py と shoot.py が開くファイルを決める。path が .src/ の HTML か、同じ名前の HTML が .src/ にある1ファイルの
    HTML なら、1ファイルの方を作り直して、その場所を返す。それ以外は path をそのまま返す。作り直せなければ Fail"""
    full = Path(path).resolve()
    if full.suffix.lower() != '.html':
        return path
    if full.parent.name == '.src':
        return str(make(full)[0])
    src = full.parent / '.src' / full.name
    if src.is_file():
        make(src)
    return path


ATTR = re.compile(r"""(\s)([^\s"'=/<>]+)(?:(\s*=\s*)("[^"]*"|'[^']*'|[^\s"'>]+))?""")


def is_relative(url):
    """書いたファイルの場所からの相対パスか"""
    return bool(url) and not url.startswith(('#', '?', '/', '\\')) and not re.match(r'[a-zA-Z][a-zA-Z0-9+.-]*:', url)


def move_down(text):
    """HTML を1つ下のフォルダに移すときの、中身の直し。読み込むファイルへの相対パスの頭に ../ を足す。
    人が押すリンク <a href> は、1ファイルの HTML（元の場所）にそのまま残るので、変えない"""
    def up(url):
        return '../' + (url[2:] if url.startswith('./') else url) if is_relative(url) else url

    def css(body):
        def repl(m):
            start, end = m.start(2) - m.start(0), m.end(2) - m.start(0)
            return m.group(0)[:start] + up(m.group(2)) + m.group(0)[end:]
        return URL_FUNC.sub(repl, body)

    def start_tag(tag_text, tag):
        def repl(m):
            space, name, eq, value = m.groups()
            if value is None:
                return m.group(0)
            quote = value[0] if value[0] in '"\'' else ''
            raw = value[1:-1] if quote else value
            if name.lower() == 'srcset':
                raise Fail('srcset には対応していない')
            if name.lower() in RESOURCE_ATTRS:
                if tag != 'a':
                    raw = up(raw)
            else:
                raw = css(raw)
            return f'{space}{name}{eq}{quote}{raw}{quote}'
        return ATTR.sub(repl, tag_text)

    doc = Tags(text)
    edits = []
    for begin, end, tag, _ in doc.starts:
        edits.append((begin, end, start_tag(text[begin:end], tag)))
        if tag == 'style':
            for b, _, t in doc.ends:
                if t == 'style' and b >= end:
                    edits.append((end, b, css(text[end:b])))
                    break
    out, last = [], 0
    for begin, end, new in sorted(edits, key=lambda x: (x[0], x[1])):
        out += [text[last:begin], new]
        last = end
    return ''.join(out) + text[last:]


def convert(path):
    """common/ を読む古い形の HTML を .src/ に移して参照を直し、元の場所に1ファイルの HTML を作る。
    元の場所を置き換えるのは最後の1回だけなので、途中で失敗しても元の HTML は元のまま残る。(出力の場所, KaTeX) を返す"""
    path = Path(path).resolve()
    if path.parent.name == '.src':
        raise Fail(f'.src/ の中の HTML は変換しない：{path}')
    if not path.is_file():
        raise Fail(f'ファイルが無い：{path}')
    src = path.parent / '.src' / path.name
    if src.exists():
        raise Fail(f'.src/ に同じ名前がある：{src}')
    if not is_slide(path):
        raise Fail(f'slides.js を読んでいないので、古い形のスライドではない：{path}')
    try:
        # 改行の形と BOM は、元のまま残す
        moved = move_down(path.read_bytes().decode('utf-8'))
    except (OSError, ValueError) as e:
        raise Fail(f'HTML を処理できない：{path}（{e}）')
    made_dir = not src.parent.exists()
    done = False
    try:
        try:
            src.parent.mkdir(exist_ok=True)
        except OSError as e:
            raise Fail(f'フォルダを作れない：{src.parent}（{e}）')
        write_atomic(src, moved.encode('utf-8'))
        text, use_katex = render(src)
        write_atomic(path, text.encode('utf-8'))
        done = True
    finally:
        if not done:
            if src.is_file():
                src.unlink()
            if made_dir and src.parent.is_dir() and not any(src.parent.iterdir()):
                src.parent.rmdir()
    return path, use_katex


def main(args):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    converting = args[:1] == ['--convert']
    if converting:
        args = args[1:]
    if not args or any(a.startswith('--') for a in args):
        print(__doc__, file=sys.stderr)
        return 2
    failed = False
    for arg in args:
        try:
            if converting:
                out, use_katex = convert(arg)
                note = '変換した'
            else:
                out, use_katex, changed = make(arg)
                note = '作り直した' if changed else '変わりなし'
        except Fail as e:
            print(f'single.py: {e}', file=sys.stderr)
            failed = True
            continue
        print(f'{out.name}\t{note}\t{out.stat().st_size} バイト\tKaTeX {"あり" if use_katex else "なし"}')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
