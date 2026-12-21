# 工程：計画の HTML を作る

合意したステップの一覧から、試行の入口である計画の HTML を作る工程。

| 項目 | 中身 |
|---|---|
| 受け取るもの | `report/01_purpose.md`。合意したステップの一覧 |
| 出すもの | `trials/<ID>/report/plan.html`（ひな形を写したもの）と `report/plan-data.js`。ユーザーへ：`plan.html` のパスと、ブラウザでの開き方 |
| 使うノウハウ | `knowledge/plan-page.md` |
| 終わる条件 | `plan.html` と `plan-data.js` ができ、ブラウザで開いて表示されることを確かめた |
| 出口 | `作った` |

## 進め方

1. ひな形 `templates/node/report/plan.html` を `report/plan.html` に写す。書き換えない
2. ひな形 `templates/node/report/plan-data.js` を `report/plan-data.js` に写し、項目を埋める（`plan-page.md` の「データの項目」と「書く時機」の、計画を立てたとき）
3. ブラウザで開いて表示されることを確かめる。ヘッドレスのブラウザがあれば画像に撮って見る。無ければ、`node -e` などで `plan-data.js` が JavaScript として読めることだけを確かめる
4. ユーザーに、`plan.html` のパスと開き方を伝える

## 出口

- `作った`：計画の HTML ができた
