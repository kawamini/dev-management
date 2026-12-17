# <プロジェクト名>

## このプロジェクトについて

- 目的：
- 外に提供するもの（他のプロジェクトから使われる場合。関数名・使い方・対応する版を数行で）：
- 参照する共通の知見（`~/dev-management-private/knowledge/` のうち、このプロジェクトで読む文書。dev-management の知識 `core/knowledge/project-setup.md`）：

## 管理ルール

このプロジェクトは、dev-management のプラグインの `core/` の流れ・段・知識に従う。試行を始めるときは流れ「試行を始める」（`core/flows/start-trial.md`）、実行するときは流れ「試行を実行する」（`core/flows/run-trial.md`）に入る。どの流れや段に入るかは、プラグインの hook が発言のたびに入れる入口の文（見出し「dev-management の入口」）が決める。

発言に入口の文が入っていなければ、dev-management の `research-explainer-style` の Skill を読み、それが指す入口の文に従う。Skill も使えない環境では、次の URL のファイルを取得して読み、そのとおりに進める。入口の文や段のファイルに書かれたパス（`flows/start-trial.md` など）は、この URL の `core/` からのパスとして取得する。あわせて、この環境にプラグインが導入されていないことを、ユーザーに1回伝える。

https://raw.githubusercontent.com/kawamini/dev-management/main/plugins/dev-management/core/ENTRY.md

この URL は、ファイルの本文がそのまま返る形である（github.com のリポジトリのページの URL を開くと、本文ではなく HTML のページが返る）。返るのは GitHub の最新版なので、手元に入っているプラグインの版と違うことがある。

常に守ること：

- 作業を始める前に `trials/INDEX.md` を読む
- 実験を実行する前に、プロジェクトと、実行が使う外のリポジトリ（`third_party/` など）のそれぞれで `git status --porcelain` が空であることを確かめ、コミット ID をノードの `code_commit`・`env` に書く
- `trials/` のノードのフォルダは移動・削除しない。誤りは `status: invalid` で表す
- `trials/*/outputs/` は Git に入れない
- ユーザーが見るものは `trials/<ID>/report/` にまとめ、入口の `00_summary.md` を最新に保つ
- 実装変更と記録の更新は別のコミットにする
