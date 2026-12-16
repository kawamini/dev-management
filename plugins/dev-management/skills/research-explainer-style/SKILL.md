---
name: research-explainer-style
description: "説明を含むもの（論文や技術の解説、技術の質問へのチャットの回答、レポート・スライド・文書）を書くとき、および読み手が出力を読んで止まった質問・指摘に答えるときの入口。書き方の規則と答え方の手順は、このプラグインの core/ に流れ・段・知識のファイルとして置いてあり、この Skill はそこへの道だけを示す。dev-management の hook が発言のたびに入口を入れている環境では、読まなくてよい。発動しない場合＝訳語1つ・数値1つで済む単発の事実確認、雑談、ファイル操作のみの依頼。Also triggers on English requests: explain this paper, how does X work, walk me through, why is this unclear."
---

# 入口（hook が動かない環境のため）

書き方の規則と、止まった質問に答える手順は、このプラグインの `core/` に、流れ・段・知識のファイルとして置いてある（置き方は `core/README.md`）。この Skill には中身を書かない。同じ規則を2か所に書くと、片方だけが直されて食い違うからである。

1. この Skill のフォルダの2つ上（プラグインのフォルダ）にある `core/ENTRY.md` を開く。ENTRY.md の中の `{{ROOT}}` は、そのプラグインのフォルダを指す
2. ENTRY.md の問いを、発言のたびにすべて調べ、当てはまるものをすべて行う。流れ・段・知識のファイルは、ENTRY.md と段のファイルが指すとおりに開く
