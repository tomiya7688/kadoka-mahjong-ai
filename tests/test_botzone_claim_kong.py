"""Botzone の bot の明槓（他家の打牌を3枚と合わせて槓する）のテスト。

期待値は、審判（judge/main.cpp）の checkInputPLAY2 の GANG 分岐から導いた。
- 審判は、鳴きの応答を「GANG」の1語で求める（牌名は付けない）。
- 槓をした家は、手牌の同じ牌3枚を取り除き、打牌した家を面子の提供者にする。
- 槓の後、槓をした家は嶺上牌の「2 牌」の要求を受ける。
- 審判は、槓の前に自分の山と、次の座席の山が空だと WA にする。
公式の実行結果との照合は未実施。
"""

from __future__ import annotations

from mahjong_app.botzone import WALL_PER_SEAT, _Table, decide_response, tile_kind_of
from mahjong_app.fan_tiles import PACK_TYPE_KONG

from tests.test_botzone_win import _deal, _init

# 同じ牌（W5）が3枚あり、他は面子と対子にならない13枚（テンパイに近い形）
KONG_CANDIDATE_13 = "W5 W5 W5 W1 W2 W3 T1 T2 T3 T4 T5 T6 F1"


def _kind(name: str) -> int:
    """
    JSON-like comment
    {
      "責務": { "_kind": "テスト用に、Botzone の牌の名前を牌の種類にする" },
      "引数": { "name": "牌の名前（W5 など）" },
      "戻り値": { "kind": "牌の種類" }
    }
    """
    return tile_kind_of(name)


def test_claiming_a_discard_with_three_matching_tiles_answers_gang() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_claiming_a_discard_with_three_matching_tiles_answers_gang": "手牌に同じ牌が3枚あり、他家の打牌がその牌のとき、GANG と答えることを確かめる" }
    }
    """
    requests = [_init(0, 0), _deal(KONG_CANDIDATE_13), "3 1 DRAW", "3 1 PLAY W5"]
    responses = ["PASS", "PASS", "PASS"]
    assert decide_response(requests, responses) == "GANG"


def test_claiming_is_refused_with_only_two_matching_tiles() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_claiming_is_refused_with_only_two_matching_tiles": "同じ牌が2枚しかないときは、明槓をしないことを確かめる" }
    }
    """
    requests = [_init(0, 0), _deal("W5 W5 W1 W2 W3 T1 T2 T3 T4 T5 T6 F1 F2"), "3 1 DRAW", "3 1 PLAY W5"]
    responses = ["PASS", "PASS", "PASS"]
    assert decide_response(requests, responses) != "GANG"


def test_claim_is_refused_when_the_claimers_wall_is_empty() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_claim_is_refused_when_the_claimers_wall_is_empty": "自分の山が空なら、明槓を判定で拒否することを確かめる" },
      "処理": ["審判は槓の後に自分の山から嶺上牌を取るため、空の山では WA になる"]
    }
    """
    state = _Table()
    state.counts[_kind("W5")] = 3
    state.wall = [0, 5, 5, 5]
    assert state._can_claim_kong(1, _kind("W5")) is False


def test_claim_is_refused_when_the_discarders_next_wall_is_empty() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_claim_is_refused_when_the_discarders_next_wall_is_empty": "打牌した家の次の座席の山が空なら、明槓を拒否することを確かめる" }
    }
    """
    state = _Table()
    state.me = 0
    state.counts[_kind("W5")] = 3
    # 打牌した家は 1 なので、次の座席は 2
    state.wall = [5, 5, 0, 5]
    assert state._can_claim_kong(1, _kind("W5")) is False


def test_applying_a_claimed_kong_moves_three_tiles_and_the_discard_into_a_pack() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_applying_a_claimed_kong_moves_three_tiles_and_the_discard_into_a_pack": "明槓の応答で、手牌の3枚が減り、副露に槓が1つ増えることを確かめる" }
    }
    """
    state = _Table()
    kind = _kind("W5")
    state.counts[kind] = 3
    state.counts[_kind("W1")] = 1
    state._apply_own_response("GANG", kind)
    assert state.counts[kind] == 0
    assert state.fixed == 1
    assert state.packs == [(PACK_TYPE_KONG, kind)]


def test_wall_of_each_seat_is_checked_when_claiming_from_the_real_deal() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_wall_of_each_seat_is_checked_when_claiming_from_the_real_deal": "配牌の山の残りから、明槓の判定に使う山の枚数が正しいことを確かめる" }
    }
    """
    requests = [_init(0, 0), _deal(KONG_CANDIDATE_13)]
    state = _Table()
    state.apply(requests[0], None, False)
    state.apply(requests[1], None, False)
    assert state.wall == [WALL_PER_SEAT - 13] * 4
