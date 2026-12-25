"""トランプのカウンティングの考え方（見えていない牌の偏り）に基づく評価の部品のテスト。

設計: docs/features/ai-method-count.md
"""

from dataclasses import replace

from mahjong.components import COMPONENTS, WIN_SCORE, action_key
from mahjong.method_count import CountComponent, _helpful_unseen
from mahjong.reference import draw, start_round
from mahjong.registry import EXTENDED_COMPONENTS
from mahjong.state_view import build_view
from mahjong.tiles import kind_of_name


def _counts_of(names: list[str]) -> tuple:
    # 牌の名前の列から、長さ34の手牌の枚数を作る（テスト用の補助）
    own = [0] * 34
    for name in names:
        own[kind_of_name(name)] += 1
    return tuple(own)


def _view_with_hand(names: list[str], legal: tuple):
    # 実際の局面の視点を作り、手牌・残り枚数・合法手だけを差し替える
    # 残り枚数は、4枚から手牌の枚数を引いた値（捨て牌や副露は無いとする）
    base = build_view(draw(start_round(21))[0], 0)
    own = _counts_of(names)
    remaining = tuple(max(0, 4 - copies) for copies in own)
    return replace(base, own_hand=own, own_melds=(), remaining=remaining, legal=legal)


def _discard(name: str) -> dict:
    # 打牌の行動の辞書（テスト用の補助）
    return {"type": "discard", "kind": kind_of_name(name), "riichi": False}


# 14枚の手（1m〜9m、1p を2枚、4s、7z、5p）。1m〜9m の連は形を作るので、外れの字牌と比べて差が出る
HAND = ["1m", "2m", "3m", "4m", "5m", "6m", "7m", "8m", "9m", "1p", "1p", "4s", "7z", "5p"]


def _legal_for(names: list[str]) -> tuple:
    # 手牌の種類ごとに打牌の行動を作る（重複は除く）
    return tuple(_discard(name) for name in dict.fromkeys(names))


def test_discard_scores_follow_helpful_unseen_count():
    # 形を助ける未見の牌が多い打牌ほど点数が高い（点数の差は枚数の差と同じ）
    legal = _legal_for(HAND)
    scores = CountComponent().scores(_view_with_hand(HAND, legal))
    kinds = sorted({action["kind"] for action in legal})
    counts = {kind: _helpful_unseen(_view_with_hand(HAND, legal), kind) for kind in kinds}
    best = max(kinds, key=lambda kind: counts[kind])
    worst = min(kinds, key=lambda kind: counts[kind])
    assert scores[f"discard:{best}"] > scores[f"discard:{worst}"]
    for kind in kinds:
        mean = sum(counts.values()) / len(counts)
        assert scores[f"discard:{kind}"] == float(counts[kind]) - mean


def test_same_input_gives_same_scores():
    # 同じ入力なら、同じ結果になる（決定的）
    legal = _legal_for(HAND)
    view = _view_with_hand(HAND, legal)
    assert CountComponent().scores(view) == CountComponent().scores(view)


def test_no_discard_candidates_gives_empty_scores():
    # 打牌の候補が無ければ、点数は空の辞書になる
    view = _view_with_hand(HAND, ())
    assert CountComponent().scores(view) == {}


def test_win_actions_get_win_score_and_pass_gets_zero():
    # ツモ和了とロン和了は WIN_SCORE、見送りは 0
    view = _view_with_hand(HAND, ({"type": "tsumo"}, {"type": "ron"}, {"type": "pass"}))
    scores = CountComponent().scores(view)
    assert scores["tsumo"] == WIN_SCORE
    assert scores["ron"] == WIN_SCORE
    assert scores["pass"] == 0.0


def test_scores_do_not_modify_own_hand():
    # 計算は手牌を変えない（捨てた後の手は一時的な値として作る）
    legal = _legal_for(HAND)
    view = _view_with_hand(HAND, legal)
    before = tuple(view.own_hand)
    CountComponent().scores(view)
    assert tuple(view.own_hand) == before


def test_count_component_registry_entry():
    # 部品の名前は count で、拡張の登録に入る。既定の COMPONENTS には入らない
    assert CountComponent.name == "count"
    assert EXTENDED_COMPONENTS["count"].name == "count"
    assert "count" not in COMPONENTS
    assert action_key(_discard("1m")) == f"discard:{kind_of_name('1m')}"
