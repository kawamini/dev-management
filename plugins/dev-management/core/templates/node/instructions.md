# T000 指示書

<!--
trials/<ID>/outputs/instructions.md に写して使う（dev-management の工程「指示書を書く」`core/steps/write-instructions.md`）。
実装担当は、会話の履歴を見ずにこの文書だけで作業する。必要なことはすべてここに書く。
-->

## 目的

<!-- ノード本体の目的と同じもの -->

## 読むもの

<!-- ノード本体、report/01_plan.md（あれば）、その試行で使うツールの共通の知見（~/dev-management-private/knowledge/ の文書、プロジェクトの knowledge/）など -->

## 完了条件

<!-- 試行ごとの条件を上に足す。下の既定の項目は消さない -->

-
- 実行の入口を `code/run.sh` にし、これ1本で実行から図と片付けまで終わる（dev-management のノウハウ `core/knowledge/trial-files.md`）
- `run.sh` の最後に、図を出して `outputs/figs/` に置くスクリプトと、片付けのスクリプトを呼ぶ。図の置き方と描き方は dev-management のノウハウ `core/knowledge/trial-report.md` に従う（1グラフ1ファイルのものを必ず作る）
- 片付けは dev-management のノウハウ `core/knowledge/trial-files.md` の「消してよいもの」だけを消し、消したもの（パスと大きさ）と迷って残したものを一覧にして報告する
- ノード本体の結果節に、観測したことだけを書く

## 触ってよい範囲

<!-- 例：trials/<ID>/code/ の新規作成と、scripts/xxx.py の関数 yyy の変更のみ。外のリポジトリは変更しない -->

## 停止条件（止まって報告する）

-
