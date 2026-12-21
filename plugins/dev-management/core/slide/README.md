# slide — 解説スライドの資料と道具

工程表「スライドを作る」（`core/flows/make-slide.md`）で使う、形の骨組みと例、図の種類ごとの規則、部品、道具を置く場所。どの形のスライドにも効く規則はノウハウ（`core/knowledge/slide-*.md`）にあり、工程のファイルを開くと hook が渡す。ここに置くのは、設計書で選ばれたものだけを作るエージェントが開く資料である。

```text
slide/
├── README.md                このファイル。ファイルの構成、道具の使い方、まだ決まっていないこと
├── PARTS.md                 使ってよい部品と、写して使える HTML
├── FEEDBACK.md              スライドへの指摘の記録
├── figures/                 図の種類ごとの規則（どの図にも効く規則は knowledge/slide-writing.md）
│   ├── position.md          位置・向き・寸法
│   ├── signal-time.md       信号と時間
│   ├── value-criterion.md   数値と判断の基準
│   └── box-arrow.md         箱と矢印
├── forms/<番号>_<形の名前>/   形ごとのフォルダ（8つ。形の一覧は knowledge/slide-request.md の「形を選ぶ」）
│   ├── FORM.md              その形のページの組み方と、その形の規則
│   ├── 00_skeleton.html     骨組み
│   └── 01_〜.html            例（分野の違うものを3つか4つ）
├── common/                  どのスライドも読み込む、見た目と動き
└── tools/
    ├── check.py             スライドを機械で点検する
    ├── shoot.py             スライドの各ページを画像にする
    └── _gecko.py            check.py と shoot.py が使う、Firefox を外から動かす部分
```

## スライドの置き場

スライドは、試行の `report/` に置く（ノウハウ `knowledge/trial-report.md`）。質問への解説は `10_<内容>.html` 以降、決めたことの解説（ステップのスライド）は `steps/<番号>_<内容>.html`、全体の解説は `03_slides.html` である。スライドは、置いた `report/` の `common/`（この `common/` を写したもの）を読み込む。設計書は、同じ `report/` の `.design/` に、スライドと同じ名前の md で置く。

## 見方と点検

HTML をブラウザで開き、← → キーでページを送る。数式と改行の処理はネットから読むので、ネットにつながった状態で開く。`common/` を参照しているので、HTML だけを別の場所に移すと表示が崩れる。

```bash
python3 <core の場所>/slide/tools/check.py <ファイル>.html
python3 <core の場所>/slide/tools/shoot.py <ファイル>.html
```

- `check.py` は、ブラウザで開いて、表示された位置と大きさを測り、はみ出し、小さすぎる文字、句読点、改行の位置、PARTS.md に無い部品などを見つける。見つけたものを、規則の本文で知らせる。誤りがあれば終了コードが 1 になる。ページ数は知らせるだけで、誤りにしない
- `shoot.py` は、数式の描画と改行の処理が終わるのを待ってから、各ページを撮る。試行の `report/` の HTML なら、その試行の `outputs/shots/<ファイル名>/p1.png` 〜 に、それ以外は HTML と同じフォルダの `shots/<ファイル名>/p1.png` 〜 に置く

check.py と shoot.py は、Python 3、Firefox、geckodriver（Firefox を外から動かすプログラム）が要る。会社の PC で使うときは、この3つが入っているかを先に確かめる。

## まだ決まっていないこと

- 区画の名札：試作で各形に決めた名札（「前提」「定義」など）と、名札が説明より先に出て読めなかった指摘（`FEEDBACK.md` の記録4）とを、どうそろえるか
- スライドへの指摘の記録1、2、4を、規則にするか。記録3と5は規則にした
- 図の中の文字を 15px 以上にした理由
- 数式を説明する形と、位置・向き・寸法の図の規則と例
- 形のフォルダの例は、試作のときに作ったもので、その後に足した規則（check.py が点検しないもの）で確かめ直していない
- 作るエージェントは Claude で考えている。会社の PC で GitHub Copilot などから使うときの形は、別に決める
