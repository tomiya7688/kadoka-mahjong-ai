# AIの接続先（API）

## 要約

- 目的: API を公開している麻雀のサービス（代表的なもの全部）に、AI を接続できるようにする。
- 状態: 提案
- 最終確認日: 2026-12-06
- 親ページ: [設計書の目次](../README.md)
- 関連機能・ADR: [ADR-0020](../decisions/0020-public-api-connectors.md)、[AIの提供](ai-serving-api.md)、[AIの接続](game-ai-protocol.md)、[ADR-0016](../decisions/0016-mjai-shared-format.md)、[ADR-0018](../decisions/0018-converter-in-app-layer.md)

## 背景と範囲

- 解決する問題: 作った AI を、公開された API を持つ麻雀のサービスや大会からも使えるようにしたい。認識と操作の経路は、API の有無に関係なく別に用意する（[ADR-0020](../decisions/0020-public-api-connectors.md)）。
- 対象: API を公開している接続先。1つずつアダプタとして作る。
- 対象外:
  - 認識と操作の経路（[画面認識](screen-recognition.md)、[操作](operation.md)）。API の有無に関係なく、パッケージの汎用の経路として別に設計する。
  - 非公式の API や、解析による接続（[ADR-0020](../decisions/0020-public-api-connectors.md)）。

## 要件

- 機能要件: 接続先ごとに、受け取り（サービスからの入力）を MJAI に変換し、AI の行動をサービスの形式に変換して返す。
- 制約:
  - 公式に公開された仕様だけを使う。
  - 規約を確認し、禁止されている接続は作らない。
  - テストはモックで行う。実サービスへの接続は、利用者の明示的な許可のときだけ行う。

## 設計

### アダプタの共通形

- 入力: 接続先の形式（例: HTTP の要求、大会の入出力）。
- 変換: 接続先の形式 → MJAI のイベント（[ADR-0018](../decisions/0018-converter-in-app-layer.md)）。
- AI: 既存の AI の差し込み口（[AIの差し込み口](ai-interface.md)）で判断する。
- 出力: 行動 → 接続先の形式。

### 接続先の一覧

| 接続先 | 仕様の出どころ（確認日 2026-12-06） | 利用条件 | 状態 |
| --- | --- | --- | --- |
| MJAI の標準入出力・TCP | [AIの接続](game-ai-protocol.md)、[AIの提供](ai-serving-api.md) | 自前の仕組み | 実装済み（`mahjong_app serve`） |
| 一般的な HTTP の JSON API | [AIの提供](ai-serving-api.md) | 自前の仕組み | 実装済み（`mahjong_app serve --http`） |
| MJAI Server（HTTP API、AI を呼ぶ側のクライアント） | OpenAPI: `https://mjai-doc.7xcnnw11phu.eu.org/config.json`。ガイド: `https://mjai-blog.7xcnnw11phu.eu.org/guide.html`。4P の仕様: `.../mjai-4p.html` | アカウント（名前と秘密）またはトライアルコードでログインする。クォータとレート制限がある（FAQ）。禁止事項は確認できていない | クライアントを実装済み（`mahjong_app.mjai_server`）。実サービスへの接続は、利用者の資格情報を使って行う（未実施） |
| Botzone（中国標準麻雀の大会の入出力） | `https://wiki.botzone.org.cn/index.php?title=Chinese-Standard-Mahjong/en`（入出力の節を確認） | 大会の参加登録と規則。bot は Botzone に提出して動く。この版は提出していない | bot の入出力を実装済み（`mahjong_app.botzone`）。打牌、ポン、チーを行う。和了（自摸とロン）は番種計算で判定して実装済み（照合は未実施）。暗槓、補槓、明槓も実装済み（照合は未実施）。調査結果は [Botzone の和了と槓](botzone-fan-and-kan.md) |

- Botzone のルールは、中国標準麻雀（花牌、8翻以上で和了、立直なし）で、この版の MJAI の立直ルールとは違う。Botzone の bot は、番種計算（8翻以上）で和了（HU）を宣言し、槓（暗槓・補槓・明槓）を行う。和了の標記（絶張・槓）も付ける。鳴きは、向聴数が良くなるときだけ行う（チーは左隣の打牌だけ。左隣は座席番号が1つ前の家で、wiki と審判のソースで確認済み）。
- MJAI Server の応答: `/mjai/batch` は `{"seq": 番号, "act": 行動}`、行動がないときは空の text/plain。bot の応答は、サーバーのモデルの判断をそのまま使う。
- 公開 API が見つからないものは、この表に載せない。理由を記録する。その場合も、認識と操作の経路では使える。

## 動作フロー

```mermaid
sequenceDiagram
    participant Service as 接続先（API）
    participant Adapter as アダプタ（mahjong_app）
    participant AI as AI
    Service->>Adapter: 接続先の形式の入力
    Adapter->>Adapter: MJAI に変換
    Adapter->>AI: 判断を依頼
    AI-->>Adapter: 行動
    Adapter->>Adapter: 接続先の形式に変換
    Adapter-->>Service: 行動
```

- 図の意味: 接続先の形式は、アダプタの内側で MJAI に変換される。AI は接続先を知らない。

## インターフェース

- 呼び出し元 / 呼び出し先: 接続先のサービス ↔ アダプタ ↔ AI。
- 互換性: 接続先の仕様が変わったら、そのアダプタだけを直す。

## 失敗時・運用

- 失敗パターン: 接続先の仕様変更、認証の失敗、時間切れ、不正な行動。→ その要求だけを拒否し、理由を記録する。
- 規約: 接続先の規約が変わったら、接続を止めて確認する。

## 検証

- 変換の検査: 接続先の形式の例 → MJAI → 接続先の形式、の往復で同じ意味になる。
- 行動の検査: 不正な行動は拒否される。
- 完了条件: 接続先ごとに、モックのテストが CI で通り、仕様と規約の確認結果がこの表に記録されている。

## 関連資料

- [ADR-0020](../decisions/0020-public-api-connectors.md)、[AIの提供](ai-serving-api.md)、[AIの接続](game-ai-protocol.md)、[データ形式](dataset-format.md)
