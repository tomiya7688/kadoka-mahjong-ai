# サブエージェントの使用割合

このページは、実装のサブエージェントのモデル配分を守るための規則と、その確認方法をまとめたものです。概要は、既定は haiku、sonnet と opus は規則で決めた条件のときだけ使う、です。

## 目標

実装のサブエージェントの起動回数を、100 回あたり次の割合に近づけます。

- haiku: 95 回
- sonnet: 5 回
- opus: 0 回（利用者が指示した場合だけ）

sonnet と opus の起動は、起動の前に `gate` を通すこと。この確認は、フック（`.claude/hooks/delegate_impl.py`）が Agent の前処理で強制し、割合を超える起動は拒否される。

haiku が多い分には問題ありません。sonnet や opus が目標を超えた場合は、親が調整します。

## 記録

起動のたびに `docs/process/agent-ledger.jsonl` に1行追記します。項目は次のとおりです。

- `date`: 起動日（YYYY-MM-DD）
- `type`: サブエージェントの種類（implementer など）
- `model`: haiku、sonnet、opus のいずれか
- `task`: 依頼の短い名前
- `outcome`: ok または fail
- `reason`: モデルを選んだ理由（既定の場合は「既定」）

## ゲート（起動前の確認）

sonnet または opus を起動する前に、次のコマンドで確認します。

```bash
python3 scripts/agent_usage.py gate --model sonnet --task "<依頼の名前>"
```

- 起動後の割合が目標以内なら通ります。
- 同じ依頼で haiku が2回失敗している記録があれば通ります。
- どちらも満たさなければ、終了コードが 1 になり、起動してはいけません。このときは、依頼を小さく分けて haiku で実装します。

## 調整の方法

目標を超えたときは、次の順で調整します。

1. 依頼を、1ファイルか1関数の単位に分けます。
2. 分けた依頼を haiku で実行します。
3. 同じ依頼で haiku が2回失敗したら、失敗の内容を ledger に記録してから、sonnet の起動を検討します。

## 確認

`python3 scripts/agent_usage.py report` で、モデル別の回数と割合、目標との差を表示します。
