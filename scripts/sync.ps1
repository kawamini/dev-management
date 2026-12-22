# dev-management と dev-management-private を GitHub の最新にする（Windows の PowerShell）。
#
#   powershell -ExecutionPolicy Bypass -File <dev-management>\scripts\sync.ps1           更新する
#   powershell -ExecutionPolicy Bypass -File <dev-management>\scripts\sync.ps1 -Status   何も変えずに、今の状態を一覧で出す
#   powershell -ExecutionPolicy Bypass -File <dev-management>\scripts\sync.ps1 -Index    取り込みはせず、概念の辞書の索引（dictionary\INDEX.md）だけを作り直す
#
# - dev-management の場所は、このスクリプトの置き場所から割り出す（どのフォルダに clone してもよい）
# - dev-management-private は $HOME\dev-management-private に固定（Skill と device-instructions.md がこの場所を参照するため）
# - 両方のリポジトリを fast-forward でだけ更新する。追跡中のファイルに未コミットの変更があるとき、
#   手元と GitHub の両方に別のコミットがあるときは、書き換えずに知らせる
# - $HOME\.agents\skills があるときだけ、Skill へのジャンクションを張り直し、切れたものを消す
# - $HOME\.copilot\copilot-instructions.md に目印があるときだけ、目印の間を最新の device-instructions.md で作り直す
# - dev-management をコミットする直前にテスト（scripts/test/run.py）が動くように、Git の設定 core.hooksPath を入れる。
#   ほかの設定や、手で置いた Git の hook があれば、書き換えずに知らせる
# - push はしない。認証の入力も求めない（求められる状況なら、知らせて終わる）
#
# このファイルは BOM 付きの UTF-8 で保存する（Windows PowerShell 5.1 が日本語を正しく読むため）。

param([switch]$Status, [switch]$Index)

$Pub = Split-Path -Parent $PSScriptRoot
$Pri = Join-Path $HOME 'dev-management-private'
$SkillsDir = Join-Path $HOME '.agents\skills'
$CopilotFile = Join-Path $HOME '.copilot\copilot-instructions.md'
$Start = '<!-- dev-management-private:start -->'
$End = '<!-- dev-management-private:end -->'

$env:GIT_TERMINAL_PROMPT = '0'
$env:GCM_INTERACTIVE = 'never'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

function Say([string]$m) { Write-Output "[dev-management sync] $m" }

# git を実行して、標準出力（文字列）を返す。終了コードは $LASTEXITCODE に残る
function G { $out = & git @args 2>$null; if ($null -eq $out) { '' } else { ($out | Out-String).Trim() } }

function Get-RemoteUrl([string]$repo) {
  (G -C $repo remote get-url origin) -replace '(https?://)[^/@]+@', '$1<認証情報を伏せた>@'
}

function Test-Fetch([string]$repo) {
  # 30 秒で打ち切る。認証の入力待ちで止まらないようにするため
  $job = Start-Job -ScriptBlock {
    param($r)
    $env:GIT_TERMINAL_PROMPT = '0'; $env:GCM_INTERACTIVE = 'never'
    & git -C $r fetch -q 2>$null
    $LASTEXITCODE
  } -ArgumentList $repo
  if (Wait-Job $job -Timeout 30) {
    $code = Receive-Job $job
    Remove-Job $job -Force
    return ($code -eq 0)
  }
  Stop-Job $job; Remove-Job $job -Force
  return $false
}

function Update-Repo([string]$repo) {
  $name = Split-Path -Leaf $repo
  if (-not (Test-Path (Join-Path $repo '.git'))) {
    Say "${name}: $repo がありません（README の「導入」を参照）"; return
  }
  if (-not (Test-Fetch $repo)) {
    Say "${name}: GitHub から取得できませんでした。ネットワークか、認証（トークンの期限切れなど）が原因です。手元の版のまま使います"; return
  }
  G -C $repo rev-parse -q --verify '@{u}' | Out-Null
  if ($LASTEXITCODE -ne 0) { Say "${name}: 追跡するリモートのブランチがありません"; return }
  $ahead = [int](G -C $repo rev-list --count '@{u}..HEAD')
  $behind = [int](G -C $repo rev-list --count 'HEAD..@{u}')
  if ($behind -gt 0) {
    if ((G -C $repo status --porcelain --untracked-files=no) -ne '') {
      Say "${name}: GitHub に新しいコミットが $behind 件ありますが、未コミットの変更があるので更新しませんでした"
    } elseif ($ahead -gt 0) {
      Say "${name}: 手元と GitHub の両方に別のコミットがあります（手元 $ahead 件、GitHub $behind 件）。更新しませんでした"
    } else {
      G -C $repo merge --ff-only -q '@{u}' | Out-Null
      if ($LASTEXITCODE -eq 0) { Say "${name}: GitHub の新しいコミット $behind 件を取り込みました" }
      else { Say "${name}: 更新に失敗しました" }
    }
  } elseif ($ahead -gt 0) {
    Say "${name}: push していないコミットが $ahead 件あります（この PC からは push しない）"
  }
}

function Get-LinkTarget($item) {
  if ($item.LinkType) { return @($item.Target)[0] }
  return $null
}

function Update-Links {
  if (-not (Test-Path $SkillsDir)) { return }
  $src = Join-Path $Pub 'plugins\dev-management\skills'
  foreach ($d in Get-ChildItem -Directory $src) {
    $link = Join-Path $SkillsDir $d.Name
    if (Test-Path $link) {
      $item = Get-Item $link -Force
      if (-not $item.LinkType) {
        Say "$($d.Name): $SkillsDir にリンクではなくフォルダ（コピー）があるので、更新していません"; continue
      }
      if ((Get-LinkTarget $item) -eq $d.FullName) { continue }
      $item.Delete()
    }
    # Windows はジャンクション（管理者権限なしで作れる）。PowerShell 7 の Linux・macOS ではシンボリックリンク
    $type = if ($IsWindows -eq $false) { 'SymbolicLink' } else { 'Junction' }
    New-Item -ItemType $type -Path $link -Target $d.FullName | Out-Null
  }
  foreach ($item in Get-ChildItem $SkillsDir -Force) {
    $t = Get-LinkTarget $item
    if ($t -and -not (Test-Path $t)) {
      $item.Delete()
      Say "消えた Skill のリンクを外しました: $($item.Name)"
    }
  }
}

# dev-management をコミットする直前に、テストが自動で動くようにする。
# core.hooksPath を設定すると .git/hooks/ の hook は動かなくなるので、手で置いたものがあるときは設定しない
$TestHooks = 'scripts/git-hooks'
function Get-TestHookState {
  $now = G -C $Pub config core.hooksPath
  if ($now -eq $TestHooks) { return 'on' }
  if ($now) { return "Git の設定 core.hooksPath が別のフォルダ（${now}）になっている" }
  $dir = Join-Path (G -C $Pub rev-parse --absolute-git-dir) 'hooks'
  $own = @(Get-ChildItem -File $dir -ErrorAction SilentlyContinue | Where-Object { $_.Name -notlike '*.sample' })
  if ($own.Count -gt 0) { return '.git/hooks/ に、手で置いた hook がある' }
  return 'off'
}

function Enable-Tests {
  if (-not (Test-Path (Join-Path $Pub '.git')) -or -not (Test-Path (Join-Path $Pub "$TestHooks/pre-commit"))) { return }
  $state = Get-TestHookState
  if ($state -eq 'on') { return }
  if ($state -eq 'off') {
    G -C $Pub config --local core.hooksPath $TestHooks | Out-Null
    if ($LASTEXITCODE -eq 0) { Say 'dev-management をコミットする直前に、テストが自動で動くようにしました' }
    else { Say 'コミットの直前にテストを動かす設定（core.hooksPath）を書き込めませんでした' }
    return
  }
  Say "コミットの直前にテストを動かす設定をしていません。${state}ためです"
}

function Update-Copilot {
  if (-not (Test-Path $CopilotFile)) { return }
  $src = Join-Path $Pri 'device-instructions.md'
  if (-not (Test-Path $src)) { return }
  $lines = [System.IO.File]::ReadAllLines($CopilotFile, [System.Text.Encoding]::UTF8)
  if ($lines -notcontains $Start) { return }
  $kept = New-Object System.Collections.Generic.List[string]
  $skip = $false
  foreach ($l in $lines) {
    if ($l -eq $Start) { $skip = $true; continue }
    if ($l -eq $End) { $skip = $false; continue }
    if (-not $skip) { $kept.Add($l) }
  }
  $kept.Add($Start)
  foreach ($l in [System.IO.File]::ReadAllLines($src, [System.Text.Encoding]::UTF8)) { $kept.Add($l) }
  $kept.Add($End)
  $new = ($kept -join "`n") + "`n"
  $old = [System.IO.File]::ReadAllText($CopilotFile, [System.Text.Encoding]::UTF8)
  if (($old -replace "`r`n", "`n") -ne $new) {
    [System.IO.File]::WriteAllText($CopilotFile, $new, (New-Object System.Text.UTF8Encoding($false)))
    Say 'Copilot の個人設定の device-instructions を最新にしました'
  }
}

# 概念の辞書の見出しと「不要」の印を、dictionary\INDEX.md の表にまとめる。
# INDEX.md は Git に入れない（.gitignore 済み）。中身が変わったときだけ書き直す
function Update-DictIndex {
  $dir = Join-Path $Pri 'dictionary'
  if (-not (Test-Path $dir)) { return }
  $rows = New-Object System.Collections.Generic.List[string]
  $rows.Add('# 概念の辞書の索引')
  $rows.Add('')
  $rows.Add('同期スクリプト（dev-management の scripts/sync.sh・sync.ps1）が作る。手で直さない。Git には入れない。')
  $rows.Add('説明を書く前にこの表で語を探し、項目があればそのファイルを開いて、説明の言い回しを使う。「不要」の語には括弧の説明を付けない。')
  $rows.Add('')
  $rows.Add('| 見出し | 解説の要否 | ファイル |')
  $rows.Add('|---|---|---|')
  foreach ($f in Get-ChildItem -File (Join-Path $dir '*.md') | Sort-Object Name) {
    if (@('README.md', '_template.md', 'INDEX.md') -contains $f.Name) { continue }
    $lines = [System.IO.File]::ReadAllLines($f.FullName, [System.Text.Encoding]::UTF8)
    $head = ($lines | Where-Object { $_ -like '# *' } | Select-Object -First 1) -replace '^# ', ''
    $need = ($lines | Where-Object { $_ -like '- 解説の要否：*' } | Select-Object -First 1) -replace '^- 解説の要否：', ''
    if (-not $need) { $need = '（説明が要る）' }
    $rows.Add("| $head | $need | $($f.Name) |")
  }
  $new = ($rows -join "`n") + "`n"
  $path = Join-Path $dir 'INDEX.md'
  $old = if (Test-Path $path) { [System.IO.File]::ReadAllText($path, [System.Text.Encoding]::UTF8) } else { '' }
  if ($old -ne $new) {
    [System.IO.File]::WriteAllText($path, $new, (New-Object System.Text.UTF8Encoding($false)))
  }
}

function Show-RepoStatus([string]$repo) {
  Write-Output "## $(Split-Path -Leaf $repo)"
  if (-not (Test-Path (Join-Path $repo '.git'))) { Write-Output "- 場所: $repo（ありません）"; return }
  Write-Output "- 場所: $repo"
  Write-Output "- リモート: $(Get-RemoteUrl $repo)"
  Write-Output "- 手元のコミット: $(G -C $repo log -1 --format='%h %ci %s')"
  if (Test-Fetch $repo) {
    Write-Output "- GitHub との差: 手元だけ $(G -C $repo rev-list --count '@{u}..HEAD') 件、GitHub だけ $(G -C $repo rev-list --count 'HEAD..@{u}') 件"
  } else {
    Write-Output '- GitHub との差: 取得できませんでした（ネットワークか、認証の期限切れ）'
  }
  $dirty = @((G -C $repo status --porcelain --untracked-files=no) -split "`n" | Where-Object { $_ -ne '' }).Count
  Write-Output "- 未コミットの変更: $dirty ファイル"
}

function Show-Status {
  Write-Output '# dev-management の状態（Windows）'
  Show-RepoStatus $Pub
  $pj = Join-Path $Pub 'plugins\dev-management\.claude-plugin\plugin.json'
  if (Test-Path $pj) {
    $v = (Get-Content -Raw -Encoding UTF8 $pj | ConvertFrom-Json).version
    Write-Output "- 版: $v"
  }
  $state = Get-TestHookState
  if ($state -eq 'on') { Write-Output '- コミットの直前のテスト: 動く' }
  elseif ($state -eq 'off') { Write-Output '- コミットの直前のテスト: 動かない（sync.ps1 を実行すると設定される）' }
  else { Write-Output "- コミットの直前のテスト: 動かない（${state}）" }
  Show-RepoStatus $Pri
  if (Test-Path (Join-Path $Pri '.read-only')) { Write-Output '- 読むだけの印（.read-only）: あり' }
  else { Write-Output '- 読むだけの印（.read-only）: なし' }
  Write-Output "## Skill の置き場所（$SkillsDir）"
  if (Test-Path $SkillsDir) {
    foreach ($item in Get-ChildItem $SkillsDir -Force) {
      $t = Get-LinkTarget $item
      if ($t) {
        if (Test-Path $t) { Write-Output "- $($item.Name) → $t" }
        else { Write-Output "- $($item.Name) → $t（リンク先がありません）" }
      } else {
        Write-Output "- $($item.Name)（リンクではなくフォルダ）"
      }
    }
  } else {
    Write-Output '- フォルダがありません'
  }
  Write-Output "## Copilot の個人設定（$CopilotFile）"
  if (Test-Path $CopilotFile) {
    if ((Get-Content -Encoding UTF8 $CopilotFile) -contains $Start) { Write-Output '- device-instructions の目印: あり' }
    else { Write-Output '- device-instructions の目印: なし' }
  } else {
    Write-Output '- ファイルがありません'
  }
  # 試用のログ（plugins/dev-management/core/scripts/trial_log.py）。正式運用に移るときは、この下の4行を消す
  $log = if ($env:DEV_MANAGEMENT_TRIAL_LOG) { $env:DEV_MANAGEMENT_TRIAL_LOG } else { Join-Path $HOME '.dev-management\trial-log' }
  Write-Output "## 試用のログ（$log）"
  if (Test-Path (Join-Path $log 'on')) { Write-Output "- 記録: する（$(@(Get-ChildItem -Path $log -Filter *.jsonl -ErrorAction SilentlyContinue).Count) 日分）" }
  else { Write-Output "- 記録: しない（始めるときは、フォルダ $log に空のファイル on を作る）" }
}

if ($Status) { Show-Status; exit 0 }
if ($Index) { Update-DictIndex; exit 0 }

Update-Repo $Pub
Update-Repo $Pri
Enable-Tests
Update-Links
Update-Copilot
Update-DictIndex
exit 0
