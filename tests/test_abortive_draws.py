"""途中流局（四家立直・四風連打）のテスト。

参照経路と対戦経路に同じ操作列を与え、結果（result）が一致することと、期待した流局かどうかを確かめる。
操作列は「(家, 捨てる牌の種類, 立直を宣言するか)」の列で、ツモは含めない（手牌は直接置く）。
"""

from dataclasses import replace

from mahjong.fast import FastRound
from mahjong.nagashi import is_terminal_or_honor
from mahjong.reference import _resolve, discard, start_round

# 牌の種類の番号: 1m=0、1p=9、2p=10、3p=11、4p=12、東=27、南=28、西=29、北=30
EAST, SOUTH, WEST, NORTH = 27, 28, 29, 30
# 手牌の基礎。1m3m5m7m9m2p4p6p8p1s3s5s（13枚）に近い形は、どの牌でも和了にならない
FAR_BASE = [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22]
# 1m〜9m、1p1p2p3p（13枚）。4p（種類 12）で和了する聴牌形
TENPAI_4P = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11]
# 4p の種類の番号
KIND_4P = 12


def reference_result(hands, ops, riichi=(False, False, False, False), calls=0):
    """
    JSON-like comment
    {
      "責務": { "reference_result": "参照経路で、指定の手牌と操作列を進め、局の結果と最後の事象を返す" },
      "処理": ["手牌と立直と鳴き数を置く", "操作ごとに打牌（立直の宣言を含む）と判定を行い、流局・和了・ロンで止める"],
      "引数": {
        "hands": "家ごとの手牌（牌の種類の列、13枚）",
        "ops": "(家, 牌の種類, 立直を宣言するか) の列",
        "riichi": "最初から立直している家の真偽（家ごと）",
        "calls": "局の途中の鳴きの数（四風連打の判定に使う）"
      },
      "戻り値": { "result": "局の結果（例: (\"ryukyoku\",)）", "event": "最後の事象" }
    }
    """
    state = start_round(0)
    state = replace(
        state,
        hands=tuple(tuple(sorted(hand)) for hand in hands),
        discards=tuple(() for _ in range(4)),
        discard_red=((),) * 4,
        taken=((),) * 4,
        reds=(frozenset(),) * 4,
        riichi=tuple(riichi),
        calls=calls,
    )
    event = "discard"
    for seat, kind, declare in ops:
        state = replace(state, turn=seat)
        state = discard(state, kind, declare)
        state, event = _resolve(state, seat, kind)
        if event != "discard":
            break
    return state.result, event


def fast_result(hands, ops, riichi=(False, False, False, False), calls=0):
    """
    JSON-like comment
    {
      "責務": { "fast_result": "対戦経路で、指定の手牌と操作列を進め、局の結果と最後の事象を返す" },
      "処理": [
        "枚数配列に手牌を置き、立直と鳴き数を設定する",
        "操作ごとに捨て牌と立直の記録を更新し、_resolve で判定する（play_turn の打牌の後と同じ手順）",
        "流局・和了・ロンで止める"
      ],
      "引数": {
        "hands": "家ごとの手牌（牌の種類の列、13枚）",
        "ops": "(家, 牌の種類, 立直を宣言するか) の列",
        "riichi": "最初から立直している家の真偽（家ごと）",
        "calls": "局の途中の鳴きの数（四風連打の判定に使う）"
      },
      "戻り値": { "result": "局の結果（例: (\"ryukyoku\",)）", "event": "最後の事象" }
    }
    """
    fast = FastRound(0)
    for seat, hand in enumerate(hands):
        fast.counts[seat] = [0] * len(fast.counts[seat])
        for kind in hand:
            fast.counts[seat][kind] += 1
    fast.reds = [frozenset() for _ in range(4)]
    fast.riichi = list(riichi)
    fast.calls = calls
    event = "discard"
    for seat, kind, declare in ops:
        fast.turn = seat
        fast.last_draw = None
        first_discard = not fast.discards[seat]
        fast._discard_tile(seat, kind)
        if not is_terminal_or_honor(kind):
            fast.nagashi[seat] = False
        if declare:
            fast.riichi[seat] = True
            fast.ippatsu[seat] = fast.rules.ippatsu
            fast.double_riichi[seat] = first_discard and fast.calls == 0 and fast.rules.double_riichi
        else:
            fast.ippatsu[seat] = False
        if not fast.riichi[seat]:
            fast.passed[seat] = False
        fast.turn = (seat + 1) % 4
        event = fast._resolve(seat, kind)
        if event != "discard":
            break
    return fast.result, event


def assert_both_paths(hands, ops, expected_result, riichi=(False, False, False, False), calls=0):
    """
    JSON-like comment
    {
      "責務": { "assert_both_paths": "参照経路と対戦経路の結果が一致し、期待の結果になることを確かめる" },
      "引数": {
        "hands": "家ごとの手牌",
        "ops": "操作列",
        "expected_result": "期待する局の結果（None なら流局にならず、局は続く）",
        "riichi": "最初から立直している家",
        "calls": "局の途中の鳴きの数"
      }
    }
    """
    ref_result, ref_event = reference_result(hands, ops, riichi, calls)
    fast_res, fast_event = fast_result(hands, ops, riichi, calls)
    assert ref_result == fast_res
    assert ref_event == fast_event
    assert ref_result == expected_result


def test_four_riichi_with_no_ron_is_ryukyoku():
    """
    JSON-like comment
    {
      "責務": { "test_four_riichi_with_no_ron_is_ryukyoku": "4人目の立直の打牌がロンされずに通ったら流局になることを確かめる" }
    }
    """
    hands = [FAR_BASE + [EAST], FAR_BASE + [EAST], FAR_BASE + [EAST], FAR_BASE + [EAST]]
    ops = [(3, EAST, True)]
    assert_both_paths(hands, ops, ("ryukyoku",), riichi=(True, True, True, False))


def test_four_riichi_with_ron_is_not_ryukyoku():
    """
    JSON-like comment
    {
      "責務": { "test_four_riichi_with_ron_is_not_ryukyoku": "4人目の立直の打牌にロンが出たら、流局にならずロンになることを確かめる" }
    }
    """
    hands = [TENPAI_4P, FAR_BASE + [EAST], FAR_BASE + [EAST], FAR_BASE + [KIND_4P]]
    ops = [(3, KIND_4P, True)]
    assert_both_paths(hands, ops, ("ron", (0,), 3), riichi=(True, True, True, False))


def test_three_riichi_is_not_ryukyoku():
    """
    JSON-like comment
    {
      "責務": { "test_three_riichi_is_not_ryukyoku": "立直が3人の時点では、流局にならないことを確かめる" }
    }
    """
    hands = [FAR_BASE + [EAST], FAR_BASE + [EAST], FAR_BASE + [EAST], FAR_BASE + [SOUTH]]
    ops = [(3, SOUTH, False)]
    assert_both_paths(hands, ops, None, riichi=(True, True, True, False))


def test_four_same_first_discards_are_ryukyoku():
    """
    JSON-like comment
    {
      "責務": { "test_four_same_first_discards_are_ryukyoku": "4家の第一打が同じ風牌で鳴きが無ければ、四風連打の流局になることを確かめる" }
    }
    """
    hands = [FAR_BASE + [wind] for wind in (SOUTH, SOUTH, SOUTH, SOUTH)]
    ops = [(0, SOUTH, False), (1, SOUTH, False), (2, SOUTH, False), (3, SOUTH, False)]
    assert_both_paths(hands, ops, ("ryukyoku",))


def test_three_same_first_discards_wait_for_the_fourth():
    """
    JSON-like comment
    {
      "責務": { "test_three_same_first_discards_wait_for_the_fourth": "3人目までの第一打が同じでも、4人目の打牌が揃うまで判定しないことを確かめる" }
    }
    """
    hands = [FAR_BASE + [EAST] for _ in range(4)]
    ops = [(0, EAST, False), (1, EAST, False), (2, EAST, False)]
    assert_both_paths(hands, ops, None)


def test_different_first_discard_winds_are_not_ryukyoku():
    """
    JSON-like comment
    {
      "責務": { "test_different_first_discard_winds_are_not_ryukyoku": "4家の第一打が違う風牌なら、四風連打にならないことを確かめる" }
    }
    """
    hands = [FAR_BASE + [EAST], FAR_BASE + [EAST], FAR_BASE + [EAST], FAR_BASE + [WEST]]
    ops = [(0, EAST, False), (1, EAST, False), (2, EAST, False), (3, WEST, False)]
    assert_both_paths(hands, ops, None)


def test_a_call_in_the_first_round_prevents_four_wind_ryukyoku():
    """
    JSON-like comment
    {
      "責務": { "test_a_call_in_the_first_round_prevents_four_wind_ryukyoku": "第一巡の途中で鳴きが入ったら、同じ風牌が揃っても四風連打にならないことを確かめる" },
      "補足": ["鳴きの結果は calls で表す（鳴きの数が1以上）"]
    }
    """
    hands = [FAR_BASE + [NORTH] for _ in range(4)]
    ops = [(0, NORTH, False), (1, NORTH, False), (2, NORTH, False), (3, NORTH, False)]
    assert_both_paths(hands, ops, None, calls=1)
