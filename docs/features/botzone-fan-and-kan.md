# Botzone の和了（8翻）と槓の設計メモ

## 要約

- 目的: Botzone（中国標準麻雀）の bot で、和了（HU）と槓（GANG、BUGANG）を扱えるようにするための、確認済みの仕様と未確認の点を分けて記録する。
- 状態: 番種計算、和了、暗槓・補槓、明槓（他家の打牌への槓）を実装済み（オラクル照合は未実施）。
- 最終確認日: 2026-12-08
- 親ページ: [設計書の目次](../README.md)
- 関連: [AIの接続先（API）](ai-connectors.md)、[ADR-0020](../decisions/0020-public-api-connectors.md)

## 背景と範囲

Botzone の bot は、現在、打牌・ポン・チー・和了（自摸とロン）・暗槓・補槓・明槓を行う（`mahjong_app.botzone`）。実装には、公式の番種計算（fan calculator）と、槓の後の手順の確認が必要だった。このページは、その確認結果と、残りの未確認の点を分けて記す。

## 確認済みの事実（公式の判定ソースより）

出典: `ailab-pku/Chinese-Standard-Mahjong` の `judge/main.cpp`（Botzone の審判）。

- 和了の最低翻数: `8 + 花牌の数` 以上でなければ和了できない。満たさない和了の宣言は、反則（WH）になる。
- 点数（審判の計算式）: 自摸は、和了者に `3 × (8 + 翻数)`、他家にそれぞれ `-(8 + 翻数)`。ロン（打牌での和了）は、和了者に `3 × 8 + 翻数`、放銃者に `-(8 + 翻数)`、他の家に `-8`。
- 和了の宣言（HU）は、自摸の後（`2 Card` への応答）と、他家の打牌への応答（`3 pid PLAY`）の両方でできる。
- 槓への応答（`GANG`、`BUGANG`）は、次の応答で与えられる:
  - 自摸の後: `HU`、`PLAY X`、`GANG X`（暗槓、手牌4枚）、`BUGANG X`（補槓、既存のポンに加える）。
  - 他家の打牌への応答: `PASS`、`HU`、`GANG`（明槓、手牌3枚と打牌）、`PENG X`、`CHI c X`。
  - 槓への応答（槓をされた側の、他家の反応）: `PASS` か `HU`。`HU` は補槓のときだけ有効（抢槓和）。
- 審判の出力の例: `3 p GANG X`、`3 p BUGANG X`、`2 X`（引いた牌）、`3 p DRAW`。
- 番種の判定は審判の外（fan calculator のライブラリ）にある。審判は、牌の形の判定をしない。

## 番種計算（fan calculator）の調査結果

出典: `fan-calculator-usage/ChineseOfficialMahjongHelper/Classes/mahjong-algorithm/` の `fan_calculator.h` と `fan_calculator.cpp`。

- 番種の一覧（`fan_name`、`fan_value_table`）は `fan_calculator.h` にある。
- 手牌の分解（4面子1雀頭）は、再帰で全ての分解を試し、最大の番種を採る。
- 特殊形（七対、十三幺、七星不靠、全不靠、組合龍）は、別の関数で判定する。
- 槓の番種（明槓、暗槓、二槓、三槓、四槓、明暗槓）、杠上開花、抢槓和は、和了のフラグから決まる。
- 花牌は、1翻として加算すると読めるが、これは未確認である（後述）。

### 未確認の点（状態）

1. 番種計算の全文（`fan_calculator.cpp`）: 移植済み（`fan_calculator.py`）。特殊形と花牌の加算は移植の範囲に含める。解決済み。
2. 番種表の対応（59〜62 の並びの点数）: 表は `scripts/gen_fan_table.py` で `fan_table.py` に機械的に生成する方式に変えた。解決済み。C++ との突き合わせ（オラクル照合）は未実施で、残る。
3. 槓の後の手順（嶺上牌）: 確認済み（審判の `roundOutput` と `roundInput`）。全員が `3 p GANG X` に `PASS` か `HU` を返し、槓をした家だけが `2 牌` を受け取る。明槓は、審判の `checkInputPLAY2` の GANG 分岐で、応答は牌名を付けない `GANG` の1語になる。
4. 門風・場風の扱い、門前清の判定の詳細: オラクル照合で一致を確認した（公式の試験牌姿 158 件と、乱数の和了形 2000 件。圏風と門風は、どの組み合わせも比べた）。ただし、花牌の数は 0 のみ、副露の槓（4牌の面子）と特殊形（七対子・十三幺）は乱数の生成に含めていない。試験牌姿のうち、副露を含む 97 件と、特殊形の一部は含む。
5. 左隣（チーの方向）: 確認済み。Botzone の wiki（2.6 Claim a Tile）は、チーを左隣の家の打牌だけに許すと定める。審判の `checkInputPLAY3` は、`(roundStage - player) % 4 != 3` を WA にする（打牌した家の次の座席だけを許す）。実装の仮定（座席番号が1つ前の家）と一致する。出典: <https://wiki.botzone.org.cn/index.php?title=Chinese-Standard-Mahjong/en> と <https://raw.githubusercontent.com/ailab-pku/Chinese-Standard-Mahjong/master/judge/main.cpp>。

### 対象外と決めた規定

- STRICT_98_RULE（厳格な98規則）: 移植しない。公式の `adjust_fan_table` でも無効のため（`fan_calculator.py` の補足に記載）。この設計で対象外と決めた。

## 実装方針（確認後に行う）

- 番種計算は、公式の `fan_calculator.cpp` の判定を Python に移植し、公式の単体テスト（`unit_test.cpp`）の牌姿を、そのまま期待値として使う。移植の前に、公式のテストの牌姿を取得する。
- 和了は、番種の合計が `8 + 花牌` 以上のときだけ `HU` を返す。
- 槓は、手牌の状態（暗槓、補槓、明槓）を正しく更新し、嶺上牌の手順は審判のソースで確認してから実装する。

## オラクル照合の結果

- 方法: 公式の `fan_calculator.cpp`（と、その依存の `shanten.cpp`、`stringify.cpp`）を、利用者の許可のもと、作業用の一時ディレクトリでビルドした。公式の駆動部から、テストの牌の文字列を解析させ、解析後の入力（副露、立牌、和了牌）を Python の `calculate_fan` に渡して、点数と番種の内訳（番種ごとの回数）を比べた。
- 結果: 公式の試験牌姿 158 件（`unit_test.cpp` の `test_points`）と、乱数の和了形 2000 件（4面子1雀頭の標準形。圏風、門風、和了の標記をランダムに変えた）の、全てで点数と番種の内訳が一致した。
- 範囲の外: 花牌、副露の槓を含む乱数の和了形、特殊形（七対子・十三幺・国士無双）の乱数の和了形。これらは、必要になったら同じ手順で比べる。
- 公式のソースとビルド物は、リポジトリに入れていない（手順だけを残す）。

## 未決定の事項

- 花牌、副露の槓、特殊形を含む乱数の和了形による照合（上の範囲の外）。

## 実装状況（この版）

- 番種計算: `src/mahjong_app/fan_calculator.py`（公式 `fan_calculator.cpp` の移植）と `src/mahjong_app/fan_tiles.py`（牌・面子・分解・听牌）。番種表は `scripts/gen_fan_table.py` で `src/mahjong_app/fan_table.py` に生成する（元は `third_party/chinese-standard-mahjong/fan_calculator.h`）。
- テスト: `tests/test_fan_calculator.py`。番種表の整合、代表例（十三幺、七対子、九蓮宝燈、和了でない形、枚数の誤り、花牌）、不変条件（点数の合計、無番和の下限）。
- 未実施: 公式の C++ の実行結果との突き合わせ（オラクル照合）。ビルドした公式の実行を試みたが、自動審査で拒否されたため止めた。許可があれば、ランダムな手で両者の番種表を比べる。
- 和了（HU）: 自摸（`2 Card` への応答）とロン（他家の `3 pid PLAY` への応答）を、番種計算で判定して返す（`mahjong_app.botzone._Table._is_win`）。判定の入力は審判と同じ（圏風 = quan、門風 = 座席、花牌数、副露、自摸のフラグ）。翻数は花牌を含むので、花牌を除いた翻数が 8 以上で和了とする。テストは `tests/test_botzone_win.py`。
- 槓: 自分の暗槓（`GANG 牌`）と補槓（`BUGANG 牌`）を、引いた牌の後に、向聴数が悪くならないときだけ行う（`_own_kong_response`）。審判は、自分と次の座席の山が空だと槓を WA にするため、各座席の山の残り枚数を、初配牌（34 − 13 − 花牌）と引き牌から数えて確かめる。他家の補槓には、和了（抢槓）を判定する。他家の暗槓には応じない。
- 明槓: 他家の打牌に、同じ牌が3枚あり（`_can_claim_kong`）、槓の後の向聴数が今より悪くならないときは、応答 `GANG`（牌名は付けない）を返す（`_claim_or_pass`）。判定では、審判が WA にする条件（自分の山、鳴いた家の次の座席の山、打牌した家の次の座席の山が空）も確かめる。鳴いた後は、手牌の3枚と打牌を副露にし、嶺上牌の `2 牌` を受けて打牌する。テストは `tests/test_botzone_claim_kong.py` と、配牌から明槓・嶺上牌・打牌までを1本の要求列で確かめる `tests/test_botzone_flow.py`。
- 検証: 番種計算は、公式の C++ の実行結果と照合した（下の「オラクル照合の結果」）。

## 権利の扱い

- 元の実装は MIT ライセンス。許諾文は `third_party/chinese-standard-mahjong/fan_calculator.h` の冒頭に残す。移植した Python も、同じ出典を各モジュールの冒頭に記す。
