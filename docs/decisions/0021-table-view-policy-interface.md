# ADR-0021: 提供の境界の差し込み口は、MJAI から作れる卓の状態（TableView）に統一する

- 状態: 採用 / 日付: 2026-12-06 / 親ページ: [判断記録](README.md)
- 関連: [ADR-0013](0013-ai-plugin-interface.md)（差し込み口の初版）、[ADR-0016](0016-mjai-shared-format.md)、[ADR-0018](0018-converter-in-app-layer.md)、[AIの提供](../features/ai-serving-api.md)

## 状況

差し込み口は二つあった。

- 核（シミュレータ・学習）: `StateView` を受け取り、合法な行動の辞書を返す（[ADR-0013](0013-ai-plugin-interface.md)）。
- 提供（`mahjong_app`）: 手牌の枚数と副露の数だけを受け取り、打牌の種類を返す。

二つの形が違うため、利用者は同じ AI を二度書く必要があった。また、提供の経路で使える情報（捨て牌、ドラ、立直）が打牌の方針に渡らなかった。

## 決定

- 提供の境界の差し込み口は `TableView`（[src/mahjong_app/table_view.py](../../src/mahjong_app/table_view.py)）に統一する。`TableView` は、MJAI のイベントから作れる公開情報だけを持つ。
  - 含める: 自分の座席、門前の牌の種類の枚数、副露の数、ドラの表示牌、全家の捨て牌、全家の立直、場風、自風。
  - 含めない: 他家の手牌（MJAI の仕様で伏せられる）、赤い5の区別（種類だけ）。
- 打牌の方針は `policy(view: TableView) -> int`（打牌の種類）とする。
- 核の `StateView` は、シミュレータと学習の内部で使う。提供の境界では使わない。`TableView` から `StateView` を作ることはできない（局の全体の状態を持たないため）。そのため、核の AI を提供の経路で使うには、局の状態を MJAI に変換する経路を通す（[ADR-0018](0018-converter-in-app-layer.md)）。
- 核の AI を提供経路で使うための変換アダプタ（`StateView` と `TableView` の間の接続）は、この ADR では設計していない。MJAI からの変換だけで両者の入力と返り値の差が解消するとは書かない。接続の設計は未決定である。

## 検討した選択肢

1. 採用案: `TableView` に統一する。利点は、MJAI から作れる情報だけで決まり、提供の経路と Botzone・MJAI Server で同じ AI を使えること。欠点は、核の `StateView` の情報（合法行動の一覧など）を、提供の AI は直接使えないこと。
2. 却下案: 両方の形を残す。利用者が二つの形を覚える必要があるため却下。
3. 却下案: `StateView` を提供の境界に出す。`StateView` を作るには局の全体の状態が要り、MJAI の入力では作れないため却下。

## 結果

- `--ai PATH:FUNC` の関数は `decide(view: TableView) -> int` になる（[AIの提供](../features/ai-serving-api.md)）。
- 見直す条件: 合法行動の一覧や、鳴きの判断を利用者の AI に任せる必要が出たとき。その場合は `TableView` にフィールドを足すか、新しい判断記録を作る。
