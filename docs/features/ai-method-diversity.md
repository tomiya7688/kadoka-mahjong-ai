# AIの評価の手法: 手牌の種類数（多様さ）

## 要約

- 目的: 打牌の評価として、捨てた後の手牌に残る異なる牌の種類の数（多様さ）を部品にします。
- 状態: 実装済み（登録済み）。部品 `DiversityComponent` は `EXTENDED_COMPONENTS`（`src/mahjong/registry.py`）に加えました。既定の `COMPONENTS` は変えていません。
- 最終確認日: 2026-12-18
- 親ページ: [AI部品の設計](ai-components.md)

## 背景と範囲

- 同じ種類の牌を重ねて持つより、いろいろな種類の牌を持つ手の方が、形を作る選択肢が広いと考えます。その考えを、点数として測れる形にします。
- 範囲内: 種類数の定義、部品の形、テストの方法。
- 範囲外: `COMPONENTS` への登録と重みの決定（別の作業単位）。対局の実行から使う経路。

## 決定

1. **種類数の定義**: 捨てた後の手牌（`view.own_hand`）で、枚数が1以上の牌の種類の数とします。同じ種類を複数持っていても、種類は1と数えます。捨てる種類は、1枚減らした後の枚数で判定します。
2. **打牌の点数**: 捨てた後に残る種類数をそのまま点数にします（多様なほど大きい）。
3. **和了と見送り**: ツモ和了・ロン和了は `components.WIN_SCORE` を点数にします。見送り（`pass`）と、その他の行動は 0 とします。
4. **部品の形**: `components.Component` と同じ形（`name = "diversity"` と `scores(view)`）を満たします。`components.py` は変更しません。
5. **登録の扱い**: `COMPONENTS` への登録は、別の作業で重みと合わせて決めます。この文書の時点では、`make_policy` から名前で選べません。

## テスト方法

- テストは `tests/test_method_diversity.py` にあります。実行は `python3 -m pytest -q tests/test_method_diversity.py` です。
- 1m を2枚、2m〜9m と 1p〜4p を1枚ずつ持つ14枚の手を使います（異なる種類は 13）。
  - 重複の 1m を捨てても種類数は 13 のままです。
  - 孤立した 2m を捨てると種類数は 12 になります。
- 和了（`tsumo`、`ron`）は `WIN_SCORE`、見送り（`pass`）は 0 であることを確かめます。
- 種類数の計算が手牌を変えないことも確かめます。

## 影響

- 追加: `src/mahjong/method_diversity.py`、`tests/test_method_diversity.py`、この文書です。
- 変更しません: `src/mahjong/components.py`、`docs/features/ai-components.md`、`docs/README.md`。
