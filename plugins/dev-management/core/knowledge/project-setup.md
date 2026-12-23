# ノウハウ：プロジェクトの作り方とつなぎ方

試行を進めるプロジェクトを新しく作るとき、プラグインが入っているかを確かめるとき、複数のプロジェクトをつなぐとき・休止や終了をするときの規則と、非公開リポジトリ `~/dev-management-private/` の置き場の規則。

## プラグインが入っているかを確かめる

新しいプロジェクトを作るとき、または依頼の判定の文もその合図も入らずに、このプラグインのファイルを直接読んでいると気づいたときに行う。プラグインが入っていない環境では、依頼の判定の文も工程のノウハウも届かず、エージェントは `AGENTS.md` の数行だけで動くことになるからである。

- 会話に、依頼の判定の文（見出し「dev-management の依頼の判定」）か、発言のたびの合図（「dev-management の依頼の判定：」で始まる文）が入っているか。どちらも入っていなければ、hook が動いていない。利用できる Skill の一覧に `research-explainer-style`（Claude ではプラグイン名の付いた `dev-management:research-explainer-style`）があるか。どちらも無ければ、この環境には dev-management が入っていない。`AGENTS.md` の指示どおりファイルとして読んで従い、入っていないことと、dev-management の README の「導入」のうち該当する節をユーザーに伝える
- 同じ名前の Skill が2つ並んでいないか。並んでいれば、以前に個別に登録した方を無効にするよう伝える
- Claude Code では、サブエージェントの一覧に `implementer` があるか

伝えるのは、気づいたときに1回だけにする。claude.ai の設定などの導入作業はユーザーが行うので、エージェントは手順を示すにとどめる。Copilot・Codex 用のリンクの作成（README の該当する節）は、ユーザーが頼めばエージェントが実行してよい。

## ひな形を置く

ユーザーが新しいプロジェクトを始める、またはこのルールを導入すると頼んだときに行う。起動しただけでは何もしない。ひな形は `templates/project/` にある。

- 既存のファイルは上書きしない。`.gitignore` が既にあれば、ひな形の行のうち足りないものだけを末尾に足す。`CLAUDE.md` が既にあれば、先頭に `@AGENTS.md` の1行を足し、既存の内容を `AGENTS.md` に移すかはユーザーに確認する。`AGENTS.md` が既にあれば、「管理ルール」の節だけを足す
- 規約の文面は `AGENTS.md` だけに書き、`CLAUDE.md` には書かない。同じ規約が2か所にあると、片方だけ更新されて食い違うためである

置いた後の構成：

```
<プロジェクト>/
├── AGENTS.md          ← プロジェクトの説明と、常に守ること。Copilot などはこれを直接読む
├── CLAUDE.md          ← 「@AGENTS.md」の1行。Claude Code はこれ経由で AGENTS.md を読む
├── .gitignore
├── decisions/
├── knowledge/         ← このプロジェクトの中だけの知見（必要になったら作る）
└── trials/INDEX.md
```

## AGENTS.md に書くこと

- **目的**：合意した目的を書く。決め方は `knowledge/purpose.md` にある。抽象的なままでよい
- **参照する共通の知見**：このプロジェクトで使うツール（シミュレータ、ライブラリ、計測機器など）について、共通の知見（`~/dev-management-private/knowledge/`）のどの文書を参照するかをユーザーと決めて書く。文書の一覧を示し、使いそうなツールで文書がまだ無いものがあれば、そのことも伝える。途中で新しいツールを使い始めるときも、同じことを尋ねる
- **コミットの決まり**：Git に残したい例外、このプロジェクトだけの Git に入れないもの、コミットの時機を書く（`knowledge/git.md` の「プロジェクトの「コミットの決まり」を先に読む」）。「標準と変えたいことはありますか」と1回だけ尋ね、無ければ「標準のとおり」のままにする。途中で変えたくなったら、その時点で書き足す

試行のつながりは書かず、`trials/INDEX.md` を読むことだけを書く。`AGENTS.md` は会話のたびに読まれるので、試行が増えるほど長くなるのを避けるためである。

## 複数のプロジェクト

- プロジェクトごとに独立した Git リポジトリにする
- 全プロジェクトの一覧を、プロジェクト群の親フォルダの `PROJECTS.md` に書く（名前・1行の目的・状態・依存しているプロジェクト）。ひな形は `templates/workspace/PROJECTS.md`
- 他のプロジェクトから使われるプロジェクトは、`AGENTS.md` の「外に提供するもの」に、使い方を数行で書く。使う側のエージェントはそこだけ読めばよい
- ノードは、その探究を行ったプロジェクトの `trials/` に置く

次の手順は、ふだんは使わない。ユーザーが頼んだとき、または作業に必要になったときに行う。

| したいこと | 方法 |
|---|---|
| 人が複数のプロジェクトを同時に開く | VS Code の multi-root workspace（複数のフォルダを1つのウィンドウで開く機能）を使う。`<名前>.code-workspace` に対象のフォルダを並べ、プロジェクト群の親フォルダに置く（[VS Code: Multi-root Workspaces](https://code.visualstudio.com/docs/editing/workspaces/multi-root-workspaces)） |
| エージェントに別のプロジェクトを読ませる | Claude Code では `claude --add-dir ../<相手>` で起動する。相手の規約も読ませるときは、環境変数 `CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD=1` を付ける。このとき読まれるのは相手の `CLAUDE.md` で、`AGENTS.md` は `CLAUDE.md` の `@AGENTS.md` を通して届く（[Claude Code: Memory](https://code.claude.com/docs/en/memory)「Load from additional directories」）。Copilot では、相手のフォルダを multi-root workspace に加える |
| 別のプロジェクトの Python のコードを使う | 使う側で `uv add --editable ../<相手>` を実行する。パス指定の依存は、既定では editable（元のフォルダを直接参照し、相手の変更がすぐ反映される形）にならないので、`--editable` を付ける（[uv: Managing dependencies](https://docs.astral.sh/uv/concepts/projects/dependencies/)）。使う側のノードの `env` に `<相手> @ <コミット ID>` を書く |
| 別のプロジェクトのノードを親にする | wikilink ではなくパスで書く（例：`isaaclab-env/trials/T004-camera-sensor`） |
| プロジェクトを休止・終了する | `PROJECTS.md` の状態を `paused` / `archived` にする。フォルダを別の場所（例：親フォルダの `archive/`）に移すかはユーザーが決める。移す前に、他のプロジェクトのノードがパスで指していないかを `grep -rln "<名前>/trials" <親フォルダ>/*/trials/` で探し、見つかればユーザーに伝える。移したら、`PROJECTS.md` に移した先を書く。他のプロジェクトのノード本体の記述は書き換えない |

## 非公開リポジトリ

`~/dev-management-private/` は非公開のリポジトリで、GitHub の非公開リポジトリを通して PC 間で共有する。エージェントは自分からは push しない。まだ作っていないデバイスもある。作り方と中身の無いひな形は、`templates/private/` と dev-management の README「dev-management-private を作る」にある。ユーザーが作ると頼んだときは、その手順で作る。

- `samples/`：過去のプロジェクトで採った構造と、標準のルールから変えた点・その理由。このルール自体の改善を議論するときと、新しいプロジェクトの構造を決めるときに参考として読む。追加・変更は、ユーザーの指示があるときだけ行う
- `knowledge/`：プロジェクトを越えて使うツールの知見を、ツールごとに1ファイルで置く。書き足すのは push できる PC だけである。読むだけの PC（`.read-only` がある PC）で得た知見は、そのプロジェクトのリポジトリの `knowledge/` に書き、`dev-management-private` には持ち込まない。会社のプロジェクトの知見を、会社の外に出さないためである
- `writing-loop/` と `dictionary/`：事例集・表現の辞書・教訓と概念の辞書。`knowledge/refdata.md`（書くときの引き方）と工程「残す」（`steps/record.md`）が扱う。プロジェクトの会話で生まれたものでも、作業中のプロジェクトではなく `dev-management-private` にコミットする

公開リポジトリ（dev-management）には、会社や特定のプロジェクトの情報を書かない。

## 点検の項目

「点検する」の工程が使う。

- 上書き：既存のファイルを上書きしていないか。`CLAUDE.md` に規約の文面を書いていないか
- `AGENTS.md`：目的、参照する共通の知見、コミットの決まりを書いたか
- 休止・終了：フォルダを移す前に、他のプロジェクトから指されていないかを探したか
- 持ち出し：読むだけの PC の知見を `dev-management-private` に書いていないか。公開リポジトリにプロジェクトの情報を書いていないか
