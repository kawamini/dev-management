# 工程：試行を新しい形に移す

古い形の試行を、目的・計画の HTML・ステップの md で進む形に移す工程。古い形の試行は、計画を `report/01_plan.md` に、状態と結論を `report/00_summary.md` に書いている。工程表「計画を立てる」「ステップを実施する」「試行を終える」は、計画の HTML とステップの md を読んで進むので、古い形のままの途中の試行は、これらの工程表では続けられない。工程表には入れず、依頼の判定の問い2 から指す。

試行のファイルは、プロジェクトのリポジトリの `trials/` にあり、ノードを作るときにひな形を写して作る。dev-management のひな形を変えても、写した後のファイルは変わらない。そのため、移す作業は、試行のあるプロジェクトを開いたときに、そのプロジェクトの中で行う。PC によって、そのプロジェクトの試行のフォルダの有無は違うので、依頼の判定の hook が、開いたプロジェクトのファイルを見て、古い形の途中の試行があれば、エージェントに知らせる。

| 項目 | 中身 |
|---|---|
| 受け取るもの | 古い形の試行のノード（`trials/<ID>/`）。ノード本体、`report/01_plan.md`、`report/00_summary.md`、`outputs/` |
| 出すもの | `report/01_purpose.md`、`report/steps/` のステップの md、`report/plan.html` と `report/plan-data.js`、直した `trials/INDEX.md`。ユーザーへ：移した試行と、ステップの分け方 |
| 使うノウハウ | `knowledge/trial-plan.md`、`knowledge/plan-page.md`、`knowledge/trial-index.md`、`knowledge/trial-git.md` |
| 終わる条件 | 移すと決めた試行が、すべて新しい形になり、コミットした |
| 出口 | `移した` |

## 進め方

1. 古い形の試行を挙げる。古い形とは、`report/01_plan.md` か `report/00_summary.md` があり、`report/plan.html` が無いノードである
   - ノード本体の status が running か paused の試行は、移さないと続けられない。移すことをユーザーに伝えて進める
   - 終わった試行（valid・invalid・abandoned）は、古い形のままでも読めるので、ユーザーが頼んだときだけ移す
2. 1つの試行ずつ、次の5つを行う
   1. 目的を書く：ひな形 `templates/node/report/01_purpose.md` を写し、01_plan の「確かめること」とノード本体の「目的」から書く。ノード本体の「目的」と食い違うところがあれば、ユーザーに尋ねる
   2. ステップの md を作る：01_plan の「決めたこと」を、ひな形 `templates/node/report/steps/00_step.md` を写したステップの md に分ける。1つのステップにまとめるか、いくつかに分け直すかは、分け方の案を示してユーザーと決める（`knowledge/trial-plan.md` の「ステップに分ける」）。実行を終えたステップは、00_summary と `outputs/` から「結果」の節を書く
   3. 計画の HTML を作る：ひな形の `plan.html` と `plan-data.js` を `report/` に写し、ステップとその状態を書く（`knowledge/plan-page.md`）
   4. 状態と結論を移す：00_summary の状態と結論を `plan-data.js` に写す。00_summary と 01_plan は、消すか `report/old/` に移すかを、ユーザーに尋ねて決める
   5. 台帳を直す：`trials/INDEX.md` のレビュー待ちのリンク先を、00_summary から plan.html に替える。「試行の一覧」の表が無い古い形なら、ひな形の形に直す（`knowledge/trial-index.md`）
3. 移したものを、試行ごとに `exp` 種別でコミットする（`knowledge/trial-git.md`）。push はユーザーが指示したときだけ行う
4. 移した試行と、それぞれのステップの分け方をユーザーに伝える。途中の試行は、続きを工程表「ステップを実施する」で進められる

## 出口

- `移した`：移すと決めた試行を、すべて移してコミットした
