# AIの評価の手法: 対子（同じ牌の組）を残す

## 要約

- 目的: トランプやUNOの「同じ札をそろえる」考え方から、対子（同じ牌が2枚以上ある種類の数）を残す打牌を評価する部品を作ります。
- 状態: 実装済み（登録済み）。部品 `PairsComponent` は `EXTENDED_COMPONENTS`（`src/mahjong/registry.py`）に加えました。既定の `COMPONENTS` は変えていません。
- 入力: 自分の視点（`StateView`）だけを使います。相手の手牌は使いません。
- 最終確認日: 2026-12-20
- 親ページ: [AI部品の設計](ai-components.md)

## 背景と範囲

- 同じ牌を2枚そろえておくと、副露や和了の形に近づきやすいと考えます。その考えを、点数として測れる形にします。
- 範囲内: 対子の数え方、打牌の点数、部品の形、テストの方法。
- 範囲外: `COMPONENTS` への登録と重みの決定（別の作業単位）。対局の実行から使う経路。

## 仕様

1. **対子の定義**: その牌の種類の枚数が2枚以上ある種類の数です。3枚や4枚の種類も、対子は1つと数えます。
2. **打牌の点数**: 捨てた後の対子の数から、捨てる前の対子の数を引いた値です。
   - 対子の一方を捨てると -1 になります。
   - 単独の牌を捨てたとき、3枚ある種類から1枚捨てたときは 0 になります。
   - 打牌の点数は 0 以下です。
3. **和了と見送り**: ツモ和了（`tsumo`）とロン和了（`ron`）は `components.WIN_SCORE` を点数にします。見送り（`pass`）と、その他の行動は 0 とします。
4. **点数の形**: 行動の識別子（`components.action_key`）から点数への辞書を返します。
5. **部品の形**: `components.Component` と同じ形（`name = "pairs"` と `scores(view)`）を満たします。`components.py` は変更しません。

## 補足

- 捨てる前の対子の数は、行動によらず一度だけ求めます。
- 手牌（`view.own_hand`）は変えません。比較のための一時的な値だけを使います。
- 対子を崩す打牌を負の点数にするため、重みを正にすると対子を残す方向に働きます。重みの決定は別の作業単位です。

## 検査

- テストは `tests/test_method_pairs.py` にあります。実行は `python3 -m pytest -q tests/test_method_pairs.py` です。
- 1m・2m・3m を2枚ずつ、4m〜9m と 1p〜4p を1枚ずつ持つ14枚の手を使います（対子は 3 種類）。
  - 対子の 1m を捨てると、点数は -1 になります。
  - 単独の 4m を捨てると、点数は 0 になります。
  - 3枚ある種類から1枚捨てると、点数は 0 になります。
- ツモ和了（`tsumo`）とロン和了（`ron`）は `WIN_SCORE`、見送り（`pass`）は 0 であることを確かめます。
- 対子の計算が手牌を変えないことも確かめます。
- `EXTENDED_COMPONENTS` に `pairs` が入り、`COMPONENTS` には入らないことも確かめます。

## 影響

- 追加: `src/mahjong/method_pairs.py`、`tests/test_method_pairs.py`、この文書です。
- 変更: `src/mahjong/registry.py`（`EXTENDED_COMPONENTS` に `pairs` を追加）。
- 変更しません: `src/mahjong/components.py`、`docs/features/ai-components.md`、`docs/README.md`。
