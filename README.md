# dev-management

AI エージェントと一緒に進める開発・研究（シミュレータ環境の構築、モデルの学習・検証、認識アルゴリズムの検証など）を、後から人も AI も辿れる形で管理するためのルールと Skill 集。

このリポジトリは公開リポジトリである。**会社や特定のプロジェクトの情報は置かない。** プロジェクトのサンプル、文章改善の事例集、読み手に合わせた辞書は、別の非公開リポジトリ（`dev-management-private`）に置く。

## 中身

```
dev-management/
├── .claude-plugin/marketplace.json     Claude 用の目録（このリポジトリにあるプラグインの一覧）
├── decisions/                          このリポジトリのルールを方針から変えたときの理由
└── plugins/dev-management/             プラグイン本体
    ├── .claude-plugin/plugin.json      プラグインの名前・版・説明
    ├── hooks/                          会話の最初・要約の前後・発言のたび・工程のファイルを開いた後・ファイルを書いた後・応答を終えるときに動く hook（Claude Code と GitHub Copilot）
    ├── core/                           依頼の判定・工程表・工程・ノウハウのファイル。解説の書き方、止まった質問への答え方、スライドの作り方、会話の振り返りの書き方、会話の議事録の書き方、試行の進め方（Git、trials/ のノード、INDEX、複数プロジェクト）はここにある（core/README.md）
    │   └── templates/                  新しいプロジェクトとノードと非公開リポジトリのひな形
    ├── skills/
    │   └── research-explainer-style/   hook が動かない環境で、core/ の依頼の判定に案内する Skill
    └── agents/implementer.md           Claude Code 用の実装担当サブエージェント
```

`.claude-plugin/` の2つの JSON は Claude がプラグインとして読み込むための目印で、中身の Skill・ひな形・`core/` のファイルはすべて普通の Markdown ファイルである。Claude 以外の環境では、`skills/` と `core/` をファイルとして使う。

## 導入

### claude.ai・Claude Desktop・Cowork

1. **Customize > Plugins > Add > Add marketplace**（サイドバーに Customize が無い表示では **Plugins > Add > Add marketplace**）で、このリポジトリ（`kawamini/dev-management`）を登録する
2. 登録したマーケットプレイスで **Sync automatically** を有効にする
3. `dev-management` プラグインを追加する

追加したプラグインはアカウントに保存され、同じアカウントでサインインした Claude Code でも使える。

**更新するとき**：新しい版は、GitHub → claude.ai → 各 PC の Claude Code の順に渡る。各 PC の Claude Code は GitHub を直接見ず、claude.ai のアカウントに登録されたプラグインをダウンロードする。そのため、次の3つを行う。

1. `plugin.json` の `version` を上げてから push する。版が同じままだと、push しても新しい版として扱われない
2. claude.ai で、マーケットプレイス dev-management の画面を開き、更新を押す。画面へは、サイドバーの **Customize > Plugins** から進む。サイドバーに Customize が無い表示では、**Plugins**（日本語の表示では「プラグイン」）から進む。**Sync automatically** を有効にしていても、push の直後には取り込まれないことがある（push の後10分たっても取り込まれなかった例がある）
3. Claude Code を起動し直す。Claude Code は起動のたびに claude.ai からプラグインをダウンロードする。新しい版は別のフォルダに入り、起動中の会話は前の版のまま動き続ける

入ったかどうかは、`claude plugin list` で dev-management の版（`plugin.json` の `version`）を見て確かめる。

以前に explainer 系・research 系の Skill を1つずつアップロードしていた場合は、プラグインの Skill（`dev-management:research-explainer-style` など）が一覧に出たことを確かめてから、アップロードした方をオフにする（削除ではなく、Skill の一覧の切り替えで無効にする）。両方が有効だと同じ Skill が2つ並び、どちらが読み込まれるか決まらないうえ、アップロードした方はプラグインを更新しても古いまま残る。先にオフにすると、プラグインが入るまでの間は Skill が1つも効かなくなる。

参考: [Plugins（claude.ai / Cowork）](https://claude.com/docs/plugins/overview)

### Claude Code（claude.ai とは別のアカウントで使う場合）

```bash
claude plugin marketplace add kawamini/dev-management
claude plugin install dev-management@dev-management
```

Skill は `/dev-management:research-explainer-style` のように、プラグイン名を前に付けて呼び出せる。

参考: [Claude Code: Plugins overview](https://code.claude.com/docs/en/plugins)

### GitHub Copilot（VS Code）・OpenAI Codex

Copilot と Codex はプラグインの目録を使わず、Skill を個人用フォルダから読む。`~/.agents/skills/` は両方が読む場所なので、ここに置けば1か所で済む。Copilot の中で GPT や Claude などモデルを切り替えても、Skill と `AGENTS.md` を読み込むのは Copilot なので、同じように届く。

Copilot が個人用の Skill を探すのは、決まった場所だけである。そのため、Skill のフォルダは `~/.agents/skills/` から見えるように置く。リポジトリそのものは、開発用のフォルダの下など、どこに clone してもよい。clone したリポジトリの各 Skill のフォルダへのリンク（Linux・macOS はシンボリックリンク、Windows はジャンクション）を、`~/.agents/skills/` に置く。コピーではなくリンクにするのは、pull するだけで更新が届くようにするためである。

リンクは、同期スクリプト（下の「更新を各 PC に届ける」）が作る。スクリプトは `~/.agents/skills/` があるときだけリンクを作るので、最初にこのフォルダを作ってからスクリプトを実行する。下の `<置き場所>` は clone 先のフォルダ（例：`~/dev/dev-management`）。

Linux / macOS:

```bash
git clone https://github.com/kawamini/dev-management.git <置き場所>
mkdir -p ~/.agents/skills
bash <置き場所>/scripts/sync.sh
```

Windows（PowerShell。ジャンクションは管理者権限なしで作れる）:

```powershell
git clone https://github.com/kawamini/dev-management.git <置き場所>
New-Item -ItemType Directory -Force $HOME\.agents\skills | Out-Null
powershell -ExecutionPolicy Bypass -File <置き場所>\scripts\sync.ps1
```

`~/.agents/skills/` に、リンクではなくコピーしたフォルダが同じ名前で置いてある場合、スクリプトはそれを書き換えずに知らせる。リンクにしてよければ、そのフォルダを消してからスクリプトを実行し直す。

Claude Code は `~/.agents/skills/` を読まないので、同じ PC でプラグインと併用しても Skill は二重にならない。

参考: [VS Code: Agent Skills](https://code.visualstudio.com/docs/agent-customization/agent-skills)、[Codex: Build skills](https://learn.chatgpt.com/docs/build-skills)

### 導入できたかを確かめる

| 環境 | 確かめること |
|---|---|
| Claude Code | 会話の最初に依頼の判定の文（見出し「dev-management の依頼の判定」）が入り、発言のたびに、それに従うよう促す合図（「dev-management の依頼の判定：」で始まる文）が入る。Skill の一覧に `dev-management:research-explainer-style` があり、同じ名前の Skill が2つ並んでいない。サブエージェントの一覧（`/agents`）に `implementer` がある |
| Copilot・Codex | `~/.agents/skills/` に `research-explainer-style` があり、試行を始める依頼をすると Skill として読み込まれる |

導入されていない環境では、エージェントは `AGENTS.md` の指示に従って GitHub 上のファイルを直接読み（本文がそのまま返る raw.githubusercontent.com の URL を使う）、プラグインが導入されていないことをユーザーに伝える（ノウハウ `core/knowledge/project-setup.md` の「プラグインが入っているかを確かめる」）。ひな形の `AGENTS.md` を直しても、すでにコピーしたプロジェクトの `AGENTS.md` は変わらない。古いプロジェクトでは「管理ルール」の節を手で差し替える。

### dev-management-private を作る

`dev-management-private` は、サンプル・文章改善の事例集・表現の辞書・概念の辞書を置く非公開のリポジトリで、GitHub の非公開リポジトリを通して PC 間で共有する。事例集と辞書は、どの PC のエージェントも同じものを読む必要があるため。**push してよいのはユーザーが許可した PC だけ**で、会社の PC など企業の情報が漏れる恐れのある PC からは push しない（pull して使う）。許可したかどうかはシステムには定義されていないので、エージェントは自分からは push しない。中身の無いひな形を `plugins/dev-management/core/templates/private/` に置いてある。最初の1台はそこから作って GitHub の非公開リポジトリに push し、2台目以降はそれを clone する。

作るのは ① で、そのあと、その PC で使うエージェントに合わせて ② か ③（両方使うなら両方）を行う。

| 手順 | すること | 対象 |
|---|---|---|
| ① | 最初の1台：ひな形をコピーして Git リポジトリにし、GitHub の非公開リポジトリをリモートにする。2台目以降：clone する | すべての PC |
| ② | Claude Code の個人設定 `~/.claude/CLAUDE.md` に、`device-instructions.md` を読み込む1行を足す | Claude Code を使う PC |
| ③ | Copilot の個人設定 `~/.copilot/copilot-instructions.md` に、`device-instructions.md` の中身を書き足す | GitHub Copilot を使う PC |

`device-instructions.md` には、hook が動かない環境のための1行だけが書いてある。依頼の判定の文もその合図も入っていなければ、research-explainer-style の Skill から依頼の判定の文（`core/ENTRY.md`）を開く、という1行である。発言のたびの合図だけが入っているときも、hook は動いているので、この1行には当たらない。辞書・教訓の引き方と、止まった質問への答え方は `core/` にあり、hook が入れる依頼の判定の文から届く。サブエージェントは、この1行の対象から外している。サブエージェントには依頼の判定の文が届かず、要るノウハウは工程のファイルを開いたときに hook から受け取るためである。②と③のどちらも、既存の個人設定は上書きせず、書き足すだけにしている。2回実行しても重ならない。

Linux / macOS:

```bash
# ① 2台目以降：非公開リポジトリを clone する（すでにある場合は何もしない）
#    <URL> は GitHub の非公開リポジトリ。最初の1台は、ひな形をコピーして git init し、remote add して push する
[ -e ~/dev-management-private ] || git clone <URL> ~/dev-management-private

# ② Claude Code：読み込みの1行を足す（同じ行が無いときだけ）
mkdir -p ~/.claude
line='@~/dev-management-private/device-instructions.md'
grep -qxF "$line" ~/.claude/CLAUDE.md 2>/dev/null || echo "$line" >> ~/.claude/CLAUDE.md

# ③ Copilot：中身を目印つきで書き足す（目印が無いときだけ）
f=~/.copilot/copilot-instructions.md
mkdir -p ~/.copilot
grep -qF 'dev-management-private:start' "$f" 2>/dev/null || {
  printf '\n<!-- dev-management-private:start -->\n'
  cat ~/dev-management-private/device-instructions.md
  printf '<!-- dev-management-private:end -->\n'
} >> "$f"
```

Windows（PowerShell）:

```powershell
# ① 2台目以降：非公開リポジトリを clone する（すでにある場合は何もしない）
$p = "$HOME\dev-management-private"
if (-not (Test-Path $p)) { git clone <URL> $p }

# ③ Copilot：中身を目印つきで書き足す（目印が無いときだけ）
$f = "$HOME\.copilot\copilot-instructions.md"
New-Item -ItemType Directory -Force (Split-Path $f) | Out-Null
if (-not ((Test-Path $f) -and (Select-String -Path $f -SimpleMatch 'dev-management-private:start' -Quiet))) {
  $src = Get-Content -Raw -Encoding utf8 "$p\device-instructions.md"
  Add-Content -Path $f -Encoding utf8 -Value "`n<!-- dev-management-private:start -->`n$src<!-- dev-management-private:end -->"
}
```

- ①：置き場所は `~/dev-management-private/` に固定する。公開側の Skill と `device-instructions.md` が、この場所を前提に参照するため
- ②：Claude Code は `@` で別のファイルを読み込めるので、1行だけ書く。`device-instructions.md` を直せば、そのまま反映される。効くのは、次に Claude Code を起動したセッションから（[Claude Code: Memory](https://code.claude.com/docs/en/memory)）
- ③：Copilot の個人設定には、`@` で別のファイルを読み込む書き方が無いので、中身をそのまま書き足す（[VS Code: Custom instructions](https://code.visualstudio.com/docs/agent-customization/custom-instructions)）。そのため `device-instructions.md` を直したときは、`<!-- dev-management-private:start -->` から `end` までを消して③を実行し直す。会社の PC などで、すでに個人設定に別の指示が書いてあっても、そのまま残る
- ③が実際に毎回読まれているかは、Copilot のチャットで「個人設定の指示に何が書いてあるか」を尋ねて確かめる（⚠️ 未検証：この PC には Copilot が無いので試していない）。Copilot のエージェントが、ワークスペースの外にある `~/dev-management-private/` のファイルを読むときは、確認を求められることがある
- Windows の②（`@~/...` の書き方が Windows の Claude Code で使えるか）は確かめていない
- Codex の個人設定は、使い始めるときに確かめて書き足す
- ひな形は、公開側を `pull` しても、作った後の `dev-management-private` には反映されない。ひな形が変わったときは、差分を見て手で取り込む
- 会社の PC など push しない PC は、**読むだけ**にする（事例集・辞書に足さない）。①の clone には、このリポジトリだけを読める fine-grained トークン（GitHub の Settings → Developer settings → Fine-grained tokens。Repository access はこのリポジトリだけ、Permissions は Contents の Read-only）を使う。アカウント全体の権限を置かずに済み、push も仕組みとして失敗する。clone のあと `touch ~/dev-management-private/.read-only` で印を置く。エージェントはこの印の有無で、事例集・辞書に足すかを判断する。個人アカウントのトークンを会社の PC に置いてよいかは、会社の規程に従う

### 更新を各 PC に届ける

dev-management と dev-management-private は、自分の PC で編集して GitHub に push し、ほかの PC は GitHub から取り込む。Claude Code が使うプラグインは、上の「claude.ai・Claude Desktop・Cowork」の「更新するとき」の手順（claude.ai のマーケットプレイスの画面で更新を押し、Claude Code を起動し直す）で入れる。それとは別に、次の3つは取り込む操作をしないと古いまま残る。

- dev-management の clone（編集元。Copilot・Codex はリンク経由でここを読む）
- `~/dev-management-private` の clone（教訓・辞書。どのエージェントもここを読む）
- Copilot の個人設定に書き足した `device-instructions.md` の写し（③）

同期スクリプトは、この3つをまとめて最新にする。Linux・macOS では `scripts/sync.sh`、Windows では `scripts/sync.ps1` を使う。dev-management の場所はスクリプト自身の置き場所から割り出すので、どこに clone してもよい。dev-management-private だけは `~/dev-management-private` に置く（Skill と `device-instructions.md` がこの場所を参照するため）。スクリプトがすることは次の6つである。

1. 両方のリポジトリを fast-forward でだけ更新する。追跡中のファイルに未コミットの変更があるときと、手元と GitHub の両方に別のコミットがあるときは、何も書き換えずに知らせる
2. `~/.agents/skills/` があるときだけ、Skill へのリンクを張り直し、切れたリンクを消す
3. Copilot の個人設定に目印があるときだけ、目印の間を最新の `device-instructions.md` で作り直す
4. 概念の辞書の索引 `dictionary/INDEX.md`（見出しと `不要` の印の表）を作り直す。エージェントは説明を書く前にこれを読む。Git には入れず、PC ごとに作る。辞書に項目を足した直後は、`--index`（Windows は `-Index`）を付けて実行すると、索引だけを作り直せる
5. dev-management をコミットする直前にテストが動くように、この clone の Git の設定（`core.hooksPath`）を入れる（下の「テストする」）。別の設定や、手で置いた Git の hook があれば、書き換えずに知らせる
6. push はしない

何も問題が無いときは、何も出力しない。

**自分の PC（Claude Code）**：Claude Code を起動するたびに走らせる。`~/.claude/settings.json` に次の hook を足す（既存の設定は残したまま、`hooks` だけを足す）。`f=` の右は、その PC の clone 先の `scripts/sync.sh` に書き換える（例は `~/dev/dev-management` に clone した場合）。スクリプトの出力はエージェントに渡り、取り込んだコミットの件数や、更新を止めた理由をエージェントがユーザーに伝える。

```json
{
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "f=\"$HOME/dev/dev-management/scripts/sync.sh\"; [ -f \"$f\" ] && bash \"$f\" 2>/dev/null || true",
            "timeout": 60,
            "statusMessage": "dev-management を GitHub の最新にしています"
          }
        ]
      }
    ]
  }
}
```

参考: [Claude Code: Hooks](https://code.claude.com/docs/en/hooks)

**会社の PC など（読むだけの PC）**：Copilot を使い始める前などに、自分でスクリプトを実行する。

```bash
bash <置き場所>/scripts/sync.sh                                         # Linux
```

```powershell
powershell -ExecutionPolicy Bypass -File <置き場所>\scripts\sync.ps1     # Windows
```

**今の状態を確かめる**：`sync.sh --status`（Windows は `sync.ps1 -Status`）を実行すると、何も変えずに、次のことを一覧で出す。

- 両方のリポジトリの場所・版・GitHub との差
- コミットの直前にテストが動く設定になっているか
- 読むだけの印（`.read-only`）があるか
- `~/.agents/skills/` の中身とリンク先
- Copilot と Claude Code の個人設定に device-instructions が入っているか

リモートの URL にトークンが埋め込まれていても、伏せて表示する。Skill が読まれないときは、まずこれを実行して、出力をエージェントに見せる。

**トークンの期限が切れたとき**：dev-management-private の取得には、期限付きの fine-grained トークンを使っている。期限が切れると、スクリプトは「GitHub から取得できませんでした」と知らせて、手元の版のまま終わる。認証の入力は求めない（途中で止まらないようにするため）。次の手順で直す。

1. GitHub の Settings → Developer settings → Fine-grained tokens で、そのトークンを作り直す（Regenerate）
2. `git -C ~/dev-management-private fetch` を手で実行し、認証を求められたら新しいトークンを入れる。ユーザー名とパスワードを聞かれた場合は、パスワードの欄にトークンを入れる。Windows で Git Credential Manager のサインイン画面が開いた場合は、トークンで入る方を選ぶ（⚠️ 未検証：この画面の選択肢は会社 PC で確かめる）。入れたトークンは Git Credential Manager が覚えておく
3. `--status` の「リモート」に「<認証情報を伏せた>」と出る場合は、トークンが URL に埋め込まれている。このときは聞かれないので、`git -C ~/dev-management-private remote set-url origin https://github.com/kawamini/dev-management-private.git` で URL から外してから 2 を行う

## 試用のログ（試用の間だけ）

工程表・工程・ノウハウと hook の仕組みが思ったとおりに働くかを確かめるため、試用の間は、3つの hook が動いた様子を各 PC の手元にログとして残せる。何が原因で何が起きたか、どれくらいの割合で働いたかを後から分析し、仕組みを直す手がかりにするためである。

- **始める・止める**：ログのフォルダ（既定は `~/.dev-management/trial-log/`。環境変数 `DEV_MANAGEMENT_TRIAL_LOG` で変えられる）に、空のファイル `on` を置いたときだけ記録する。始めるときは `mkdir -p ~/.dev-management/trial-log && touch ~/.dev-management/trial-log/on`、止めるときは `on` を消す。今の状態は `scripts/sync.sh --status` の「試用のログ」に出る
- **残すもの**：1日1ファイル（`YYYY-MM-DD.jsonl`）に、hook が動くたびに1行を書き足す。依頼の判定の全文を渡した時機、Copilot で要約があったこと、発言の全文（依頼の判定の hook）、開いた工程と渡したノウハウの内訳（ノウハウを渡す hook）、応答の全文・工程表の印・見つけた問題・工程「渡す」を開いたか（応答を調べる hook。応答は止めない）、hook の中で起きたエラー。Claude Code では、発言と応答の行に、前の行からその行までに使ったトークン数も残す（メインエージェントのモデルごとの数と、サブエージェント1体ごとの数。キャッシュを使わなかった入力・キャッシュに書き込んだ入力・キャッシュから読んだ入力・出力の4種類に分ける。会話の記録の `message.usage` から数える）。項目の一覧は `core/scripts/trial_log.py` の冒頭にある
- **Git に入れない**：発言と応答を全文で残すので、ログは各 PC の手元にだけ置く。分析した結果だけを、必要なら非公開リポジトリに残す
- **分析する**：`python3 plugins/dev-management/core/scripts/trial_report.py [--since 2026-12-18] [--session <会話の番号の先頭>] [--full]` で、集計（問題のあった応答の数と種類ごとの内訳、工程「渡す」を開かずに書いた長い応答の数、ノウハウが入りきらなかった回数、hook のエラー、トークン数の合計・モデルごと・サブエージェントの種類ごと・工程表ごとの発言1回あたりの平均など）と、会話ごと・発言ごとの表（発言ごとのメインとサブエージェントのトークン数を含む）を出す。表の「判定」「原因」の列は空けてあり、振り分けが正しかったかを、エージェントが案を書き、ユーザーが確かめて埋める
- **正式運用に移るとき**：`core/scripts/trial_log.py`・`trial_report.py`・`check_response.py` と `hooks/check.sh`、`hooks/hooks.json` の Stop の hook を消し、`give_entry.py`・`give_knowledge.py` の `trial_log` を使う行と、`scripts/sync.sh`・`sync.ps1` の「試用のログ」の4行を消す

## 新しいプロジェクトを始める

`plugins/dev-management/core/templates/project/` の中身をプロジェクトのルートにコピーし、`AGENTS.md` の冒頭を埋める。エージェントに頼むときは、工程表「プロジェクトを作る」（`core/flows/new-project.md`）で行う。

## 議事録を残す

議事録は、会話で決まったことと、途中で出た質問と答えの流れをまとめたファイルである（`discuss_wip/<話題の名前>/議事録<番号>.md`）。新しい会話の最初の回答の最後に、残すかを1回だけ尋ねる。答えなければ残さない。

| すること | 書くこと（どちらでもよい） |
|---|---|
| 残し始める。それまでの議論も入る | 行の頭に「議事録オン」、またはコマンド `/dev-management:gijiroku-on` |
| 残すのをやめる。それまでの議事録は消えない | 行の頭に「議事録オフ」、またはコマンド `/dev-management:gijiroku-off` |

- 「残して」「やっぱりやめて」のような自由な言葉でも切り替わる。このときはエージェントが命令を動かすので、命令ごとに許可を求める設定では、許可の画面が出る
- 前の議事録の続きから進めるときは、その場所を書いて頼む。尋ねずにオンになり、その議事録に書き足す
- 切り替えは、その会話だけに効く。理由は `decisions/D10-minutes-on-off.md` にある

## ファイルのつながりを見る

工程表・工程・ノウハウがどうつながっているかを、ブラウザで見る。箱に触れると、つながっている箱だけが明るくなる。箱を押すと、工程の順番・工程の表・ファイルの中身が右に出る。

```bash
python3 scripts/map/make_map.py     # scripts/map/map.html を作る（Git には入れない）
```

つながりは、hook と同じ読み取り（`core/scripts/parts.py`）でファイルから取る。`core/` のファイルを直したら、動かし直す。箱は、仕事（試行、スライド、論文解説など）ごとの枠に分けて並べる。どのファイルをどの仕事に入れるかは、`make_map.py` の `PLACE` に書いてあるので、工程表・工程・ひな形を足したら、ここにも足す。

## テストする

工程表・工程・ノウハウ・hook を変えたときに、ほかの所を壊していないかを調べる。エージェントを動かさないので、数秒で終わり、トークンも使わない。

```bash
python3 scripts/test/run.py     # 作業フォルダの中身を調べる
```

コミットの直前にも、これからコミットする中身に対して自動で動く。同期スクリプトが、そのための Git の設定を入れる。

| 調べること | 見つかったら |
|---|---|
| 壊れていないか：指しているファイルと行き先の工程があるか、依頼の判定からどの工程表にも入れるか、工程「渡す」が抜けた工程に気づくか、hook が Claude Code と Copilot の読める形で文を出すか、依頼の判定の全文と合図が、道具と時機ごとに正しく入るか、議事録のオンとオフが正しく切り替わるか | コミットを止める |
| hook が渡すノウハウが、1回の上限に収まるか | はみ出しがあれば、コミットを止める。直すまで認めるものは `scripts/test/known.txt` に書いてあり、表示だけする |
| 前のコミットから変えたファイルを、どの工程と工程表が使うか | 一覧を出す。その影響でよいかは、人が見て決める |

- 工程表の順番や、文書の文面は調べない。試運転中の工程表は何度も変わるためである。工程表を足したら、足したものも自動で対象になる
- エージェントが正しい工程表を選ぶかは、このテストでは分からない
- どうしても止めずにコミットするときは、`git commit --no-verify` を使う

## 変更するとき

- Skill やルールを変えたら、`plugins/dev-management/.claude-plugin/plugin.json` の `version` を上げる（どの版がどの環境に入っているかを追えるようにするため）
- コミットメッセージには種別を付ける（`feat` / `fix` / `refactor` / `docs`）
- ルールを方針から変えたときは、理由を `decisions/` に書く（書き方は `decisions/README.md`）
- Skill の内容の見直しは、非公開リポジトリの文章改善ループで議論して決める

## ライセンス

MIT License（`LICENSE` を参照）。
