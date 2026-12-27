"""半荘を最後まで回す仕組み（hanchan_runner）と、リーグの対戦（league_play）の確認。"""

import pytest

from mahjong.hanchan_runner import run_hanchan
from mahjong.sample_ai import pick_min_shanten
from mahjong_app.league import AiEntry, MatchSpec, Registry, rank_seats, run_league
from mahjong_app.league_play import make_play

# 開始点×4（既定の開始点 25000 のときの合計）
TOTAL_POINTS = 25000 * 4


# JSON-like comment
# {
#   "責務": { "_ranks": "最終点数から、座席ごとの順位を求める（テスト用）" },
#   "引数": { "points": "座席0〜3の最終点数" },
#   "戻り値": { "ranks": "座席0〜3の順位" }
# }
def _ranks(points):
    return rank_seats(tuple(points))


def test_same_seed_gives_same_points_and_ranks():
    # 決定性: 同じシードで2回回すと、点数と順位が一致する
    first = run_hanchan(3, [pick_min_shanten] * 4, length="south")
    second = run_hanchan(3, [pick_min_shanten] * 4, length="south")
    assert first == second
    assert _ranks(first.points) == _ranks(second.points)


@pytest.mark.parametrize("length", ["east", "south"])
def test_game_finishes_and_conserves_points(length):
    # 東風戦・東南戦を終局まで回し、例外が出ないこと。
    # 合計の保存: 精算は点棒を移すだけで、供託は次の局へ持ち越し、終局時に1位へ加える。
    # そのため、最終点数の合計は 開始点 × 4 と一致する（本場の支払いも点棒の移動）。
    result = run_hanchan(1, [pick_min_shanten] * 4, length=length)
    points = result.points
    assert len(points) == 4
    assert all(isinstance(p, int) and not isinstance(p, bool) for p in points)
    assert sum(points) == TOTAL_POINTS, points


def test_result_lists_every_round_in_order():
    # 結果の局の列: 回した局の数が1以上で、最初の局は親0・本場0から始まり、親と本場は範囲内にある
    result = run_hanchan(1, [pick_min_shanten] * 4, length="east")
    assert len(result.rounds) >= 1
    first = result.rounds[0]
    assert (first.dealer, first.honba) == (0, 0)
    for log in result.rounds:
        assert log.dealer in range(4)
        assert log.honba >= 0
        assert all(seat in range(4) for seat in log.winners)


def test_league_play_returns_one_ok_record(tmp_path):
    # リーグの play を run_league に渡すと、1件の成功した MatchRecord が返る
    ai_file = tmp_path / "sample_ai_file.py"
    ai_file.write_text("from mahjong.sample_ai import pick_min_shanten\n", encoding="utf-8")
    registry = Registry()
    for name in ("a", "b", "c", "d"):
        registry.add(AiEntry(name=name, version=1, spec=f"{ai_file}:pick_min_shanten", rules="mahjongsoul_dan"))
    match = MatchSpec(index=0, seed=11, seats=("a", "b", "c", "d"), rules="mahjongsoul_dan")

    records = run_league([match], make_play(registry), versions={"a": 1, "b": 1, "c": 1, "d": 1})

    assert len(records) == 1
    record = records[0]
    assert record.status == "ok", record.error
    assert sum(record.points) == TOTAL_POINTS
    assert sorted(record.ranks) == [1, 2, 3, 4]
    assert record.versions == (1, 1, 1, 1)
    assert record.match.seed == 11
