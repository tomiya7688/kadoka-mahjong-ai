"""AIの入力（StateView）に、他家の手牌・未公開の山の並びが入らないことのテスト。

Issue #48 の完了条件を確かめる。
"""

from dataclasses import fields, replace

from mahjong.reference import start_round
from mahjong.state_view import build_view
from mahjong.tiles import KIND_COUNT
from mahjong.wall import DEAD_WALL_SIZE


# JSON-like comment
# {
#   "責務": { "_count_tuple": "手牌を、牌の種類ごとの枚数の列（長さ34）にする" },
#   "引数": { "hand": "牌の種類の列" },
#   "戻り値": { "counts": "牌の種類ごとの枚数（長さ34）のタプル" }
# }
def _count_tuple(hand) -> tuple:
    counts = [0] * KIND_COUNT
    for kind in hand:
        counts[kind] += 1
    return tuple(counts)


# JSON-like comment
# {
#   "責務": { "test_other_hands_do_not_change_view": "他家の手牌を入れ替えても、自分の視点の状態が変わらないことを確かめる" },
#   "処理": ["seed 1 の局から、座席0の視点を作る", "座席1と座席2の手牌を入れ替えて、同じ視点になることを確かめる"],
#   "検証の意図": "AIの入力に、他家の手牌の中身が使われていないことを確かめる"
# }
def test_other_hands_do_not_change_view():
    state = start_round(seed=1)
    base = build_view(state, 0)
    # 座席1と座席2の手牌を入れ替える（hands は tuple なので組み直す）
    hands = list(state.hands)
    hands[1], hands[2] = hands[2], hands[1]
    swapped = replace(state, hands=tuple(hands))
    assert build_view(swapped, 0) == base


# JSON-like comment
# {
#   "責務": { "test_unrevealed_live_wall_order_does_not_change_view": "未公開の山の並びを変えても、視点の状態が変わらないことを確かめる" },
#   "処理": [
#     "seed 1 の局から、座席0の視点を作る",
#     "draw_pos から王牌を除いた末尾までの山を逆順にする（王牌は変えない）",
#     "逆順の山の視点が同じになることを確かめる"
#   ],
#   "検証の意図": "まだ引かれていない山の並びが、AIの入力に入らないことを確かめる"
# }
def test_unrevealed_live_wall_order_does_not_change_view():
    state = start_round(seed=1)
    base = build_view(state, 0)
    # 王牌（末尾 DEAD_WALL_SIZE 枚）の前までを、draw の条件（draw_pos < live_end）に合わせて逆順にする
    live_end = len(state.wall) - DEAD_WALL_SIZE
    wall = list(state.wall)
    wall[state.draw_pos:live_end] = wall[state.draw_pos:live_end][::-1]
    reversed_state = replace(state, wall=tuple(wall))
    assert build_view(reversed_state, 0) == base


# JSON-like comment
# {
#   "責務": { "test_view_fields_hide_other_hands": "座席1と座席2の手牌の枚数が、自分の手牌以外のフィールドに出ていないことを確かめる" },
#   "処理": [
#     "自分と他家の手牌が異なる局を選ぶ（seed 1）",
#     "視点の各フィールドを列挙し、own_hand 以外に他家の手牌の枚数の列が入っていないか確かめる"
#   ],
#   "検証の意図": "他家の手牌が、公開情報の計算結果の形でも漏れていないことを確かめる"
# }
def test_view_fields_hide_other_hands():
    state = start_round(seed=1)
    view = build_view(state, 0)
    # 偶然の一致を避けるため、座席1と座席2の手牌が自分の手牌と異なることを前提にする
    for seat in (1, 2):
        assert _count_tuple(state.hands[seat]) != view.own_hand
    for seat in (1, 2):
        other = _count_tuple(state.hands[seat])
        for field in fields(view):
            if field.name == "own_hand":
                continue
            assert getattr(view, field.name) != other, field.name


# JSON-like comment
# {
#   "責務": { "test_visible_counts_come_from_public_info_only": "見えている枚数と残りの枚数が、自分の手牌とドラ表示牌だけから求めた期待値と一致することを確かめる" },
#   "処理": [
#     "seed 1 の局の配牌直後（副露・捨て牌なし）の視点を作る",
#     "期待する見えている枚数を、自分の手牌とドラ表示牌の枚数の和で作る",
#     "期待する残りの枚数を、4 から見えている枚数を引いて0未満にしない値で作る",
#     "視点の visible と remaining が期待値と一致することを確かめる"
#   ],
#   "検証の意図": "他家の手牌の枚数が、公開情報の計算結果に混入していないことを、期待値との完全一致で確かめる"
# }
def test_visible_counts_come_from_public_info_only():
    state = start_round(seed=1)
    view = build_view(state, 0)
    expected_visible = [a + b for a, b in zip(view.own_hand, _count_tuple(view.dora_indicators))]
    expected_remaining = [max(0, 4 - n) for n in expected_visible]
    assert tuple(expected_visible) == tuple(view.visible)
    assert tuple(expected_remaining) == tuple(view.remaining)
