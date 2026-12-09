"""Botzone の bot の槓（暗槓、補槓）と、他家の補槓への抢槓のテスト。

期待値は、審判（judge/main.cpp）の槓の手順から導いた。
- 暗槓（GANG 牌）は、手牌の4枚（引いた牌を含む）を面子にする。
- 補槓（BUGANG 牌）は、既存のポンに手牌の1枚を加える。
- 山（各座席34枚）が空だと、審判は槓を WA にする。
公式の実行結果との照合は未実施。
"""

from __future__ import annotations

from mahjong_app.botzone import WALL_PER_SEAT, _Table, decide_response
from mahjong_app.fan_tiles import PACK_TYPE_KONG, PACK_TYPE_PUNG

from tests.test_botzone_win import SEVEN_PAIRS_13, _deal, _init


def _kinds(*names: str) -> list[int]:
    """
    JSON-like comment
    {
      "責務": { "_kinds": "テスト用に、Botzone の牌の名前を牌の種類の列にする" },
      "引数": { "names": "牌の名前（W1 など）" },
      "戻り値": { "kinds": "牌の種類の列" }
    }
    """
    from mahjong_app.botzone import tile_kind_of

    return [tile_kind_of(name) for name in names]


def test_wall_of_each_seat_starts_at_34_minus_hand() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_wall_of_each_seat_starts_at_34_minus_hand": "初配牌の後、各座席の山の残りは 34 - 13 - 花牌数 であることを確かめる" }
    }
    """
    state = _Table()
    state.apply("0 0 0", None, False)
    state.apply(_deal(SEVEN_PAIRS_13, flowers=(1, 0, 2, 0)), None, False)
    assert state.wall == [
        WALL_PER_SEAT - 13 - 1,
        WALL_PER_SEAT - 13,
        WALL_PER_SEAT - 13 - 2,
        WALL_PER_SEAT - 13,
    ]


def test_kong_is_blocked_when_a_wall_is_empty() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_kong_is_blocked_when_a_wall_is_empty": "自分または次の座席の山が空なら、暗槓をしないことを確かめる" }
    }
    """
    state = _Table()
    state.me = 0
    state.counts[_kinds("W1")[0]] = 4
    state.wall = [5, 0, 5, 5]
    assert state._own_kong_response(_kinds("W1")[0]) is None


def test_applying_own_concealed_kong_moves_four_tiles_into_a_pack() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_applying_own_concealed_kong_moves_four_tiles_into_a_pack": "暗槓の応答で、手牌の4枚が槓の面子になることを確かめる" }
    }
    """
    state = _Table()
    kind = _kinds("W1")[0]
    state.counts[kind] = 4
    state.counts[_kinds("W3")[0]] = 3
    state._apply_own_response("GANG W1", None)
    assert state.counts[kind] == 0
    assert state.fixed == 1
    assert state.packs == [(PACK_TYPE_KONG, kind)]


def test_applying_added_kong_turns_the_pung_into_a_kong() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_applying_added_kong_turns_the_pung_into_a_kong": "補槓の応答で、既存のポンが槓になり、手牌の1枚が減ることを確かめる" }
    }
    """
    state = _Table()
    kind = _kinds("W1")[0]
    state.packs = [(PACK_TYPE_PUNG, kind)]
    state.fixed = 1
    state.counts[kind] = 1
    state._apply_own_response("BUGANG W1", None)
    assert state.counts[kind] == 0
    assert state.packs == [(PACK_TYPE_KONG, kind)]
    assert state.fixed == 1


def test_others_added_kong_that_completes_my_hand_can_be_robbed() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_others_added_kong_that_completes_my_hand_can_be_robbed": "他家の補槓の牌で自分の手が完成するなら、抢槓の和了（HU）を返すことを確かめる" },
      "補足": [ "門前の6対子と W1 の1枚で、七対子の形になる" ]
    }
    """
    deal = _deal("W3 W3 W5 W5 W7 W7 W9 W9 T2 T2 T4 T4 W1")
    requests = [_init(), deal, "3 1 BUGANG W1"]
    assert decide_response(requests, ["", ""]) == "HU"


def test_others_concealed_kong_is_not_robbable() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_others_concealed_kong_is_not_robbable": "他家の暗槓（GANG）では、抢槓の和了をしないことを確かめる" }
    }
    """
    deal = _deal("W3 W3 W5 W5 W7 W7 W9 W9 T2 T2 T4 T4 W1")
    requests = [_init(), deal, "3 1 GANG W1"]
    assert decide_response(requests, ["", ""]) == "PASS"
