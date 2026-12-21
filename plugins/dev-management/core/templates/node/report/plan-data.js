// 計画の HTML の中身（dev-management のノウハウ `core/knowledge/plan-page.md` の「データの項目」）。
// trials/<ID>/report/plan-data.js に写し、エージェントが書き換える。plan.html はこれを表示するだけ。
// file:// で開いても読めるように、JSON ではなく <script> で読み込む形にしている。
window.PLAN = {
  trial: "T000-slug",
  title: "<試行の名前>",
  purpose: "<目的。01_purpose.md と同じもの>",
  goalState: "<目標の状態。01_purpose.md と同じもの>",
  updated: "YYYY-MM-DD",
  status: "running",            // running / paused / abandoned / valid / invalid（ノード本体の status と同じ値）

  now: {
    step: 1,                    // 実施中のステップの番号
    doing: "<今していること>",
    topic: ""                   // 一時中断（paused）のときだけ：何を議論しているか
  },

  // abandoned: { reason: "<中断した理由>", step: 0 },   // 中断したときだけ書く

  steps: [
    {
      no: 1, name: "<ステップの名前>", status: "todo",   // done / doing / todo
      kind: "near",                                        // near（実行に近い）/ far（実行から遠い）
      goal: "", judge: "",                                 // ステップのゴールを決めたときに書く
      decided: [], result: "",                             // ステップを閉じたときに書く
      md: "", slide: "",                                   // 例："steps/01_choose-simulator.md"
      history: []                                          // 計画を変えたとき：{ date: "", change: "", reason: "" }
    }
  ],

  memos: [
    // { text: "<試したい、調べたいが、今の流れには入れないこと>", from: 1, done: false }
  ]
};
