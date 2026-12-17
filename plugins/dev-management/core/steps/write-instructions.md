# 工程：指示書を書く

実装・実行の担当に渡す `outputs/instructions.md` を書く工程。担当がサブエージェントでも、この会話でも書く。

| 項目 | 中身 |
|---|---|
| 受け取るもの | ノード本体、`report/01_plan.md` |
| 出すもの | `trials/<ID>/outputs/instructions.md`（ひな形 `templates/node/instructions.md`） |
| 使うノウハウ | `knowledge/trial-plan.md`、`knowledge/trial-files.md` |
| 終わる条件 | 目的・読むもの・完了条件・触ってよい範囲・停止条件が埋まった |
| 出口 | `書けた` |

## 進め方

1. ひな形を `outputs/instructions.md` に写す
2. 各節を埋める（`trial-plan.md` の「instructions.md」）。完了条件は、ひな形の既定の項目を残し、試行ごとの条件を上に足す
3. 書いたら、ユーザーに、ノード本体・`01_plan.md`・決めたことのスライドのパスを伝え、実行を頼まれるのを待つ

## 出口

- `書けた`：指示書ができた
