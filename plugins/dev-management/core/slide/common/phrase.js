// 数式の描画と、語のかたまりの境目でだけ折り返す処理。報告資料のひな形から写した。file:// で開いても動くように、module ではなく普通のスクリプトにしてある
(async () => {
// 数式を先に描き、その後で、数式の外の文に、語のかたまりの境目（折り返してよい位置）を入れる。
const ZWSP = String.fromCharCode(0x200b);   // 幅の無い区切り：ここで折り返してよい
const NBSP = String.fromCharCode(0x00a0);   // 折り返さない空白
const WJ = String.fromCharCode(0x2060);     // 幅の無い、折り返しを禁じる文字
if (window.renderMathInElement) renderMathInElement(document.body, {
  delimiters: [{left: '$$', right: '$$', display: true}, {left: '$', right: '$', display: false}],
  throwOnError: false
});
try {
  const { loadDefaultJapaneseParser } = await import('https://cdn.jsdelivr.net/npm/budoux@0.10.3/+esm');
  const parser = loadDefaultJapaneseParser();
  const J = '[\\u3040-\\u30ff\\u4e00-\\u9fff]';
  const hasJ = new RegExp(J);
  const walker = document.createTreeWalker(document.getElementById('deck'), NodeFilter.SHOW_TEXT, {
    acceptNode: n => (n.parentElement.closest('.katex, script, style') || !hasJ.test(n.nodeValue))
      ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT
  });
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  // 数と単位の間（「1% 未満」）、英字と和文の間（「A と B」）、座標の組の中（「(2, 0)」）の空白では折り返さない
  const glue = new RegExp(`(?<=${J}|[\\d%)）]) (?=\\S)|(?<=\\S) (?=${J})|(?<=\\d), (?=[−\\-\\d])`, 'g');
  const range = /(?<=[\d.])〜(?=[\d−\-+])/g;   // 「1〜32」の〜の前後でも折り返さない
  nodes.forEach(n => {
    const s = n.nodeValue.replace(glue, m => m.replace(' ', NBSP)).replace(range, WJ + '〜' + WJ);
    // BudouX が区切りを入れた位置の空白は、普通の空白に戻す（行頭に空白が残らないように）
    n.nodeValue = parser.parse(s).join(ZWSP).split(ZWSP + NBSP).join(' ').split(NBSP + ZWSP).join(' ')
      .replace(/\u200b(?=[，．、。）」』：・])/g, '').replace(/(?<=[（「『])\u200b/g, '');   // 句読点・閉じ括弧の前と、開き括弧の後では折り返さない
  });
} catch (e) {
  document.querySelectorAll('.slide').forEach(s => s.classList.add('nophrase'));
}

})();
