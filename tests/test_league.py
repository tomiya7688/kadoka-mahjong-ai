import json
from collections import Counter

import pytest

from mahjong_app.league import (
    SEAT_PERMUTATIONS,
    AiEntry,
    MatchRecord,
    Registry,
    append_records,
    build_matches,
    rank_seats,
    run_league,
    schedule_random,
    schedule_round_robin,
    schedule_specified,
    summarize,
)


# JSON-like comment
# {
#   "責務": { "_registry": "テスト用に、4人以上の AI を登録した台帳を作る" },
#   "引数": { "names": "登録する AI の名前の列" },
#   "戻り値": { "registry": "登録済みの台帳" }
# }
def _registry(*names):
    registry = Registry()
    for name in names:
        registry.add(AiEntry(name=name, version=1, spec=f"{name}.py:decide", rules="jantama_ranked"))
    return registry


# JSON-like comment
# {
#   "責務": { "test_registry_rejects_duplicate_and_unknown_rules": "登録の重複、空の名前、知らないルールを誤りにする" },
#   "処理": ["同じ名前を2回登録する", "空の名前を登録する", "知らないプリセットで登録する"],
#   "エラー": { "ValueError": "それぞれ誤りとして拒否される" }
# }
def test_registry_rejects_duplicate_and_unknown_rules():
    registry = _registry("a")
    with pytest.raises(ValueError):
        registry.add(AiEntry("a", 2, "a.py:decide", "jantama_ranked"))
    with pytest.raises(ValueError):
        registry.add(AiEntry("", 1, "x.py:decide", "jantama_ranked"))
    with pytest.raises(ValueError):
        registry.add(AiEntry("b", 1, "b.py:decide", "存在しないプリセット"))


# JSON-like comment
# {
#   "責務": { "test_round_robin_balances_every_seat": "総当たりで、各 AI が各座席に同じ回数ずつ座ることを確かめる" },
#   "処理": [
#     "5人の登録で総当たりの座席列を作る",
#     "各 AI の座席ごとの回数を数える"
#   ],
#   "期待": "全 AI の座席ごとの回数が、同じ値になる（座席の有利を消す）"
# }
def test_round_robin_balances_every_seat():
    registry = _registry("a", "b", "c", "d", "e")
    groups = schedule_round_robin(registry)
    assert len(groups) == 5 * 24  # 4人の組は5通り、それぞれ24通りの座席
    counts = Counter((name, seat) for group in groups for seat, name in enumerate(group))
    assert set(counts.values()) == {len(groups) * 4 // (5 * 4)}


# JSON-like comment
# {
#   "責務": { "test_random_schedule_is_deterministic": "同じシードなら同じ対戦の列になり、違うシードなら違う列になることを確かめる" },
#   "処理": ["同じシードで2回作る", "別のシードで作る"],
#   "期待": "同じシードは同じ列、別のシードは別の列"
# }
def test_random_schedule_is_deterministic():
    registry = _registry("a", "b", "c", "d", "e", "f")
    first = schedule_random(registry, 50, seed=7)
    assert first == schedule_random(registry, 50, seed=7)
    assert first != schedule_random(registry, 50, seed=8)


# JSON-like comment
# {
#   "責務": { "test_random_schedule_needs_four_ais": "4人未満ではランダムな対戦を作らないことを確かめる" },
#   "エラー": { "ValueError": "登録が4人未満" }
# }
def test_random_schedule_needs_four_ais():
    with pytest.raises(ValueError):
        schedule_random(_registry("a", "b", "c"), 4, seed=1)


# JSON-like comment
# {
#   "責務": { "test_specified_groups_are_checked": "指定の組の、重複と未登録の名前を誤りにすることを確かめる" },
#   "処理": ["重複のある組", "未登録の名前を含む組", "正しい組"],
#   "エラー": { "ValueError": "前の2つは誤り、正しい組は指定の回数の座席列になる" }
# }
def test_specified_groups_are_checked():
    registry = _registry("a", "b", "c", "d")
    with pytest.raises(ValueError):
        schedule_specified(registry, [("a", "a", "b", "c")], 1)
    with pytest.raises(ValueError):
        schedule_specified(registry, [("a", "b", "c", "z")], 1)
    groups = schedule_specified(registry, [("a", "b", "c", "d")], 24)
    assert len(groups) == 24
    assert len(set(groups)) == 24


# JSON-like comment
# {
#   "責務": { "test_match_seed_does_not_depend_on_order": "対戦のシードは番号から決まり、並べ方に依らないことを確かめる" },
#   "処理": ["同じ列を2回作って比べる", "シードが番号ごとに異なることを確かめる"],
#   "期待": "同じ入力は同じシード、番号が違えばシードも違う"
# }
def test_match_seed_depends_on_index_only():
    groups = [("a", "b", "c", "d")] * 3
    first = build_matches(groups, league_seed=11, rules="jantama_ranked")
    second = build_matches(groups, league_seed=11, rules="jantama_ranked")
    assert [m.seed for m in first] == [m.seed for m in second]
    assert len({m.seed for m in first}) == 3


# JSON-like comment
# {
#   "責務": { "test_rank_ties_go_to_lower_seat": "点数の同点は座席番号の小さい方を上位にすることを確かめる" },
#   "期待": "同点の座席は、番号の小さい方が上の順位になる"
# }
def test_rank_ties_go_to_lower_seat():
    assert rank_seats((25000, 25000, 30000, 20000)) == (2, 3, 1, 4)


# JSON-like comment
# {
#   "責務": { "test_failed_match_is_recorded_and_league_continues": "例外を出す対戦を失敗として記録し、残りの対戦を続けることを確かめる" },
#   "処理": ["3つの対戦のうち真ん中だけ例外を出す", "実行する"],
#   "期待": "3件の記録があり、真ん中だけ failed で、理由が残る"
# }
def test_failed_match_is_recorded_and_league_continues():
    matches = build_matches([("a", "b", "c", "d")] * 3, league_seed=1, rules="jantama_ranked")

    def play(match):
        if match.index == 1:
            raise TimeoutError("応答がない")
        return (25000, 25000, 25000, 25000)

    records = run_league(matches, play)
    assert [r.status for r in records] == ["ok", "failed", "ok"]
    assert records[1].error.startswith("TimeoutError")


# JSON-like comment
# {
#   "責務": { "test_invalid_points_count_as_failure": "点数が4つの整数でない結果を、失敗として記録することを確かめる" },
#   "期待": "点数が3つしかない対戦は failed になる"
# }
def test_invalid_points_count_as_failure():
    matches = build_matches([("a", "b", "c", "d")], league_seed=1, rules="jantama_ranked")
    records = run_league(matches, lambda match: (1, 2, 3))
    assert records[0].status == "failed"


# JSON-like comment
# {
#   "責務": { "test_store_is_append_only": "記録のファイルに追記され、既存の行が書き換えられないことを確かめる" },
#   "処理": ["同じファイルに2回追記する", "行数と内容を読む"],
#   "期待": "行は追記の順に並び、先の行は変わらない"
# }
def test_store_is_append_only(tmp_path):
    path = tmp_path / "league.jsonl"
    matches = build_matches([("a", "b", "c", "d")] * 2, league_seed=1, rules="jantama_ranked")
    run_league(matches[:1], lambda m: (25000, 25000, 25000, 25000), store_path=path)
    first_line = path.read_text(encoding="utf-8").splitlines()[0]
    run_league(matches[1:], lambda m: (30000, 20000, 25000, 25000), store_path=path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert lines[0] == first_line
    assert json.loads(lines[1])["index"] == 1


# JSON-like comment
# {
#   "責務": { "test_summary_counts_seats_and_failures": "AI ごとの対戦数、平均順位、1位と4位の率、失敗の数を集計することを確かめる" },
#   "処理": ["a が1位と4位、b が2位と3位の対戦を2回ずつ作る", "1回は失敗にする", "集計する"],
#   "期待": "a は1回成功・1回失敗。平均順位と率が一致する"
# }
def test_summary_counts_seats_and_failures():
    spec = build_matches([("a", "b", "c", "d")], league_seed=1, rules="jantama_ranked")[0]
    ok = MatchRecord(spec, "ok", points=(40000, 30000, 20000, 10000), ranks=(1, 2, 3, 4))
    failed = MatchRecord(spec, "failed", error="RuntimeError: x")
    summary = summarize([ok, failed])
    assert summary["a"].games == 1
    assert summary["a"].failed == 1
    assert summary["a"].mean_rank == 1
    assert summary["a"].top_rate == 1.0
    assert summary["d"].last_rate == 1.0
    assert summary["a"].se_rank is None  # 2対戦未満は標準誤差を出さない
