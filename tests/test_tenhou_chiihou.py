"""天和・地和のテスト（役満の採点と、最初の自摸の条件）。

期待値は、天和（親の配牌直後の自摸の和了）と地和（子の第一自摸で、親の第一打の後の和了）が
役満であること、役満の点数（親のツモは 16000 の3人分、子のツモは親 16000 と子 8000 の2人分）から導いた。
"""

from __future__ import annotations

from mahjong.scoring import first_draw_flags, ron_context, score_hand, tsumo_context

# 123m 456m 789m 234p と 1p の対子（14枚）。4p（種類 12）で和了する
WIN_COUNTS = [1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 1, 1, 1] + [0] * 21
WIN_KIND = 12
# 1m 3m 5m 7m 9m、1p 3p 5p 7p 9p、1s 3s 5s 7s（対子が無いので和了の形ではない）
NOT_WIN = [1 if kind in (0, 2, 4, 6, 8, 9, 11, 13, 15, 17, 18, 20, 22, 24) else 0 for kind in range(34)]


def test_tenhou_is_a_yakuman_worth_48000_when_the_dealer_wins_by_self_draw() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_tenhou_is_a_yakuman_worth_48000_when_the_dealer_wins_by_self_draw": "親の天和（自摸）が役満で、支払いの合計が48000点になることを確かめる" }
    }
    """
    score = score_hand(WIN_COUNTS, WIN_KIND, tsumo_context(0, tenhou=True))
    assert score is not None
    assert [name for name, _ in score.yaku] == ["天和"]
    assert score.limit == "役満"
    assert score.total == 48000


def test_chiihou_is_a_yakuman_worth_32000_when_a_child_wins_by_self_draw() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_chiihou_is_a_yakuman_worth_32000_when_a_child_wins_by_self_draw": "子の地和（自摸）が役満で、支払いの合計が32000点になることを確かめる" }
    }
    """
    score = score_hand(WIN_COUNTS, WIN_KIND, tsumo_context(1, chiihou=True))
    assert score is not None
    assert [name for name, _ in score.yaku] == ["地和"]
    assert score.total == 32000


def test_tenhou_needs_a_complete_hand() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_tenhou_needs_a_complete_hand": "和了の形でない手牌では、天和が成立しないことを確かめる" }
    }
    """
    assert score_hand(NOT_WIN, 0, tsumo_context(0, tenhou=True)) is None


def test_ron_context_has_no_first_draw_yakuman() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_ron_context_has_no_first_draw_yakuman": "ロンの文脈では天和・地和の既定が偽で、通常の役になることを確かめる" }
    }
    """
    ctx = ron_context(0)
    assert ctx.tenhou is False and ctx.chiihou is False


def test_first_draw_flags_follow_the_round_start() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_first_draw_flags_follow_the_round_start": "局の始めの自摸の条件（天和、地和、鳴きで不成立）を確かめる" }
    }
    """
    empty = ((), (), (), ())
    assert first_draw_flags(0, empty, 0) == (True, False)
    assert first_draw_flags(0, empty, 1) == (False, False)
    one_discard = ((7,), (), (), ())
    assert first_draw_flags(1, one_discard, 0) == (False, True)
    # 西家（子）の第一自摸も地和になる（親と南家の打牌の後）
    assert first_draw_flags(2, ((7,), (9,), (), ()), 0) == (False, True)
    # 子がすでに打牌していれば、その後の自摸は地和にならない
    assert first_draw_flags(2, ((7,), (9,), (3,), ()), 0) == (False, False)
    assert first_draw_flags(1, one_discard, 1) == (False, False)
