# AIの提供（標準の接続方式）

## 要約

- 目的: 作った AI を、他のツールや他のプログラムから使えるようにする。接続は、標準の方法（MJAI の標準入出力、MJAI の TCP、HTTP の JSON API）で提供する。
- 状態: 提案
- 最終確認日: 2026-12-06
- 親ページ: [設計書の目次](../README.md)
- 関連機能・ADR: [ADR-0019](../decisions/0019-ai-serving-apis.md)、[AIの接続](game-ai-protocol.md)、[データ形式](dataset-format.md)、[ADR-0018](../decisions/0018-converter-in-app-layer.md)

## 背景と範囲

- 解決する問題: 作った AI を、評価ツール、学習のループ、自作のアプリから使う方法が統一されていない。
- 対象:
  - MJAI の標準入出力（子プロセス）。
  - MJAI の TCP 接続（1接続 1 対局）。
  - HTTP の JSON API（1手ごとの要求と応答）。
  - 起動コマンドと、設定（待ち受け先、トークン、AI の指定）。
- 対象外:
  - 対局サービスへの接続（アダプタ）。これは [AIの接続先（API）](ai-connectors.md) で扱う（[ADR-0020](../decisions/0020-public-api-connectors.md)）。
  - 認識と操作（画面の読み取りと入力）。これは別の設計で扱う。

## 要件

- 利用者が達成すること: 1つのコマンドで、AI を3つの方法のどれかで起動し、外部から使う。
- 機能要件:
  - 起動: `mahjong_app serve --ai <AI の指定> --stdio`、`--tcp 127.0.0.1:PORT`、`--http 127.0.0.1:PORT`。
  - AI の指定: 組み込みの名前（`random`、`eval`）、または「ファイルのパス:関数名」（[AIの差し込み口](ai-interface.md)）。
  - HTTP では、OpenAPI の定義（`/openapi.json`）を公開する。
- 品質要件・制約:
  - 既定の待ち受けは 127.0.0.1 のみ。`0.0.0.0` など外部に開く指定は、トークンの指定を必須にする。
  - 3つの経路は、同じ入力に同じ行動を返す（差分検証）。
  - 不正な入力や、合法でない行動の要求は、その要求だけを拒否する（起動したサーバーは止めない）。TCP では、その接続を閉じる。

## 設計

### MJAI の標準入出力

- 既存の仕様（[AIの接続](game-ai-protocol.md)）と同じ。1行1イベント、行動は1行。

### MJAI の TCP 接続

- 1接続で1対局。接続の先頭で、座席の情報（`start_game`）を送る。
- 以降は、標準入出力と同じ 1行1イベント、行動は1行（行動がなければ `none`）。
- 対局が終わったら（`end_game`）、接続を閉じる。
- 同時に複数の接続を受け付ける（接続ごとに AI のインスタンスを作る）。

### HTTP の JSON API

| 方法 | パス | 内容 |
| --- | --- | --- |
| GET | `/v1/health` | 生きているかの確認。AI の名前と版を返す |
| POST | `/v1/decide` | 1手の要求。MJAI のイベントの列（その対局の先頭から）と、自分の座席を受け取り、行動1つを返す |
| GET | `/openapi.json` | OpenAPI の定義 |

- `/v1/decide` の要求（例）:

```json
{"seat": 0, "events": [{"type": "start_game", "id": 0}, {"type": "start_kyoku", "...": "..."}, {"type": "tsumo", "actor": 0, "pai": "5p"}]}
```

- 応答（例）: `{"action": {"type": "dahai", "actor": 0, "pai": "5p", "tsumogiri": true}}`。行動がなければ `{"action": {"type": "none"}}`。
- 応答の行動は、その時点で合法であること。合法でないときは、HTTP の 422 と理由を返す。
- 要求の状態は、対局の途中で同じ対局を続けられるように、対局 ID で保持する（任意。既定は要求ごとに全イベントを送る）。

### 設定（起動時）

- `--token-file <ファイル>`: HTTP と TCP のトークン。外部に開くときに必須。
- `--log <ファイル>`: 要求と応答、拒否の理由を記録する。
- 設定ファイルは、起動時の引数の既定値として読める（後段）。

## 動作フロー

```mermaid
sequenceDiagram
    participant Client as 外部のツール（HTTP・TCP・標準入出力）
    participant Serve as mahjong_app serve
    participant AI as AI（組み込みまたは外部）
    Client->>Serve: MJAI のイベント（または HTTP の要求）
    Serve->>AI: 判断を依頼（同じ入力）
    AI-->>Serve: 行動
    Serve->>Serve: 合法かを検査
    alt 合法
        Serve-->>Client: 行動
    else 不正
        Serve-->>Client: 拒否と理由（接続やサーバーは止めない）
    end
```

- 図の意味: どの経路から来ても、同じ検査を通して AI の行動を返す。

## インターフェース

- 呼び出し元 / 呼び出し先: 外部のツール、学習のループ、利用者の別のアプリ。呼び出し先は AI（組み込みまたは外部プロセス）。
- API: 上の HTTP の表、TCP と標準入出力は MJAI の行。
- 互換性: HTTP の API は版（`/v1`）を持つ。変える場合は `/v2` を追加する。

## 失敗時・運用

- 失敗パターン: 認証の失敗、不正な入力、合法でない行動、AI の時間切れ、AI の例外。→ その要求だけを拒否し、理由を記録する。サーバーは続ける。
- 時間切れ: AI の応答の制限時間を設ける（既定 2 秒）。超えたら、その要求を拒否する。
- ログ: 要求ごとに、時刻、経路、結果、拒否の理由を残す（個人情報は含めない）。

## 検証

- 差分検証: 同じ MJAI のイベント列を、標準入出力・TCP・HTTP の3経路で送り、同じ行動が返る。
- 不正な入力: 壊れた JSON、知らない型、合法でない行動の要求で、拒否と理由が返り、サーバーが生きている。
- 認証: トークンが無い、または違う要求は拒否される。トークン無しで外部のアドレスに開こうとすると、起動を拒否する。
- 既定の待ち受け: 指定が無ければ 127.0.0.1 だけで待つ。
- 完了条件: 上の検証が自動テストで通る（CI で実行する）。

## 実装の状態（この版）

- 実装済み: `python -m mahjong_app serve --stdio`、`--tcp`（ループバックだけ）、`--http`（`--token-file` で認証。ループバック以外はトークンが必須）（[src/mahjong_app/serve.py](../../src/mahjong_app/serve.py)）。
- 応答の AI（[src/mahjong_app/mjai_bot.py](../../src/mahjong_app/mjai_bot.py)）: 自分のツモで、役のある和了（ツモ和了）をする。他家の打牌で、役のあるロン和了をする（フリテンは和了しない）。ポン・チーは、鳴くと打牌の後の向聴数が小さくなるときだけする（チーは上家の打牌だけ）。大明槓は、向聴数が悪くならないときだけする。鳴いた後は、喰い替えを禁止した打牌を返す。門前で、役のある聴牌になれるときは立直（reach）を宣言し、その後は摸切りだけにする。自分の暗槓・加槓は、向聴数が悪くならないときだけする。それ以外は打牌を返す。
- 打牌の方針: 既定は向聴数が最も小さくなる打牌。`--ai PATH:FUNC` で、利用者の関数に替えられる。関数は「手牌の枚数の列（長さ34）と副露の数」を受け取り、打牌の種類（0〜33）を返す。手牌にない牌を返すと、その要求を拒否する。
- 大明槓: 他家の打牌を、向聴数が悪くならないときだけ槓する。槓の後は、サーバーの嶺上牌で打牌する。
- 槍槓: 他家の加槓に、役のある和了（ロン）ができるなら和了する。
- ドラ: 表示牌（開始時と dora の通知）の次の牌を数え、手牌と副露の赤い5も数える。場風・自風は MJAI の開始の情報から計算する。
- 裏ドラは数えない。MJAI の開始・通知に裏ドラの表示牌がなく、自分が和了するときまで分からないため（和了の成立には影響せず、点数が低めに出る）。
- 流局は、サーバーが判定して通知する（この AI は応答しない）。
- 立直の手順（仮定）: 自分のツモに `reach` を返す → サーバーが `reach` を通知 → 打牌を返す → `reach_accepted` を受ける。この手順は、MJAI Server の仕様（立直の通知は打牌の直後に `reach_accepted`）と整合するが、実サービスでの確認は未実施。
- HTTP の時間切れ: AI の応答が 2 秒を超えたら 504。要求ごとに、経路・結果を標準エラーへ記録する（個人情報は含めない）。
- 差分検証: 同じイベントの列を、3経路で送り、同じ応答になることを [tests/test_mahjong_app.py](../../tests/test_mahjong_app.py) で確かめる。
- 未実装（次の段階）: TCP のループバック以外の待ち受け（認証の方式を決めてから）。現在の AI の差し込み口（`ai_api.load_policy`、局の状態の形式）を MJAI の形式につなぐ設計。
- 実装済みだが実サービスで未確認: MJAI サーバー形式の接続と Botzone の応答（[src/mahjong_app/botzone.py](../../src/mahjong_app/botzone.py)）。仕様のページをこの環境から取得できないため、接続の試験は保留。

## 使い方（CLI）

```text
python -m mahjong_app serve --stdio                       # MJAI の標準入出力
python -m mahjong_app serve --stdio --ai my_ai.py:decide  # 打牌の方針を差し替える
python -m mahjong_app serve --tcp 127.0.0.1:7777          # TCP（ループバックだけ）
python -m mahjong_app serve --http 127.0.0.1:8080 --token-file token.txt --ai my_ai.py:decide
python -m mahjong_app botzone < input.txt                 # Botzone の入出力で1手
```

- `--ai` の関数: `def decide(view) -> int`。`view` は `TableView`（[ADR-0021](../decisions/0021-table-view-policy-interface.md)）で、`counts`（自分の門前の牌の種類の枚数、長さ34）、`fixed_melds`、`dora_kinds`（表示牌の種類）、`discards`（全家の捨て牌の種類）、`riichi`（全家の立直）、`round_wind`、`seat_wind`、`seat` を持つ。打牌の種類（0〜33）を返す。手牌にない牌を返すと、その要求を拒否する。
- 検証: `tests/test_mahjong_app.py`（3経路の差分）と `tests/test_mjai_fuzz.py`（ランダムな対局で、bot の応答が合法で手牌と一致することを確かめる。300局）。

## 関連資料

- [ADR-0019](../decisions/0019-ai-serving-apis.md)、[AIの接続](game-ai-protocol.md)、[データ形式](dataset-format.md)、[AIの差し込み口](ai-interface.md)
