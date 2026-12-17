// ページ送り（← → キー、クリック）と、画面に合わせた拡大縮小。報告資料のひな形から写した
(function () {
  const slides = Array.from(document.querySelectorAll('.slide'));
  let i = 0;
  slides.forEach((s, k) => { const p = s.querySelector('.pg'); if (p) p.textContent = (k + 1) + ' / ' + slides.length; });
  function fit() {
    const sc = Math.min(window.innerWidth / 1280, window.innerHeight / 720) * 0.98;
    slides.forEach(s => s.style.transform = 'scale(' + sc + ')');
  }
  function show(n) {
    i = Math.max(0, Math.min(slides.length - 1, n));
    slides.forEach((s, k) => s.classList.toggle('active', k === i));
    try { history.replaceState(null, '', '#' + (i + 1)); } catch (e) {}
  }
  document.addEventListener('keydown', e => {
    if (['ArrowRight', 'PageDown', ' '].includes(e.key)) { e.preventDefault(); show(i + 1); }
    if (['ArrowLeft', 'PageUp'].includes(e.key)) { e.preventDefault(); show(i - 1); }
    if (e.key === 'Home') show(0);
    if (e.key === 'End') show(slides.length - 1);
  });
  document.getElementById('deck').addEventListener('click', e => show(e.clientX > window.innerWidth / 2 ? i + 1 : i - 1));
  // 図の余白を削る：SVG の描画範囲を、中身が実際に描かれている範囲に合わせる。図が箱の幅いっぱいまで大きく描かれる
  slides.forEach(s => {
    const was = s.style.display; s.style.display = 'flex';
    s.querySelectorAll('.svgfig svg').forEach(svg => {
      try { const b = svg.getBBox(), m = 10;
        if (b.width > 0) svg.setAttribute('viewBox', [b.x - m, b.y - m, b.width + 2 * m, b.height + 2 * m].join(' ')); } catch (e) {}
    });
    s.style.display = was;
  });
  window.addEventListener('resize', fit);
  window.addEventListener('hashchange', () => show((parseInt(location.hash.slice(1), 10) || 1) - 1));
  fit();
  show((parseInt(location.hash.slice(1), 10) || 1) - 1);
})();
