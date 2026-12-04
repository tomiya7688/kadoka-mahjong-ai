"""ロン和了の判定（フリテン・役・捨てた家の次からの順）のテスト。"""

from mahjong.ron import is_furiten, ron_candidates
from mahjong.tiles import kind_of_name


def counts_from(names: list[str]) -> list[int]:
    # JSON-like comment
    # {
    #   "責務": { "counts_from": "牌の名前の列を、枚数の列（長さ34）に変換するテスト用の補助関数" },
    #   "引数": { "names": "牌の名前（例: 1m）の列" },
    #   "戻り値": { "counts": "牌の種類ごとの枚数（長さ34）" }
    # }
    counts = [0] * 34
    for name in names:
        counts[kind_of_name(name)] += 1
    return counts


# 234m 234m 56p 678s 55s（13枚）。待ちは4pと7p。7pでロンすると平和・断么九・一盃口の3翻
HAND_WAIT_4P_7P = ["2m", "3m", "4m", "2m", "3m", "4m", "5p", "6p", "6s", "7s", "8s", "5s", "5s"]


def empty_hand() -> list[int]:
    return [0] * 34


def test_ron_from_the_next_seat_when_waiting_on_the_discard():
    # 0番が7pを捨てたとき、1番が7pを待っていればロンできる
    hands = [empty_hand(), counts_from(HAND_WAIT_4P_7P), empty_hand(), empty_hand()]
    discards = [[], [], [], []]
    riichi = [False] * 4
    wall = [0] * 136
    assert ron_candidates(hands, discards, riichi, wall, 0, kind_of_name("7p")) == [1]


def test_furiten_blocks_ron():
    # 自分が4pを捨てていれば、待ち牌（4p・7p）が通るのでフリテン。ロンできない
    counts = counts_from(HAND_WAIT_4P_7P)
    assert is_furiten(counts, [kind_of_name("4p")])
    assert not is_furiten(counts, [kind_of_name("1s")])
    hands = [empty_hand(), counts, empty_hand(), empty_hand()]
    discards = [[], [kind_of_name("4p")], [], []]
    riichi = [False] * 4
    assert ron_candidates(hands, discards, riichi, [0] * 136, 0, kind_of_name("7p")) == []


def test_no_ron_without_yaku():
    # 役のない和了形（対子と順子と刻子だけでも役がない形）はロンできない
    names = ["1m", "1m", "1m", "9m", "9m", "9m", "1p", "2p", "3p", "7s", "8s", "9s", "1z"]
    hands = [empty_hand(), counts_from(names), empty_hand(), empty_hand()]
    discards = [[], [], [], []]
    riichi = [False] * 4
    assert ron_candidates(hands, discards, riichi, [0] * 136, 0, kind_of_name("1z")) == []


def test_candidates_follow_turn_order_from_the_discarder():
    # 3番と1番が両方ロンできるとき、捨てた家（2番）の次の家（3番）が先に並ぶ
    hands = [empty_hand(), counts_from(HAND_WAIT_4P_7P), empty_hand(), counts_from(HAND_WAIT_4P_7P)]
    discards = [[], [], [], []]
    riichi = [False] * 4
    assert ron_candidates(hands, discards, riichi, [0] * 136, 2, kind_of_name("7p")) == [3, 1]


def test_passed_win_is_blocked_until_the_state_clears_it():
    # 234m 567m 678s 33p 24p（13枚）は3pで和了できる。見逃しの状態があればロンできない
    from mahjong.ron import ron_check

    hand = [0] * 34
    for name in ["2m", "3m", "4m", "5m", "6m", "7m", "6s", "7s", "8s", "3p", "3p", "2p", "4p"]:
        hand[kind_of_name(name)] += 1
    hands = [[0] * 34, hand, [0] * 34, [0] * 34]
    discards = [[], [], [], []]
    kind = kind_of_name("3p")
    seats, blocked = ron_check(hands, discards, (False,) * 4, [False] * 4, [0] * 136, 0, kind)
    assert seats == [1] and blocked == []
    seats, blocked = ron_check(hands, discards, (False,) * 4, [False, True, False, False], [0] * 136, 0, kind)
    assert seats == [] and blocked == [1]
