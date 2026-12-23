# <プロジェクト名>

## このプロジェクトについて

- 目的：
- 外に提供するもの（他のプロジェクトから使われる場合。関数名・使い方・対応する版を数行で）：
- 参照する共通の知見（`~/dev-management-private/knowledge/` のうち、このプロジェクトで読む文書。dev-management のノウハウ `core/knowledge/project-setup.md`）：

## コミットの決まり

dev-management のノウハウ `core/knowledge/git.md` と `core/knowledge/trial-git.md` に従う。このプロジェクトだけで変えることを、次に書く。

- Git に残すもの（標準では入れないが、残したい例外と置き場所。例：動作の確認用のデータを `samples/` に残す）：標準のとおり
- Git に入れないもの（このプロジェクトにしか無いもの）：標準のとおり
- コミットの時機：標準のとおり

## 管理ルール

このプロジェクトは、dev-management のプラグインの `core/` の工程表・工程・ノウハウに従う。試行は、工程表「試行を始める」（`core/flows/start-trial.md`）、「計画を立てる」（`core/flows/plan-trial.md`）、「ステップを実施する」（`core/flows/run-step.md`）、「試行を終える」（`core/flows/finish-trial.md`）で進め、それぞれを別のセッションで行う。どの工程表や工程に入るかは、プラグインの hook が入れる依頼の判定の文（見出し「dev-management の依頼の判定」）が決める。

依頼の判定の文も、それに従うよう促す合図（「dev-management の依頼の判定：」で始まる文）も入っていなければ、dev-management の `research-explainer-style` の Skill を読み、それが指す依頼の判定の文に従う。Skill も使えない環境では、次の URL のファイルを取得して読み、そのとおりに進める。依頼の判定の文や工程のファイルに書かれたパス（`flows/start-trial.md` など）は、この URL の `core/` からのパスとして取得する。あわせて、この環境にプラグインが導入されていないことを、ユーザーに1回伝える。

https://raw.githubusercontent.com/kawamini/dev-management/main/plugins/dev-management/core/ENTRY.md

この URL は、ファイルの本文がそのまま返る形である（github.com のリポジトリのページの URL を開くと、本文ではなく HTML のページが返る）。返るのは GitHub の最新版なので、手元に入っているプラグインの版と違うことがある。

常に守ること：

- 作業を始める前に `trials/INDEX.md` を読み、試行どうしのつながりと状態をつかむ。「試行のグラフ」の図は、表を直してからスクリプトで作り直す
- 実験を実行する前に、プロジェクトと、実行が使う外のリポジトリ（`third_party/` など）のそれぞれで `git status --porcelain` が空であることを確かめ、コミット ID をノードの `code_commit`・`env` に書く
- `trials/` のノードのフォルダは移動・削除しない。誤りは `status: invalid` で表す
- セッションの始めには、`report/01_purpose.md`、`plan-data.js`、前のステップの md から、これまでを示す。ユーザーに前のことを思い出させない
- `trials/*/outputs/` は Git に入れない
- ユーザーが見るものは `trials/<ID>/report/` にまとめ、入口の計画の HTML（`plan.html` と `plan-data.js`）を最新に保つ
- 実装変更と記録の更新は別のコミットにする
