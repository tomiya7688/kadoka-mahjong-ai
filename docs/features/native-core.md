# ネイティブ核（Rust）の設計

## 要約

- 目的: 学習データを大量に作るため、対局の進行を Rust で速く動かす。Python からは `mahjong_native` として呼ぶ。
- 状態: 実装中（第1段階: 乱数、牌山、和了判定）
- 最終確認日: 2026-12-06
- 親ページ: [設計書の目次](../README.md)
- 関連機能・ADR: [対局エンジン](game-engine.md)、[ADR-0014](../decisions/0014-rust-native-core.md)、[ADR-0002](../decisions/0002-fast-battle-path.md)

## 背景と範囲

- 解決する問題: Python の対戦経路は 30〜50 局/秒（1コア、計測値）で、大量の学習データには遅い。
- 対象: 牌の表し方、乱数、牌山、和了判定、点数計算、局の進行（対戦経路）。段階的に移す。
- 対象外（第1段階）: 役の詳細（副露の役、役満）、局の進行の細部（ロンの窓、副露の判断）の移植。これらは段階ごとに移す。
- 対象外（全体）: 画面、通信、AIの判断（AIは Python のまま）。

## 要件

- 利用者が達成すること: `import mahjong_native` で、Python と同じ結果の局を、より速く作る。
- 機能要件:
  - 乱数（SplitMix64）と牌山の作成が、Python と Rust で同じ結果になる。
  - 和了判定（標準形と七対子）が、Python の `agari.py` と一致する。
- 品質要件・制約:
  - 同じシードなら、Python と Rust で同じ牌山になる（差分検証）。
  - 性能は同一環境で計測し、この文書に記録する（数値目標は計測後に決める）。
- 前提条件: Rust 1.75 以上、Python 3.11 以上、maturin。

## 設計

### 構成

| 場所 | 役割 |
| --- | --- |
| `native/Cargo.toml` | Rust のクレート（ワークスペースの根） |
| `native/src/lib.rs` | 公開の入口（PyO3 のモジュール定義を含む） |
| `native/src/rng.rs` | 乱数（SplitMix64。棄却法の一様な整数） |
| `native/src/wall.rs` | 牌の番号、赤い5、牌山の作成 |
| `native/src/agari.rs` | 和了形（標準形と七対子）の判定 |
| `pyproject.toml` | maturin でのビルド設定（`mahjong_native`） |

### 乱数（両言語で同じにする）

- 状態: 64ビットの整数1つ。初期値はシード。
- 1回の生成: 状態に定数 `0x9E3779B97F4A7C15` を足し、混ぜ合わせ（SplitMix64 の標準の式）を適用する。
- 0 以上 n 未満の一様な整数: 生成値が `limit` 未満になるまで引き直す。`limit` は `2^64` を n で割った余りを引いた値。剰余で偏らせない。
- 牌山: 136枚を種類順に並べ、後ろから Fisher-Yates で並べ替える（i が 135 から 1 まで、j は 0 以上 i 以下の一様な整数）。

### 牌と赤い5

- 牌の番号は、Python と同じく 0〜33 が種類、34〜36 が赤い5（5m・5p・5s）。
- 赤い5は、各種類の1枚目を赤い牌にする（並べる前に決める）。

### 和了形

- 標準形: 4面子1雀頭。七対子: 異なる7種の対子。判定は Python の `agari.py` の結果と一致させる。

## 動作フロー

ここでは省略する（第1段階は、乱数・牌山・和了形のみ。局の進行は次の段階で移す）。

## インターフェース

- 呼び出し元: Python（学習のデータ生成、テスト）。
- API: `mahjong_native.build_wall(seed: int, red_fives: bool) -> list[int]`、`mahjong_native.is_agari(counts: list[int]) -> bool`（34種の枚数）。
- 互換性: 乱数を変えたため、同じシードの牌山は旧版の Python と異なる。差分検証は新しい乱数で両方を比べる。

## 失敗時・運用

- 失敗パターン: 乱数や牌山が Python と食い違うと、差分検証が落ちる。原因の候補は、乱数の定数、棄却法、シャッフルの順序。
- ビルド: `maturin develop` で、現在の Python 環境に入れる。

## 検証

- 差分検証: 固定シードの牌山と和了判定が、Python と Rust で一致すること。
- 性能: 第1段階は、牌山と和了判定だけを移すため、局の速さは計測しない。局の進行を移した後に、同一環境で局数/秒を計測して記録する。
- CI: `.github/workflows/native.yml`。Linux で fmt と clippy（警告をエラー）、3つの OS（Linux・Windows・macOS）と Python 3.11・3.13 で cargo test、maturin でのビルドと Python の差分テスト（`tests/test_native.py`、`MAHJONG_REQUIRE_NATIVE_CORE=1` で核が無ければ失敗）。

## 関連資料

- [対局エンジン](game-engine.md)、[ADR-0014](../decisions/0014-rust-native-core.md)
