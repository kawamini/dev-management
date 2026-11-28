#!/usr/bin/env bash
# dev-management と dev-management-private を GitHub の最新にする（Linux / macOS）。
#
# - 両方のリポジトリを fast-forward でだけ更新する。未コミットの変更があるとき、
#   push していないコミットがあって fast-forward できないときは、書き換えずに知らせる
# - ~/.agents/skills/ があるときだけ、Skill へのリンクを張り直し、切れたリンクを消す
# - ~/.copilot/copilot-instructions.md に目印があるときだけ、目印の間を
#   最新の device-instructions.md で作り直す
# - push はしない
#
# 何も問題が無いときは何も出力しない。Claude Code の SessionStart の hook から
# 呼ぶと、出力はエージェントに渡り、エージェントがユーザーに伝える。

set -u

PUB="$HOME/dev-management"
PRI="$HOME/dev-management-private"
SKILLS_LINK_DIR="$HOME/.agents/skills"
COPILOT_FILE="$HOME/.copilot/copilot-instructions.md"
START='<!-- dev-management-private:start -->'
END='<!-- dev-management-private:end -->'

say() { echo "[dev-management sync] $*"; }

pull() {
  local repo="$1" name
  name="$(basename "$repo")"
  if [ ! -d "$repo/.git" ]; then
    say "$name: $repo がありません（README の「導入」を参照）"
    return
  fi
  if ! timeout 20 git -C "$repo" fetch -q 2>/dev/null; then
    say "$name: GitHub から取得できませんでした（ネットワークか認証）。手元の版のまま使います"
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
  local d l
  for d in "$PUB"/plugins/dev-management/skills/*/; do
    ln -sfn "${d%/}" "$SKILLS_LINK_DIR/$(basename "$d")"
  done
  for l in "$SKILLS_LINK_DIR"/*; do
    if [ -L "$l" ] && [ ! -e "$l" ]; then
      rm "$l"
      say "消えた Skill のリンクを外しました: $(basename "$l")"
    fi
  done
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

pull "$PUB"
pull "$PRI"
relink
refresh_copilot
exit 0
