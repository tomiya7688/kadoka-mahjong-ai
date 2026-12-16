# AI_CONTEXT（作業の入口）

この表は、作業の種類から、対象のコード・テスト・設計書・検証コマンドへ進むための入口です。
設計の正本は [設計書の目次](docs/README.md) にあります。この表は、目次の代わりではなく、そこへ進む近道です。

使い方:

```bash
python3 scripts/context_route.py 対局        # 作業のキーワードで行を絞る
python3 scripts/context_route.py --all       # 全行を出す
```

| 作業 | 対象（コード・テスト） | 設計書 | 検証コマンド |
| --- | --- | --- | --- |
| 対局エンジン（牌・山・和了・点数・局の進行） | src/mahjong/reference.py, src/mahjong/scoring.py, tests/test_scoring.py | [対局エンジン](docs/features/game-engine.md) | `python3 -m pytest -q tests/test_scoring.py` |
| 半荘の進行（親・本場・供託・順位） | src/mahjong/hanchan.py, src/mahjong/hanchan_runner.py, tests/test_hanchan.py | [半荘の進行](docs/features/hanchan.md) | `python3 -m pytest -q tests/test_hanchan.py` |
| AIの差し込み口（判断関数・非公開情報の隔離） | src/mahjong/ai_api.py, src/mahjong/state_view.py, tests/test_hidden_info.py | [AIの差し込み口](docs/features/ai-interface.md) | `python3 -m pytest -q tests/test_hidden_info.py` |
| AIの部品（評価・組み合わせ・重み） | src/mahjong/components.py, tests/test_components.py | [AIの部品](docs/features/ai-components.md) | `python3 -m pytest -q tests/test_components.py` |
| AIのリーグ（登録・対戦・成績） | src/mahjong_app/league.py, src/mahjong_app/league_cli.py, tests/test_league_cli.py | [AIのリーグ](docs/features/ai-league.md) | `python3 -m pytest -q tests/test_league_cli.py` |
| 依存方向と層の検査 | scripts/check_architecture.py, tests/test_architecture.py | [依存方向の検査](docs/features/architecture-check.md) | `python3 -m pytest -q tests/test_architecture.py` |
| 文書の検査・作業の規則 | scripts/check_docs.py, tests/test_docs_check.py, docs/process/work-unit.md | [作業の単位の基準](docs/process/work-unit.md) | `python3 scripts/check_docs.py` |
| 全体の検査（CI と同じ） | scripts/check_all.sh | [設計書の目次](docs/README.md) | `bash scripts/check_all.sh` |
