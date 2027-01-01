"""手牌の並びの偏りに基づく評価の部品（SmoothComponent）のテスト。

テトリスの穴の数・列の高さのばらつきの考え方を借りた部品（設計書は未作成）。
"""

from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_smooth import SmoothComponent
from mahjong.reference import draw, start_round
from mahjong.registry import EXTENDED_COMPONENTS
from mahjong.state_view import build_view
from mahjong.tiles import kind_of_name


def _view_with_hand(hand_counts, legal):
    # 指定した手牌の枚数（長さ34）と、合法な行動を持つ状態ビューを作る（席は 0）
    base = build_view(draw(start_round(21))[0], 0)
    return replace(base, own_hand=tuple(hand_counts), legal=tuple(legal))


def _hand(names):
    # 牌の名前の列から、手牌の枚数（長さ34）を作る
    counts = [0] * 34
    for name in names:
        counts[kind_of_name(name)] += 1
    return counts


def _discard(name):
    # 牌の名前から、打牌の行動（立直なし）を作る
    return {"type": "discard", "kind": kind_of_name(name), "riichi": False}


def test_discard_that_reduces_unevenness_scores_higher():
    # 1m が 3 枚あると萬の列が偏っている。1m を切ると偏りが減るので、
    # 孤立した 5p を切る場合より点が高い
    hand = _hand(["1m", "1m", "1m", "5p", "9s"])
    view = _view_with_hand(hand, [_discard("1m"), _discard("5p")])
    scores = SmoothComponent().scores(view)
    assert scores[action_key(_discard("1m"))] > scores[action_key(_discard("5p"))]
    # 偏りの減少は正（1m を切ると偏りが減る）
    assert scores[action_key(_discard("1m"))] > 0.0


def test_same_input_gives_same_scores():
    # 同じ入力（同じ手牌と合法な行動）なら、何度呼んでも同じ結果になる
    hand = _hand(["1m", "1m", "2m", "4p", "7p", "9s", "1z"])
    legal = [_discard("1m"), _discard("4p"), _discard("9s"), _discard("1z")]
    view = _view_with_hand(hand, legal)
    first = SmoothComponent().scores(view)
    second = SmoothComponent().scores(view)
    assert first == second
    assert first == SmoothComponent().scores(view)


def test_empty_legal_does_not_raise_and_returns_empty():
    # 合法な行動が空でも例外にならず、空の辞書を返す
    view = _view_with_hand(_hand(["1m", "2m", "3m"]), [])
    assert SmoothComponent().scores(view) == {}


def test_win_and_pass_actions_use_fixed_scores():
    # 和了は WIN_SCORE、見送り（pass）は 0.0 の点数になる
    view = _view_with_hand(
        _hand(["1m", "2m", "3m"]),
        [{"type": "tsumo"}, {"type": "pass"}, _discard("1m")],
    )
    scores = SmoothComponent().scores(view)
    assert scores[action_key({"type": "tsumo"})] == WIN_SCORE
    assert scores[action_key({"type": "pass"})] == 0.0


def test_smooth_is_registered_in_extended_components():
    # 拡張の登録に名前 smooth で入っている
    assert isinstance(EXTENDED_COMPONENTS["smooth"], SmoothComponent)
    assert EXTENDED_COMPONENTS["smooth"].name == "smooth"
