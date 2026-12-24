# 解説スライドの部品

解説スライドで使ってよい部品の一覧と、そのまま写して使える HTML である。いつ、どの部品を使うかの規則は `core/knowledge/slide-writing.md`、図の種類ごとの規則は `figures/` にある。見た目は `common/slides.css` が決めるので、`style="..."` は書かない。

実際の使い方は、形のフォルダ（`forms/<形>/`）の例（`01_`〜）を見るのが早い。新しいスライドは、例の HTML をコピーして中身を差し替えて作る。

## 1. ファイルの外側

```html
<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>〈形の番号〉 〈概念の名前〉</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js"></script>
<link rel="stylesheet" href="../common/slides.css">
</head>
<body>
<div id="deck">
  （ここにページを並べる）
</div>
<script src="../common/slides.js"></script>
<script defer src="../common/phrase.js"></script>
</body>
</html>
```

上の HTML は、編集用の HTML（`.src/` の中に置くもの）の形である。`../common/` は、`.src/` と `common/` が並んでいる形で書いてあるので、`.src/` から `common/` へのパスに直して使う（`report/.src/` に置くなら `../common/`、`report/steps/.src/` に置くなら `../../common/`）。`<link>` と `<script>` の行は、`common/` へのパスのほかは変えない。`tools/single.py` が、この行を目印にして、中身を埋め込むためである。

## 2. ページ

```html
<section class="slide">
  <div class="band">〈見出し〉</div>
  <div class="body3 lay-lr">
    （区画を2つ）
  </div>
  <div class="foot"><span>〈形の名前と，例の名前〉</span><span class="pg"></span></div>
</section>
```

| 部品 | 使うところ |
|---|---|
| `.band` | 見出しの帯。〈概念〉とは／〈概念〉：〜 |
| `.body3 lay-lr` | 区画を左右に並べる。左が狭く（5）、右が広い（7） |
| `.body3 lay-lr even` | 区画を左右に同じ幅で並べる。2つを同じ重さで見比べるとき（問題から手段の形の1・2ページ目 など） |
| `.body3 lay-tb` | 区画を上下に並べる。上は中身の高さ、下は残りの高さ |
| `.foot` | 足。左に形と例の名前。右の `.pg` にはページ番号が自動で入る |

## 3. 区画

```html
<div class="panel">
  <div class="phead"><span class="h">硬貨を10回投げて，表が7回</span></div>
  （中身）
</div>
```

| 部品 | 使うところ |
|---|---|
| `.panel` | 区画。本題（定義・例・違い・使われる場所）。枠と地の色は付かない |
| `.panel.quiet` | 名札の色を変えた区画。前提とまとめ |
| `.phead` | 区画の頭。区画の最初に必ず置き、その区画で言うことの文（`.h`）を入れる |
| `.ptag` | 名札。書く語は、形の `FORM.md` に従う |
| `.h` | 区画で言うこと |
| `.h.def` | 定義の文（少し大きい） |
| `.h.sub` | まとめの頭の補足（小さく薄い） |
| `.pair` | 区画の中を左右に分ける。左（7）に図、右（5）に読み方 |
| `.pair.wide` | 左（8）に横長の図、右（3）に短い行 |
| `.stack` | `.pair` の右の列で、行と注を縦に積む |

## 4. 文の部品

### 番号付きの段（順に起こること）

```html
<ol class="chain">
  <li>学習では，出力の誤差を，出力側から入力側へ層ごとに伝え，各層の値を直す．</li>
  <li>伝える信号（勾配）は，層を通るたびに掛け算で変わる．</li>
  <li>層が多いと，入力に近い層ほど信号が弱まり，値が直らない．</li>
</ol>
```

ページを分けた後半のページで、前のページの段の続きの番号から始めるときは、`from-<番号>` を足す（2〜9）。例：4から始めるなら `<ol class="chain from-4">`。

### 名札付きの行（並べるだけのこと、図の読み方）

```html
<div class="rows">
  <span class="lb k1">橙の道</span><span>入力 (1.0, 2.0) をそのまま運ぶ．</span>
  <span class="lb k2">青の値</span><span>層が計算した差分 (0.1, −0.3)．</span>
  <span class="lb">分かること</span><span>層の計算が 0 に近くても，入力は次へ渡る．</span>
</div>
```

名札（`.lb`）と説明（`span`）を、必ず対にして並べる。名札の色は、図の中の同じものの色に合わせる（`k1` 橙、`k2` 青、無しは紺）。

### 式と記号の意味

```html
<div class="eqrow"><div class="eq">$y = x + F(x)$</div>
  <div class="rows"><span class="lb">$x$</span><span>層の入力</span><span class="lb k2">$F(x)$</span><span>層が計算した値</span></div></div>
```

### 見比べる箱

```html
<div class="vs">
  <div class="card"><h4 class="k1">残差接続（ResNet など）</h4>(1.0, 2.0) + (0.1, −0.3) → (1.1, 1.7)<br><b>2個のまま</b></div>
  <div class="ar">⇄</div>
  <div class="card"><h4 class="k2">連結（DenseNet など）</h4>並べる → (1.0, 2.0, 0.1, −0.3)<br><b>4個に増える</b></div>
</div>
```

箱の最後の行に、違いの要点を太字（`<b>`）で書く。

### 縦に並べた段（語の分解、段の流れ）

```html
<div class="vflow">
  <div class="card"><h4>① スペクトログラム</h4><span>短い区間ごとにフーリエ変換し，時間の順に並べた表にする．</span></div><div class="ar">▼</div>
  <div class="card"><h4>② メル</h4><span>周波数の軸を，耳の聞こえ方に合わせて区切り直す．</span></div><div class="ar">▼</div>
  <div class="card"><h4>③ 対数</h4><span>強さを対数で縮める．</span></div>
</div>
```

### keybox、注、まとめ

```html
<div class="keybox">どの処理も「入力＋その処理の計算」を次へ渡すので，ブロックを深く重ねても学習が進みやすい．</div>
<div class="note">値は livekit-wakeword の設定．図は，列と帯域の数を減らして描いた．</div>
<div class="sum3">
  <div><span class="lb">何か</span>層の出力に，その層の入力を足して次へ渡す作り．</div>
  <div><span class="lb">何に効くか</span>勾配が入力を運ぶ道を通るので，層を深くしても弱まらない．</div>
  <div><span class="lb">どこで</span>Conformer など，層を深く重ねるモデルの各処理．</div>
</div>
```

| 部品 | 使うところ |
|---|---|
| `.keybox` | 強調。そのページで読み手に持ち帰ってほしい1文を入れる。区画の頭の文の言い直しには使わない。1区画に1つまで |
| `.mine` | 書き手の場面に限った中身（書き手の環境、経緯）。`<div class="mine"><span class="lb">私の場合</span><span>（書き手がどうしたかの文）</span></div>` の形で、区画の最後に置く |
| `.note` | 図の記号の意味、値の出どころ、語の短い説明 |
| `.sum3` | まとめの区画の3つ |
| `<table>` | 値を並べて比べるとき。見出しは、何を・どの単位で数えたかが分かる語にする |
| `<table class="txt">` | 文を並べる表（段階や分類の形の、分類ごとの表など）。どの列も左寄せになる。数値の表は `class` を付けず、右寄せのままにする |
| `.k1` `.k2` | 文の中で、図と同じ色にしたい語 |
| `<b>` | 箱の中の要点 |
| `<br>` | 式を次の行に送るときと、見比べる箱の中の行の区切りだけ |

## 5. 図の作り方

### 図の枠

```html
<div class="svgfig fig-main"><svg preserveAspectRatio="xMidYMin meet" viewBox="0 0 600 300" font-family="Noto Sans CJK JP, sans-serif">
  （図の中身）
</svg></div>
```

- 主役の図（定義・例・使われる場所）は `fig-main`、補う図（前提・違い）は `fig-sub`。
- 処理の流れの形などで、流れを2ページ以上に分けて大きく描く図は `fig-flow`（高さ 400px まで）。
- `<svg>` には `viewBox`、`preserveAspectRatio="xMidYMin meet"`、`font-family` を必ず付ける。`width` と `height` は付けない。
- 図の中の余白は、表示のときに自動で削られる（`common/slides.js`）。viewBox の大きさは、図がはみ出さない程度に取ればよい。

### 図の中の文字の大きさ

図は、枠の幅いっぱいに縮めたり広げたりして描かれる。そのため、viewBox の中で書いた文字の大きさのままでは表示されない。目安は次のとおりで、表示されたときに 15px 以上になっているかは、`tools/check.py` が確かめる。

| 図を置く場所 | 表示される幅のおよそ | viewBox の幅が 600 のときの文字の大きさ |
|---|---|---|
| 1ページ目の右（定義） | 640px | 18〜24 |
| 2ページ目の `.pair` の左（例） | 650px | 18〜24 |
| 3ページ目の上（使われる場所） | 1150px（横長なら高さ 270px で止まる） | 横長の図なら viewBox の幅を 1100 にして 18〜22 |
| 1ページ目の左（前提） | 450px | 22〜26 |

### 色

| 色 | 値 | 意味 |
|---|---|---|
| 橙 | `#d55e00` | その概念が当たる箇所、注目してほしい箇所 |
| 青 | `#0072b2` | 比べる相手、計算した値 |
| 紺 | `#3e5468` | ふつうの線・箱 |
| 文字 | `#2b3038` | ふつうの文字 |
| 薄い文字 | `#626a74` | 軸の目盛り、補足 |
| 箱の地 | `#fafaf8` か、下の濃淡 | |

### 少しだけ付ける見た目（影、箱の濃淡、矢印）

図の中で使うなら、次の `<defs>` をその `<svg>` の最初に写す。名前（`sh`、`bx`、`ah`）は、1ページ目ではそのまま使い、2ページ目からは後ろにページ番号を付ける（2ページ目なら `sh2`、`bx2`、`ah2`。`url(#ah2)` のように、使う側も合わせる）。同じページに同じ `<defs>` が2つあるのは、中身が同じなので問題ない。

名前を分けるのは、次の理由による。ブラウザは、同じ名前がファイルに複数あると、ファイルの中で最初のものを使う。最初のものが隠れているページ（いま表示していないページ）にあると、矢印の先、影、地の濃淡が描かれない。

```html
<defs>
  <filter id="sh" x="-20%" y="-20%" width="140%" height="160%"><feDropShadow dx="0" dy="2" stdDeviation="2" flood-color="#2b3038" flood-opacity=".16"/></filter>
  <linearGradient id="bx" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#e4e9ee"/></linearGradient>
  <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#3e5468"/></marker>
</defs>
```

```html
<!-- 影と濃淡の付いた箱 -->
<rect x="20" y="40" width="220" height="150" rx="12" fill="url(#bx)" stroke="#3e5468" stroke-width="2" filter="url(#sh)"/>
<!-- 印を付けた箱（橙の枠） -->
<rect x="830" y="40" width="220" height="150" rx="12" fill="url(#bx)" stroke="#d55e00" stroke-width="3" filter="url(#sh)"/>
<!-- 矢印 -->
<line x1="246" y1="115" x2="282" y2="115" stroke="#3e5468" stroke-width="2.5" marker-end="url(#ah)"/>
```

