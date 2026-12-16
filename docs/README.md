# 設計書

> 状態: 最新 / 最終確認日: 2026-12-06 / 正本: このディレクトリ（日本語）

## このページの使い方

- まず読む: [概要・目的・制約](architecture/overview.md)
- 用語を確認する: [用語集](architecture/glossary.md)
- 機能を変更する: 下の「機能別設計」の表から該当行を選ぶ。
- 判断の理由を知る: [判断記録（ADR）](decisions/README.md)

## 正本と更新ルール

- 設計の正本はこのディレクトリ。他の場所には要約とリンクだけを置く。
- 設計を変えたら、同じ作業でこの目次と該当文書を更新し、最終確認日を直す。
- 設計書の書き方のルールは `.claude/cloud-rules/DESIGN_DOCS_RULES.md` を正とする。
- コードと設計が食い違う場合: 実装が未着手の段階では設計を正とし、実装後に差分を同じ作業で直す。

## 全体設計

| 文書 | 何が分かるか |
| --- | --- |
| [概要・目的・制約](architecture/overview.md) | 目的、対象範囲、非対象、制約、主要な決定 |
| [用語集](architecture/glossary.md) | 麻雀とプロジェクトの用語の定義と表記 |

## 機能別設計

| 機能 | 何が分かるか | 設計書 | 状態 | 最終確認日 |
| --- | --- | --- | --- | --- |
| 対局エンジン | 牌・山・和了判定・点数計算・局の進行の責務と境界 | [対局エンジン設計](features/game-engine.md) | 提案 | 2026-12-03 |
| 採用ルール | 日本式リーチ麻雀の標準的なルール（点数・役・流局の表） | [採用ルール](features/rules.md) | 提案 | 2026-12-03 |
| 画面認識と教示 | スクリーンショットから牌を読み取り、画像と牌の対応を教えて直す仕組み | [画面認識と教示](features/screen-recognition.md) | 提案 | 2026-12-03 |
| 操作の設定 | 選んだ行動を画面のクリックやキー入力に変換し、確認して実行する仕組み | [操作の設定](features/operation.md) | 提案 | 2026-12-03 |
| ルールの設定 | 赤い5と喰いタンを設定で選ぶ。代表的なプリセット3つ（既定は雀魂の段位戦） | [ルールの設定とプリセット](features/rule-presets.md) | 提案 | 2026-12-06 |
| AIの差し込み口 | 利用者が Python の関数で AI を書く仕組み。状態ビュー、向聴数・有効牌、AIの読み込みと検査 | [AIの差し込み口](features/ai-interface.md) | 実装済み（局の実行は未実装） | 2026-12-06 |
| AIのリーグ | AI を登録し、ランダムや総当たりで対戦させ、成績を集計する（学習の相手と評価の基盤） | [AIのリーグ](features/ai-league.md) | 一部実装 | 2026-12-09 |
| 依存方向と作業の入口 | 対局エンジンがアプリに依存しないことを機械で検査し、作業の種類から対象へ進む入口（AI_CONTEXT.md）を作る | [依存方向の検査](features/architecture-check.md) | 実装済み | 2026-12-16 |
| AIの部品 | 評価の部品（向聴数など）を、重み付きで組み合わせて一つの AI（方針）を作る仕組み | [AIの部品](features/ai-components.md) | 一部実装（向聴数の部品と組み合わせ） | 2026-12-13 |
| 半荘の進行 | 点棒、親、本場、供託、終局、順位（ウマ）を、東風戦・東南戦で進める | [半荘の進行](features/hanchan.md) | 提案 | 2026-12-09 |
| ネイティブ核（Rust） | 対局の核を Rust で書き、Python から呼ぶ。学習データの大量生成のため | [ネイティブ核の設計](features/native-core.md) | 実装中 | 2026-12-06 |
| 麻雀ゲーム（対局の実行環境） | 組み込みと外部のAIで対戦し、CLIで高速に回す。観戦のGUI、対局の記録 | [麻雀ゲーム](features/mahjong-game.md) | 提案 | 2026-12-06 |
| AIの接続（組み込みと外部） | 標準入出力でMJAI形式のイベントを送り、行動を返す。組み込みのrandomとeval | [AIの接続](features/game-ai-protocol.md) | 提案 | 2026-12-06 |
| データ形式 | 色々な麻雀のデータ形式とMJAIの変換（コアはMJAIのみ。変換はアプリ側） | [データ形式](features/dataset-format.md) | 提案 | 2026-12-06 |
| AIの提供（標準の接続方式） | 作ったAIを、MJAIの標準入出力・TCP、HTTPのJSON APIで使えるようにする | [AIの提供](features/ai-serving-api.md) | 提案 | 2026-12-06 |
| AIの接続先（API） | 代表的なAPIを公開しているサービスへの接続（規約の確認を条件とする） | [AIの接続先](features/ai-connectors.md) | 提案 | 2026-12-06 |
| Botzoneの和了と槓 | Botzone bot の8翻の和了と槓。番種計算は公式からの移植（オラクル照合は一部実施。試験牌姿と乱数の和了形は一致、花牌・副露の槓・特殊形は未照合）。Botzoneへの接続は未実装 | [Botzoneの和了と槓](features/botzone-fan-and-kan.md) | 一部実装 | 2026-12-06 |

## 作業の進め方

- [残りの作業の台帳](process/backlog.md)：止める前に必ず確認する。

- [作業の単位の基準（1ターンの大きさ、報告の形）](process/work-unit.md)

## 判断記録

- [ADR一覧](decisions/README.md)
  - [ADR-0001: 実装言語にPythonを採用する](decisions/0001-use-python.md)
  - [ADR-0002: 対戦用の高速経路と参照経路を分ける](decisions/0002-fast-battle-path.md)
  - [ADR-0003: 目標を三段階（設計・学習・組み込み）で進める](decisions/0003-goal-and-phases.md)（一部置換）
  - [ADR-0004: AIを認識・推論・操作を一つにした仕組みとし、特定アプリ向けは作らない](decisions/0004-perception-decision-action.md)
  - [ADR-0005: ソースコードはApache-2.0で公開する](decisions/0005-license-apache-2.0.md)
  - [ADR-0006: 採用ルールを一般的な日本式リーチ麻雀にする](decisions/0006-standard-rules.md)（一部置換）
  - [ADR-0007: 採用ルールを雀魂の段位戦（四人麻雀）に合わせる](decisions/0007-jantama-ranked-rules.md)
  - [ADR-0008: 牌の認識は、まず分類器を第一候補とし、教示で育てる（暫定）](decisions/0008-recognition-method.md)
  - [ADR-0009: 操作は認識した牌の位置を基準にし、入力方法は実機で確かめる（暫定）](decisions/0009-operation-input-method.md)
  - [ADR-0010: 操作の設定画面は、127.0.0.1 だけで待つローカルのウェブ画面にする（置き換え）](decisions/0010-settings-ui-method.md)
  - [ADR-0011: 操作の設定は、tkinter のネイティブの窓で編集する](decisions/0011-settings-native-window.md)
  - [ADR-0012: ルールは設定の値で選べるようにし、既定を雀魂の段位戦にする](decisions/0012-rule-presets.md)
  - [ADR-0013: AIの差し込み口は、状態ビューを受け取って合法な行動を返す Python 関数にする](decisions/0013-ai-plugin-interface.md)
  - [ADR-0014: 対局の高速な核（対戦経路）を Rust で書き、Python から呼ぶ](decisions/0014-rust-native-core.md)
  - [ADR-0015: 麻雀ゲーム（シミュレータ）を学習と評価の環境として作り、認識を含む汎用のAIパッケージに接続する](decisions/0015-game-first-direction.md)
  - [ADR-0016: 認識・シミュレータ・AIの入出力・データセットを、麻雀の標準形式（MJAI 形式）で統一する](decisions/0016-mjai-shared-format.md)
  - [ADR-0017: 麻雀のデータ形式は、共通の内部形式を介して自動で相互変換する](decisions/0017-dataset-format-registry.md)（一部置換）
  - [ADR-0018: コアは MJAI 形式だけを扱い、他形式の変換はアプリ側で受け持つ](decisions/0018-converter-in-app-layer.md)
  - [ADR-0019: 作った AI は、標準の麻雀の接続方式で使えるようにする](decisions/0019-ai-serving-apis.md)
  - [ADR-0022: AIは認識・判断・操作を一つにしたパッケージとし、評価と学習の方法を部品として組み合わせる](decisions/0022-ai-package-and-components.md)
  - [ADR-0021: 提供の境界の差し込み口は、MJAI から作れる卓の状態（TableView）に統一する](decisions/0021-table-view-policy-interface.md)
  - [ADR-0020: 認識と操作は汎用の経路として常に用意し、API の経路を追加で用意する](decisions/0020-public-api-connectors.md)

## 未作成の文書（予定）

- 構成（コンテナ図）、実行時の流れ、データ・永続化、配布・実行環境、横断ルール・品質は、対象の機能が決まってから追加する。
- AI（打牌の意思決定）の設計は、対局エンジンが承認された後に別文書として追加する。

## 設計書の検査

設計書を変えたら、次の2つを通す（CIでも同じ検査が走る）。

- リンク検査: `python3 scripts/check_docs.py`（リンク切れと、存在しない見出しへのリンクを報告する）
- 文書の規則検査: `npx --yes markdownlint-cli2@0.13.0 "docs/**/*.md" "README.md" "CONTRIBUTING.md"`（設定は `.markdownlint-cli2.jsonc`）

検査の仕組みは `.github/workflows/docs.yml` にある。
