# 認識・推論・操作の入出力の形式

## 要約

- 目的: 認識、推論、操作のあいだで受け渡す形式を決め、JSONで読み書きできるようにする（Issue #9）。
- 決定: 観測（1家から見える局の状態）と行動（推論が返す操作）を、JSONで表す。他家の手牌は含めない。
- 状態: 観測と行動の作成・読み込みを実装した（`src/mahjong/interface.py`）。推論の中身（打牌の判断）は含まない。
- 置き換え: この文書の独自の JSON 形式は、[ADR-0016](../decisions/0016-mjai-shared-format.md) により MJAI 形式（[データ形式](dataset-format.md)）に置き換える。以下は、移行の前の記録として残す。
- 最終確認日: 2026-12-04
- 親ページ: [設計書の目次](../README.md)
- 関連機能・ADR: [概要](../architecture/overview.md)、[対局エンジン設計](game-engine.md)、[画面認識と教示](screen-recognition.md)、[操作の設定](operation.md)

## 設計

- 観測（`observe`）: 次の項目を持つ。
  - `version`: 形式の版（現在は1）。
  - `seat`、`turn`: 見ている家と、手番の家。
  - `own_hand`、`own_melds`: 自分の手牌と副露（牌の種類は0〜33）。
  - `other_hand_sizes`: 他家の手牌の枚数だけ。種類は含めない。
  - `discards`、`melds`、`riichi`: 公開情報。
  - `dora_indicators`、`ura_indicators`: 表示牌（槓の数に応じて増える）。
  - `wall_left`: 山の残り枚数。
  - `result`: 局の結果（進行中は null）。
- 行動（`action`）: `{"type": "discard", "kind": 0〜33, "riichi": 真偽}`、`tsumo`、`ron`、`pass` のいずれか。
- 合法な行動の一覧（`legal_actions`）: 手番の家の打牌。ツモ・ロン・副露の窓は未対応。
- 検査: 行動は合法な一覧にあるかを確かめる（`action_is_legal`）。形式が正しくない行動は読み込みで拒否する（`load_action`）。

## 例

観測の一部（JSON）:

```json
{"version": 1, "seat": 0, "turn": 0, "own_hand": [0, 1, 2], "other_hand_sizes": {"1": 13, "2": 13, "3": 13}, "wall_left": 70}
```

打牌の行動（JSON）:

```json
{"type": "discard", "kind": 4, "riichi": false}
```

## 検証

- 観測は、自分の手牌を含み、他家の手牌の並びを含まない（`tests/test_interface.py`）。
- 観測と行動は、JSONに書いて読み戻すと同じ値になる。
- 形式が正しくない行動（未知の種類、範囲外の牌）は拒否される。

## 未解決事項

- 認識結果（牌の並びと確信度）を、観測に含める形式。認識の方式（[ADR-0008](../decisions/0008-recognition-method.md)）の決定後に決める。
- 副露・ツモ・ロンの行動の形式（窓の扱いを含む）。
