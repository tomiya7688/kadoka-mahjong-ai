# ADR-0026: 数える対象が既存の部品と重なる評価の部品は、重みの決定まで登録しない

- 状態: 採用 / 日付: 2026-12-23 / 親ページ: [判断記録](README.md)

## 要約

数える対象が既存の部品と重なる評価の部品は、登録（`EXTENDED_COMPONENTS` への追加）しません。重みを学習すると、重なる部品どうしの効果が二重に数えられるためです。登録の可否は、重みを決めた後に判断します。対象は uno、mobility、count、fort の四つです。

## 背景

- 評価の部品は、重み付きの合計で行動を選びます（[AIの部品](../features/ai-components.md)）。
- 既存の部品（対子、連の数え上げ、受け入れ枚数など）と同じ牌の数え方をする部品を登録すると、重みの学習で同じ効果が二重に効きます。
- 候補の部品は、次の未マージのブランチにあります。ソースは読むだけで、このADRでは変更しません。
  - `ccr-b951bfe6-p8-uno`（`src/mahjong/method_uno.py`）
  - `ccr-b951bfe6-p8-chess`（`src/mahjong/method_mobility.py`）
  - `ccr-b951bfe6-p7-m-trump`（`src/mahjong/method_count.py`）
  - `ccr-b951bfe6-p7-m-shogi`（`src/mahjong/method_fort.py`）
- 依頼では「ConnectComponent」と書かれていましたが、`origin/main` の実際のクラスは `ConnectionComponent`（名前は `connection`）です。このADRでは `ConnectionComponent` と書きます。

## 決定

1. 数える対象が既存の部品と重なる評価の部品は、`EXTENDED_COMPONENTS` に登録しません。
2. 登録の可否は、重みを決めた後に判断します。重みを決める前に、重なる部品を増やしません。
3. 今回の判断は次のとおりです。

| 部品（候補） | 重なる既存の部品 | 判断 |
| --- | --- | --- |
| uno（`UnoComponent`） | `PairsComponent` | 登録しない。数え方が同じです（同じ種類の枚数が2以上の種類を数える）。 |
| mobility（`MobilityComponent`） | `PairsComponent`、`ConnectionComponent` | 登録しない。対子の数え方は `PairsComponent` と同じで、隣の搭子（差1）は `ConnectionComponent` の連と数える対象が重なります。 |
| count（`CountComponent`） | `UkeireComponent` | 登録しない。捨てた後に形を助ける種類の残り枚数を数えます。これは `UkeireComponent` が使う `discard_ukeire`（受け入れ枚数）と同じ情報です。 |
| fort（`FortComponent`） | `PairsComponent`、`ConnectionComponent` | 登録しない。同じ牌か隣の牌がある牌の枚数を数えるため、対子と連の両方に重なります。 |

注: fort は、`origin/main` では未登録です。ブランチ `ccr-b951bfe6-p7-m-shogi` の `src/mahjong/registry.py` では `EXTENDED_COMPONENTS` に登録されています。このブランチをマージするときは、この登録を外すか、重みの決定後に判断します。

## 検討した選択肢

1. 採用案: 数える対象が重なる部品は、重みの決定まで登録しない。利点は、重みの学習で効果が二重に数えられないことです。欠点は、登録が遅れることです。
2. 却下案: 登録する（部品を増やして、重みで調整させる）。却下理由は、重なる部品は重みの学習で効果が重なり、どちらの重みが効いたか分からなくなるためです。
3. 却下案: 統合する（重なる部品を一つにまとめる）。却下理由は、部品の数え方を変えると既存の `PairsComponent` などの動きも変わり、既存の決定（ADR-0022、ADR-0024）の範囲を超えるためです。

## 影響

- 追加: 本ADR（`docs/decisions/0026-component-registration-policy.md`）です。
- コードは変えません。`src/mahjong/registry.py` の登録も変えません。
- 候補の部品のブランチをマージするときは、登録の行（特に `ccr-b951bfe6-p7-m-trump` の `count`、`ccr-b951bfe6-p7-m-shogi` の `fort`）を、この方針に合わせて扱います。
- 重みを決めた後に、各部品を登録するかを別の判断として記録します。
