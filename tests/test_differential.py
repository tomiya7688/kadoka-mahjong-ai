"""参照経路と対戦経路の差分検証。

同じシードの局を両方の経路で進め、各手番の結果と最終的な手牌が一致することを確かめる。
"""

import pytest

from mahjong.fast import FastRound
from mahjong.reference import play_turn, start_round

# 検証する局のシードの数。固定にして再現できるようにする
SEED_COUNT = 120


def run_reference(seed: int) -> tuple[list[tuple[str, int]], tuple[tuple[int, ...], ...]]:
    # JSON-like comment
    # {
    #   "責務": { "run_reference": "参照経路で1局を最後まで進め、手番ごとの結果と最終手牌を返す" },
    #   "引数": { "seed": "局のシード" },
    #   "戻り値": { "events": "(event, 捨てた牌の種類) の列", "hands": "最終の家ごとの手牌" }
    # }
    state = start_round(seed)
    events: list[tuple[str, int]] = []
    while True:
        # 打牌のとき、直前の捨て牌を記録する
        before = len(state.discards[state.turn])
        turn = state.turn
        state, event = play_turn(state)
        if event == "discard":
            events.append((event, state.discards[turn][before]))
        else:
            events.append((event, -1))
            break
    return events, state.hands


def run_fast(seed: int) -> tuple[list[tuple[str, int]], tuple[tuple[int, ...], ...]]:
    # JSON-like comment
    # {
    #   "責務": { "run_fast": "対戦経路で1局を最後まで進め、手番ごとの結果と最終手牌を返す" },
    #   "引数": { "seed": "局のシード" },
    #   "戻り値": { "events": "(event, 捨てた牌の種類) の列", "hands": "最終の家ごとの手牌" }
    # }
    round_ = FastRound(seed)
    events: list[tuple[str, int]] = []
    while True:
        turn = round_.turn
        event = round_.play_turn()
        if event == "discard":
            events.append((event, round_.discards[turn][-1]))
        else:
            events.append((event, -1))
            break
    return events, round_.hands()


@pytest.mark.parametrize("seed", range(SEED_COUNT))
def test_both_paths_agree(seed: int):
    # 同じシードなら、手番ごとの結果と最終の手牌が一致すること
    ref_events, ref_hands = run_reference(seed)
    fast_events, fast_hands = run_fast(seed)
    assert fast_events == ref_events
    assert fast_hands == ref_hands


def test_both_endings_are_covered():
    # 検証が意味を持つように、和了と流局の両方が検証の局の中に含まれること
    endings = {run_fast(seed)[0][-1][0] for seed in range(SEED_COUNT)}
    assert {"tsumo", "ryukyoku"} <= endings


def test_tsumo_scores_agree():
    # ツモ和了の点数が、両経路で同じになること。和了は役がある形だけ
    from mahjong.reference import start_round, tsumo_score

    tsumo_seen = 0
    for seed in range(SEED_COUNT):
        state = start_round(seed)
        fast = FastRound(seed)
        while True:
            state, ref_event = play_turn(state)
            fast_event = fast.play_turn()
            assert fast_event == ref_event
            if ref_event != "discard":
                break
        if ref_event == "tsumo":
            tsumo_seen += 1
            ref_score = tsumo_score(state)
            assert ref_score is not None
            assert ref_score == fast.tsumo_score()
    assert tsumo_seen > 0


def test_riichi_states_agree():
    # 立直の宣言が、両経路で同じ局の同じ手番に起きること
    from mahjong.reference import start_round

    declared_seen = 0
    for seed in range(SEED_COUNT):
        state = start_round(seed)
        fast = FastRound(seed)
        while True:
            state, ref_event = play_turn(state)
            fast_event = fast.play_turn()
            assert fast_event == ref_event
            if ref_event != "discard":
                break
        assert list(state.riichi) == fast.riichi
        declared_seen += sum(state.riichi)
    assert declared_seen > 0


def test_ron_results_agree():
    # ロンの結果（和了した家と捨てた家）と、ロンの点数が、両経路で同じになること
    from mahjong.reference import ron_score, start_round

    ron_seen = 0
    for seed in range(SEED_COUNT):
        state = start_round(seed)
        fast = FastRound(seed)
        while True:
            state, ref_event = play_turn(state)
            fast_event = fast.play_turn()
            assert fast_event == ref_event
            if ref_event != "discard":
                break
        assert state.result == fast.result
        if ref_event == "ron":
            ron_seen += 1
            for seat in state.result[1]:
                ref_score = ron_score(state, seat)
                assert ref_score is not None
                assert ref_score == fast.ron_score(seat)
    print("ron rounds:", ron_seen)
