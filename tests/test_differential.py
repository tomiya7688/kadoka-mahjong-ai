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
        state, event = play_turn(state)
        if event in ("discard", "call"):
            # 副露の後は、最後に捨てた家の捨て牌を記録する
            last = (state.turn - 1) % 4
            events.append((event, state.discards[last][-1]))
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
        event = round_.play_turn()
        if event in ("discard", "call"):
            last = (round_.turn - 1) % 4
            events.append((event, round_.discards[last][-1]))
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
            if ref_event not in ("discard", "call"):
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
            if ref_event not in ("discard", "call"):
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
            if ref_event not in ("discard", "call"):
                break
        assert state.result == fast.result
        if ref_event == "ron":
            ron_seen += 1
            for seat in state.result[1]:
                ref_score = ron_score(state, seat)
                assert ref_score is not None
                assert ref_score == fast.ron_score(seat)
    print("ron rounds:", ron_seen)


def test_settlement_agrees_and_conserves_points():
    # 精算の結果が両経路で同じになり、持ち点と供託の合計が変わらないこと
    from mahjong.reference import ron_score, start_round, tsumo_score
    from mahjong.settlement import settle

    total = 25000 * 4
    checked = 0
    for seed in range(SEED_COUNT):
        state = start_round(seed)
        fast = FastRound(seed)
        while True:
            state, ref_event = play_turn(state)
            fast_event = fast.play_turn()
            assert fast_event == ref_event
            if ref_event not in ("discard", "call"):
                break
        points = (25000,) * 4
        riichi = tuple(state.riichi)
        # 参照経路と対戦経路で、和了の点数と手牌の枚数を取り出す
        if ref_event == "tsumo":
            winner = state.result[1]
            scores = {winner: tsumo_score(state)}
            result = ("tsumo", winner)
        elif ref_event == "ron":
            winners = state.result[1]
            scores = {seat: ron_score(state, seat) for seat in winners}
            result = state.result
        else:
            scores = {}
            result = ("ryukyoku",)
        counts = [_to_counts(hand) for hand in state.hands]
        ref = settle(result, counts, riichi, scores, points, 0)

        # 対戦経路の精算も同じ入力で行い、結果が一致すること
        fast_scores = {}
        if ref_event == "tsumo":
            fast_scores = {fast.turn: fast.tsumo_score()}
        elif ref_event == "ron":
            fast_scores = {seat: fast.ron_score(seat) for seat in state.result[1]}
        fast_result = ("tsumo", fast.turn) if ref_event == "tsumo" else result
        fast_settled = settle(fast_result, fast.counts, fast.riichi, fast_scores, points, 0)
        assert fast_settled == ref
        assert sum(ref.points) + ref.pot == total
        checked += 1
    assert checked == SEED_COUNT


def _to_counts(hand):
    # JSON-like comment
    # {
    #   "責務": { "_to_counts": "手牌の種類の列を、種類ごとの枚数の列に変換する" },
    #   "引数": { "hand": "牌の種類の列" },
    #   "戻り値": { "counts": "牌の種類ごとの枚数（長さ34）" }
    # }
    counts = [0] * 34
    for kind in hand:
        counts[kind] += 1
    return counts


def test_meld_states_agree_and_calls_happen():
    # 副露（ポン・チー）の状態が両経路で同じになり、副露が実際に起きること
    from mahjong.reference import start_round

    calls_seen = 0
    for seed in range(SEED_COUNT):
        state = start_round(seed)
        fast = FastRound(seed)
        while True:
            state, ref_event = play_turn(state)
            fast_event = fast.play_turn()
            assert fast_event == ref_event
            if ref_event not in ("discard", "call"):
                break
        assert tuple(tuple(m) for m in fast.melds) == tuple(state.melds)
        calls_seen += sum(len(m) for m in state.melds)
    assert calls_seen > 0


def test_kans_happen_and_agree():
    # 槓（加槓・暗槓・大明槓）が実際に起き、槓の数と嶺上牌の位置が両経路で一致すること
    from mahjong.reference import start_round

    kans_seen = 0
    for seed in range(SEED_COUNT):
        state = start_round(seed)
        fast = FastRound(seed)
        while True:
            state, ref_event = play_turn(state)
            fast_event = fast.play_turn()
            assert fast_event == ref_event
            if ref_event not in ("discard", "call"):
                break
        assert state.kans == fast.kans
        assert state.rinshan_pos == fast.rinshan_pos
        kans_seen += state.kans
    assert kans_seen > 0


def test_red_fives_agree_and_occur():
    # 赤い5の状態（各家が持つ赤い5の種類）が両経路で一致し、実際に赤い5が手にあること
    from mahjong.reference import start_round

    red_seen = 0
    for seed in range(SEED_COUNT):
        state = start_round(seed)
        fast = FastRound(seed)
        while True:
            state, ref_event = play_turn(state)
            fast_event = fast.play_turn()
            assert fast_event == ref_event
            if ref_event not in ("discard", "call"):
                break
        assert tuple(frozenset(r) for r in fast.reds) == state.reds
        red_seen += sum(len(r) for r in state.reds)
    assert red_seen > 0
