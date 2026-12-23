# 工程：入口と台帳を更新する

試行を終えるときに、試行の入口（計画の HTML）、共通の知見、プロジェクトの台帳を最新にする工程。

| 項目 | 中身 |
|---|---|
| 受け取るもの | 結果を記録したノード。書いた `02_results.md` と `03_slides.html` |
| 出すもの | `report/plan-data.js`、`trials/INDEX.md` の更新。あれば共通の知見への書き足し |
| 使うノウハウ | `knowledge/plan-page.md`、`knowledge/trial-index.md` |
| 終わる条件 | 入口と台帳を更新した |
| 出口 | `した` |

## 進め方

1. `plan-data.js` の `status` と `updated` を最新にする（`plan-page.md` の「書く時機」の、試行を終えたとき）
2. ほかの試行でも効くツールの知見が分かったら、`AGENTS.md` の「参照する共通の知見」の文書に書き足す。読むだけの PC（`~/dev-management-private/.read-only` がある PC）では、プロジェクトの `knowledge/` に書く
3. `trials/INDEX.md` の「試行の一覧」の状態と「分かったこと」、レビュー待ちを直し、図を作り直す
4. ユーザーに、`plan.html`・`02_results.md`・`03_slides.html` のパスと、結論を伝える

## 出口

- `した`：更新した
