"""状態ビュー（StateView）と例のAIのテスト。

設計: docs/features/ai-interface.md
"""

from mahjong.reference import draw, start_round
from mahjong.sample_ai import pick_min_shanten
from mahjong.shanten import shanten
from mahjong.state_view import build_view
from mahjong.tiles import kind_of_name


def test_view_of_dealer_after_draw_has_discard_options_and_shanten():
    # 親の配牌にツモを足した14枚の型。打牌の候補と、打牌ごとの向聴数が入る
    state, _ = draw(start_round(11))
    view = build_view(state, 0)
    assert view.seat == 0 and view.dealer is True
    assert sum(view.own_hand) == 14
    assert view.shanten == shanten(list(view.own_hand))
    kinds = {action["kind"] for action in view.legal if action["type"] == "discard"}
    assert kinds == set(view.discard_shanten)
    assert view.ukeire == ()


def test_view_of_non_turn_seat_has_no_actions():
    # 手番でない家には、行動がない（ロンの窓ではない）
    state, _ = draw(start_round(11))
    view = build_view(state, 2)
    assert view.legal == ()


def test_thirteen_tile_view_lists_ukeire_with_remaining_counts():
    # 13枚の型（ツモの前）なら、有効牌と残り枚数を持つ
    state = start_round(11)
    view = build_view(state, 1)
    assert view.discard_shanten == {}
    for item in view.ukeire:
        assert 1 <= item["remaining"] <= 4


def test_visible_and_remaining_counts_agree():
    # 見えている枚数と残りの枚数は、足すと4枚になる（4枚を超えるなら残りは0）
    state, _ = draw(start_round(5))
    view = build_view(state, 0)
    for kind in range(34):
        assert view.remaining[kind] == max(0, 4 - view.visible[kind])


def test_view_to_dict_is_json_friendly():
    import json

    state, _ = draw(start_round(9))
    data = build_view(state, 0).to_dict()
    # JSON にできれば、形式として問題なし
    text = json.dumps(data, ensure_ascii=False)
    assert json.loads(text)["seat"] == 0


def test_sample_ai_picks_a_legal_discard():
    state, _ = draw(start_round(21))
    view = build_view(state, 0)
    action = pick_min_shanten(view)
    assert action in view.legal
    assert action["type"] == "discard"


def test_sample_ai_prefers_tsumo_when_legal():
    # ツモ和了が合法なら、必ずそれを選ぶ（この例では和了形を作るのは難しいため、
    # 合法な行動の列を直接与えて、規則だけを確かめる）
    from mahjong.state_view import StateView

    base = build_view(draw(start_round(3))[0], 0)
    view = StateView(**{**base.__dict__, "legal": ({"type": "discard", "kind": kind_of_name("1m"), "riichi": False},
                                                   {"type": "tsumo"})})
    assert pick_min_shanten(view) == {"type": "tsumo"}


def test_ron_window_offers_pass_and_not_discards():
    # 他家の捨て牌に対する窓では、見送りだけ（ロンできなければ）が合法な行動になる
    from mahjong.reference import discard

    state, _ = draw(start_round(8))
    kind = state.hands[0][0]
    after = discard(state, kind)
    view = build_view(after, 2, discarder=0)
    types = {action["type"] for action in view.legal}
    assert "pass" in types
    assert "discard" not in types and "tsumo" not in types
