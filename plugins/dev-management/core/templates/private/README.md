# dev-management-private

公開リポジトリ `dev-management` の非公開の相方。**このリポジトリは公開しない。**

公開側には、ルール・Skill・ひな形だけを置く。ここには、特定のプロジェクトに結びついた材料と、読み手（ユーザー）に合わせた参照データを置く。

```
dev-management-private/
├── device-instructions.md   このデバイスで常に守ること（エージェントの個人設定から読み込む）
├── samples/                 各プロジェクトで採った構造と、標準のルールから変えた点・その理由
├── knowledge/               ツールの共通の知見（ツールごとに1ファイル。プロジェクトを越えて使うもの）
├── writing-loop/            文章改善ループ（教訓 lessons.md・事例集 records/・表現の辞書 expressions.md）
└── dictionary/              概念の辞書（読み手が理解した言葉での説明）
```

置き場所は `~/dev-management-private/` に固定する。公開側の Skill と `device-instructions.md` が、この場所を前提に参照するため。

## PC 間の共有

GitHub の非公開リポジトリで共有する（作り方は公開側 `dev-management` の README「dev-management-private を作る」）。事例集と辞書は、どの PC のエージェントも同じものを読む必要があるため。

- **push してよいのは、ユーザーが許可した PC だけ**。会社の PC など、企業の情報が漏れる恐れのある PC からは push しない。push しない PC では pull して使う
- 許可したかどうかはユーザーの判断で、システムには定義されていない。だから**エージェントはこのリポジトリを自分からは push しない**。push はユーザーが指示したときだけ行う
- コミットはエージェントが行ってよい（事例・辞書を足したとき）

### 読むだけの PC（会社の PC など）

push しない PC は、**読むだけ**にする。事例集・表現の辞書・概念の辞書に足さない。その PC で足したものは他の PC に届かず、ローカルのコミットが溜まると pull で衝突し、会社の文書に関する事例には会社の情報が混ざるおそれがあるため。残したい指摘があれば、ユーザーが push できる PC で改めて言う。

- 読むだけの PC には、`~/dev-management-private/.read-only` という空のファイルを置く（`.gitignore` 済み。共有しない）。エージェントはこのファイルの有無で判断する
- clone には、このリポジトリだけを読める fine-grained トークン（Repository access：このリポジトリだけ、Permissions：Contents の Read-only）を使う。アカウント全体の権限を置かずに済み、push も仕組みとして失敗する。手順は公開側 `dev-management` の README「dev-management-private を作る」
- 個人アカウントのトークンを会社の PC に置いてよいかは、会社の規程に従う

## デバイスごとの設定

エージェントの個人設定（どのプロジェクトでも毎回読まれるファイル）から `device-instructions.md` を読み込ませる。辞書・教訓の引き方と、止まった質問への答え方は、公開側のプラグインの `core/` にあり、hook が発言のたびに入れる依頼の判定の文から届く。`device-instructions.md` には、hook が動かない環境のための1行（依頼の判定の文が入っていなければ、research-explainer-style の Skill から依頼の判定の文を開く）だけを置く。

| エージェント | 設定 |
|---|---|
| Claude Code | `~/.claude/CLAUDE.md` に `@~/dev-management-private/device-instructions.md` の1行を書く（[Claude Code: Memory](https://code.claude.com/docs/en/memory)。個人設定からのホームディレクトリの読み込みは、確認なしで読まれる） |
| Copilot・Codex | 個人設定の置き場所を、使い始めるときに公式ドキュメントで確かめて書き足す |

## 共通の知見（knowledge/）

シミュレータの起動の注意やライブラリの版の組み合わせのように、プロジェクトを越えて使うツールの知見を、ツールごとに1ファイルで置く。各プロジェクトは、`AGENTS.md` の「参照する共通の知見」に書いた文書を読む（dev-management のノウハウ `core/knowledge/project-setup.md`）。書き足すのは push できる PC だけで、読むだけの PC で得た知見は、そのプロジェクトのリポジトリの `knowledge/` に書く。書き方は `knowledge/README.md`。

会社のプロジェクトに関する内容をここに置いてよいかは、会社の規程に従う。置く場合も、コードや固有名は書かず、構造と判断の理由にとどめる。
