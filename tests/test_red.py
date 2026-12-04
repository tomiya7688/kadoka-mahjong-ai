"""赤ドラ（赤い5）のテスト。牌山の赤い5、赤い5の状態、赤ドラの翻を確かめる。"""

from mahjong.reference import start_round
from mahjong.scoring import Context, score_hand
from mahjong.tiles import kind_of_name
from mahjong.wall import RED_FIVE_KINDS, RED_TILE_BASE, build_wall, is_red_tile, tile_kind
from mahjong.hand import red_after_discard


def test_wall_has_one_red_five_per_suit_and_the_rest_are_normal():
    # 136枚の中に、赤い5が3枚（5m・5p・5s）。それぞれ種類は通常の5と同じ
    wall = build_wall(7)
    assert len(wall) == 136
    reds = [tile for tile in wall if is_red_tile(tile)]
    assert sorted(tile_kind(tile) for tile in reds) == sorted(RED_FIVE_KINDS)
    for kind in RED_FIVE_KINDS:
        assert sum(1 for tile in wall if tile_kind(tile) == kind) == 4
    assert all(RED_TILE_BASE <= tile < RED_TILE_BASE + 3 for tile in reds)


def test_red_five_is_discarded_only_when_it_is_the_last_copy():
    # 5mの赤が手にあり、通常の5mが残っているなら、赤は残る（通常の5mを捨てる）
    reds, red_discarded = red_after_discard(frozenset({kind_of_name("5m")}), 2, kind_of_name("5m"))
    assert kind_of_name("5m") in reds and red_discarded is False
    reds, red_discarded = red_after_discard(frozenset({kind_of_name("5m")}), 1, kind_of_name("5m"))
    assert reds == frozenset() and red_discarded is True


def test_a_red_five_adds_one_han_as_dora():
    # 234m 567m 678s 345p 33p（5pでロン）は断么九の1翻。赤い5が1つあれば2翻
    counts = [0] * 34
    for name in ["2m", "3m", "4m", "5m", "6m", "7m", "6s", "7s", "8s", "3p", "4p", "5p", "3p", "3p"]:
        counts[kind_of_name(name)] += 1
    plain = score_hand(counts, kind_of_name("5p"), Context(dora=0))
    with_red = score_hand(counts, kind_of_name("5p"), Context(dora=1))
    assert plain is not None and with_red is not None
    assert with_red.han == plain.han + 1


def test_a_new_round_starts_with_the_reds_in_the_initial_hands():
    # 配牌に赤い5があれば、その家の赤い5の状態に入る
    state = start_round(3)
    for seat in range(4):
        held = {tile_kind(t) for t in state.wall[seat * 13:(seat + 1) * 13] if is_red_tile(t)}
        assert state.reds[seat] == frozenset(held)
