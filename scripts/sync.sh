#!/usr/bin/env bash
# dev-management と dev-management-private を GitHub の最新にする（Linux / macOS）。
#
#   bash sync.sh            更新する
#   bash sync.sh --status   何も変えずに、今の状態を一覧で出す
#   bash sync.sh --index    取り込みはせず、概念の辞書の索引（dictionary/INDEX.md）だけを作り直す
#
# - dev-management の場所は、このスクリプトの置き場所から割り出す（どのフォルダに clone してもよい）
# - dev-management-private は ~/dev-management-private に固定（Skill と device-instructions.md がこの場所を参照するため）
# - 両方のリポジトリを fast-forward でだけ更新する。追跡中のファイルに未コミットの変更があるとき、
#   手元と GitHub の両方に別のコミットがあるときは、書き換えずに知らせる
# - ~/.agents/skills/ があるときだけ、Skill へのリンクを張り直し、切れたリンクを消す
# - ~/.copilot/copilot-instructions.md に目印があるときだけ、目印の間を最新の device-instructions.md で作り直す
# - dev-management をコミットする直前にテスト（scripts/test/run.py）が動くように、Git の設定 core.hooksPath を入れる。
#   ほかの設定や、手で置いた Git の hook があれば、書き換えずに知らせる
# - push はしない。認証の入力も求めない（求められる状況なら、知らせて終わる）
#
# 更新するときは、何も問題が無ければ何も出力しない。

set -u

PUB="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PRI="$HOME/dev-management-private"
SKILLS_LINK_DIR="$HOME/.agents/skills"
COPILOT_FILE="$HOME/.copilot/copilot-instructions.md"
START='<!-- dev-management-private:start -->'
END='<!-- dev-management-private:end -->'

export GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never

say() { echo "[dev-management sync] $*"; }

# 30 秒で打ち切って取得する。macOS には timeout が標準で無いので、あれば gtimeout を使い、どちらも無ければそのまま実行する
# （GIT_TERMINAL_PROMPT=0 なので、認証の入力待ちで止まることはない）
fetch_repo() {
  if command -v timeout >/dev/null 2>&1; then timeout 30 git -C "$1" fetch -q 2>/dev/null
  elif command -v gtimeout >/dev/null 2>&1; then gtimeout 30 git -C "$1" fetch -q 2>/dev/null
  else git -C "$1" fetch -q 2>/dev/null; fi
}

# リモートの URL を、埋め込まれた認証情報を伏せて返す
remote_url() {
  git -C "$1" remote get-url origin 2>/dev/null | sed -E 's#(https?://)[^/@]+@#\1<認証情報を伏せた>@#'
}

pull() {
  local repo="$1" name
  name="$(basename "$repo")"
  if [ ! -d "$repo/.git" ]; then
    say "$name: $repo がありません（README の「導入」を参照）"
    return
  fi
  if ! fetch_repo "$repo"; then
    say "$name: GitHub から取得できませんでした。ネットワークか、認証（トークンの期限切れなど）が原因です。手元の版のまま使います"
    return
  fi
  if ! git -C "$repo" rev-parse -q --verify '@{u}' >/dev/null; then
    say "$name: 追跡するリモートのブランチがありません"
    return
  fi
  local ahead behind
  ahead=$(git -C "$repo" rev-list --count '@{u}..HEAD')
  behind=$(git -C "$repo" rev-list --count 'HEAD..@{u}')
  if [ "$behind" -gt 0 ]; then
    if [ -n "$(git -C "$repo" status --porcelain --untracked-files=no)" ]; then
      say "$name: GitHub に新しいコミットが $behind 件ありますが、未コミットの変更があるので更新しませんでした"
    elif [ "$ahead" -gt 0 ]; then
      say "$name: 手元と GitHub の両方に別のコミットがあります（手元 $ahead 件、GitHub $behind 件）。更新しませんでした。ユーザーに確認してから pull --rebase などで合わせる"
    elif git -C "$repo" merge --ff-only -q '@{u}' 2>/dev/null; then
      say "$name: GitHub の新しいコミット $behind 件を取り込みました"
    else
      say "$name: 更新に失敗しました"
    fi
  elif [ "$ahead" -gt 0 ]; then
    say "$name: push していないコミットが $ahead 件あります（push はユーザーが指示したときだけ）"
  fi
}

relink() {
  [ -d "$SKILLS_LINK_DIR" ] || return
  local d l name
  for d in "$PUB"/plugins/dev-management/skills/*/; do
    name="$(basename "$d")"
    l="$SKILLS_LINK_DIR/$name"
    if [ -e "$l" ] && [ ! -L "$l" ]; then
      say "$name: $SKILLS_LINK_DIR にリンクではなくフォルダ（コピー）があるので、更新していません"
      continue
    fi
    ln -sfn "${d%/}" "$l"
  done
  for l in "$SKILLS_LINK_DIR"/*; do
    if [ -L "$l" ] && [ ! -e "$l" ]; then
      rm "$l"
      say "消えた Skill のリンクを外しました: $(basename "$l")"
    fi
  done
}

# dev-management をコミットする直前に、テストが自動で動くようにする。
# core.hooksPath を設定すると .git/hooks/ の hook は動かなくなるので、手で置いたものがあるときは設定しない
TEST_HOOKS="scripts/git-hooks"
test_hook_state() {
  local now
  now="$(git -C "$PUB" config core.hooksPath 2>/dev/null)"
  if [ "$now" = "$TEST_HOOKS" ]; then echo on
  elif [ -n "$now" ]; then echo "Git の設定 core.hooksPath が別のフォルダ（${now}）になっている"
  elif [ -n "$(find "$(git -C "$PUB" rev-parse --absolute-git-dir)/hooks" -type f ! -name '*.sample' 2>/dev/null)" ]; then echo ".git/hooks/ に、手で置いた hook がある"
  else echo off; fi
}
enable_tests() {
  [ -e "$PUB/.git" ] && [ -f "$PUB/$TEST_HOOKS/pre-commit" ] || return
  local state
  state="$(test_hook_state)"
  case "$state" in
    on) ;;
    off)
      if git -C "$PUB" config --local core.hooksPath "$TEST_HOOKS" 2>/dev/null; then say "dev-management をコミットする直前に、テストが自動で動くようにしました"
      else say "コミットの直前にテストを動かす設定（core.hooksPath）を書き込めませんでした"; fi ;;
    *) say "コミットの直前にテストを動かす設定をしていません。${state}ためです" ;;
  esac
}

refresh_copilot() {
  [ -f "$COPILOT_FILE" ] && grep -qF "$START" "$COPILOT_FILE" || return
  [ -f "$PRI/device-instructions.md" ] || return
  local tmp
  tmp="$(mktemp)"
  {
    awk -v s="$START" -v e="$END" '
      $0 == s { skip = 1; next }
      $0 == e { skip = 0; next }
      !skip' "$COPILOT_FILE"
    echo "$START"
    cat "$PRI/device-instructions.md"
    echo "$END"
  } > "$tmp"
  if ! cmp -s "$tmp" "$COPILOT_FILE"; then
    cat "$tmp" > "$COPILOT_FILE"
    say "Copilot の個人設定の device-instructions を最新にしました"
  fi
  rm -f "$tmp"
}

# 概念の辞書の見出しと「不要」の印を、dictionary/INDEX.md の表にまとめる。
# INDEX.md は Git に入れない（.gitignore 済み）。中身が変わったときだけ書き直す
build_dict_index() {
  local dir="$PRI/dictionary" f head need tmp
  [ -d "$dir" ] || return
  tmp="$(mktemp)"
  {
    echo "# 概念の辞書の索引"
    echo
    echo "同期スクリプト（dev-management の scripts/sync.sh・sync.ps1）が作る。手で直さない。Git には入れない。"
    echo "説明を書く前にこの表で語を探し、項目があればそのファイルを開いて、説明の言い回しを使う。「不要」の語には括弧の説明を付けない。"
    echo
    echo "| 見出し | 解説の要否 | ファイル |"
    echo "|---|---|---|"
    for f in "$dir"/*.md; do
      case "$(basename "$f")" in README.md|_template.md|INDEX.md) continue ;; esac
      head=$(grep -m1 '^# ' "$f" | sed 's/^# //')
      need=$(grep -m1 '^- 解説の要否：' "$f" | sed 's/^- 解説の要否：//')
      echo "| $head | ${need:-（説明が要る）} | $(basename "$f") |"
    done
  } > "$tmp"
  if ! cmp -s "$tmp" "$dir/INDEX.md"; then
    cat "$tmp" > "$dir/INDEX.md"
  fi
  rm -f "$tmp"
}

repo_status() {
  local repo="$1"
  echo "## $(basename "$repo")"
  if [ ! -d "$repo/.git" ]; then
    echo "- 場所: ${repo}（ありません）"
    return
  fi
  echo "- 場所: $repo"
  echo "- リモート: $(remote_url "$repo")"
  echo "- 手元のコミット: $(git -C "$repo" log -1 --format='%h %ci %s' 2>/dev/null)"
  if fetch_repo "$repo"; then
    echo "- GitHub との差: 手元だけ $(git -C "$repo" rev-list --count '@{u}..HEAD' 2>/dev/null) 件、GitHub だけ $(git -C "$repo" rev-list --count 'HEAD..@{u}' 2>/dev/null) 件"
  else
    echo "- GitHub との差: 取得できませんでした（ネットワークか、認証の期限切れ）"
  fi
  local dirty
  dirty=$(git -C "$repo" status --porcelain --untracked-files=no | wc -l | tr -d ' ')
  echo "- 未コミットの変更: $dirty ファイル"
}

status() {
  echo "# dev-management の状態（$(uname -s)）"
  repo_status "$PUB"
  [ -f "$PUB/plugins/dev-management/.claude-plugin/plugin.json" ] &&
    echo "- 版: $(grep -o '"version": *"[^"]*"' "$PUB/plugins/dev-management/.claude-plugin/plugin.json" | sed 's/.*"\([^"]*\)"$/\1/')"
  local state
  state="$(test_hook_state)"
  case "$state" in
    on) echo "- コミットの直前のテスト: 動く" ;;
    off) echo "- コミットの直前のテスト: 動かない（sync.sh を実行すると設定される）" ;;
    *) echo "- コミットの直前のテスト: 動かない（${state}）" ;;
  esac
  repo_status "$PRI"
  [ -e "$PRI/.read-only" ] && echo "- 読むだけの印（.read-only）: あり" || echo "- 読むだけの印（.read-only）: なし"
  echo "## Skill の置き場所（${SKILLS_LINK_DIR}）"
  if [ -d "$SKILLS_LINK_DIR" ]; then
    local e
    for e in "$SKILLS_LINK_DIR"/*; do
      [ -e "$e" ] || [ -L "$e" ] || continue
      if [ -L "$e" ]; then
        if [ -e "$e" ]; then echo "- $(basename "$e") → $(readlink "$e")"
        else echo "- $(basename "$e") → $(readlink "$e")（リンク先がありません）"; fi
      else
        echo "- $(basename "$e")（リンクではなくフォルダ）"
      fi
    done
  else
    echo "- フォルダがありません"
  fi
  echo "## Copilot の個人設定（${COPILOT_FILE}）"
  if [ -f "$COPILOT_FILE" ]; then
    grep -qF "$START" "$COPILOT_FILE" && echo "- device-instructions の目印: あり" || echo "- device-instructions の目印: なし"
  else
    echo "- ファイルがありません"
  fi
  echo "## Claude Code の個人設定（~/.claude/CLAUDE.md）"
  if grep -qF 'dev-management-private/device-instructions.md' "$HOME/.claude/CLAUDE.md" 2>/dev/null; then
    echo "- device-instructions の読み込み: あり"
  else
    echo "- device-instructions の読み込み: なし"
  fi
  # 試用のログ（plugins/dev-management/core/scripts/trial_log.py）。正式運用に移るときは、この下の4行を消す
  local log="${DEV_MANAGEMENT_TRIAL_LOG:-$HOME/.dev-management/trial-log}"
  echo "## 試用のログ（${log}）"
  if [ -f "$log/on" ]; then echo "- 記録: する（$(ls "$log"/*.jsonl 2>/dev/null | wc -l | tr -d ' ') 日分）"
  else echo "- 記録: しない（始めるときは mkdir -p \"$log\" && touch \"$log/on\"）"; fi
}

case "${1:-}" in
  --status) status; exit 0 ;;
  --index) build_dict_index; exit 0 ;;
esac

pull "$PUB"
pull "$PRI"
enable_tests
relink
refresh_copilot
build_dict_index
exit 0
