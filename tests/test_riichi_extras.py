"""立直の一発とダブル立直のテスト（採点、状態の追跡、局の不変条件）。

期待値は、採用ルール（一発とダブル立直は採用ルールで「あり」）と、
一発は立直後、鳴き（加槓・暗槓を含む）の無いまでの最初の自摸・ロン、
ダブル立直は第一打の立直で、局の始めから鳴きが無いこと、から導いた。
"""

from __future__ import annotations

from dataclasses import replace

from mahjong.reference import discard, play_turn, start_round
from mahjong.rules import RuleSet
from mahjong.scoring import ron_context, score_hand

# 123m 456m 789m 234p と 1p の対子（14枚）。4p（種類 12）で和了する
WIN_COUNTS = [1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 1, 1, 1] + [0] * 21
WIN_KIND = 12
# 種類の番号: 1m=0、1p=9、2p=10、3p=11、4p=12
HAND_KINDS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11, 12]


def _yaku_names(score) -> list[str]:
    """
    JSON-like comment
    {
      "責務": { "_yaku_names": "和了の結果から役の名前だけを取り出す" },
      "引数": { "score": "和了の結果" },
      "戻り値": { "names": "役の名前の列" }
    }
    """
    return [name for name, _ in score.yaku]


def test_ippatsu_adds_one_han_to_riichi() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_ippatsu_adds_one_han_to_riichi": "立直の一発が、立直の1翻に1翻を加えることを確かめる" }
    }
    """
    base = score_hand(WIN_COUNTS, WIN_KIND, ron_context(1, riichi=True))
    with_ippatsu = score_hand(WIN_COUNTS, WIN_KIND, ron_context(1, riichi=True, ippatsu=True))
    assert base is not None and with_ippatsu is not None
    assert "一発" in _yaku_names(with_ippatsu)
    assert with_ippatsu.han == base.han + 1


def test_ippatsu_without_riichi_is_not_a_yaku() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_ippatsu_without_riichi_is_not_a_yaku": "立直を伴わない一発は役にならないことを確かめる" }
    }
    """
    odd = score_hand(WIN_COUNTS, WIN_KIND, ron_context(1, ippatsu=True))
    assert odd is None or "一発" not in _yaku_names(odd)


def test_double_riichi_replaces_riichi_with_two_han() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_double_riichi_replaces_riichi_with_two_han": "ダブル立直は立直の代わりに両立直（2翻）になり、立直と重ならないことを確かめる" }
    }
    """
    riichi = score_hand(WIN_COUNTS, WIN_KIND, ron_context(1, riichi=True))
    double = score_hand(WIN_COUNTS, WIN_KIND, ron_context(1, riichi=True, double_riichi=True))
    assert riichi is not None and double is not None
    names = _yaku_names(double)
    assert "両立直" in names and "立直" not in names
    assert double.han == riichi.han + 1


def test_discard_with_riichi_on_the_first_turn_is_double_riichi_and_ippatsu() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_discard_with_riichi_on_the_first_turn_is_double_riichi_and_ippatsu": "第一打の立直で、一発とダブル立直が付くことを確かめる" }
    }
    """
    state = _fresh_state()
    after = discard(state, 12, declare_riichi=True)
    assert after.riichi[0] and after.ippatsu[0] and after.double_riichi[0]


def test_a_later_riichi_is_ippatsu_but_not_double() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_a_later_riichi_is_ippatsu_but_not_double": "第二打以降の立直は一発だけになることを確かめる" }
    }
    """
    state = replace(_fresh_state(), discards=((1,), (), (), ()))
    after = discard(state, 12, declare_riichi=True)
    assert after.ippatsu[0] and not after.double_riichi[0]


def test_a_call_earlier_in_the_round_blocks_double_riichi() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_a_call_earlier_in_the_round_blocks_double_riichi": "局の途中で鳴きがあると、ダブル立直にならないことを確かめる" }
    }
    """
    state = replace(_fresh_state(), calls=1)
    after = discard(state, 12, declare_riichi=True)
    assert after.ippatsu[0] and not after.double_riichi[0]


def test_next_discard_without_riichi_ends_ippatsu() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_next_discard_without_riichi_ends_ippatsu": "立直の後の自分の次の打牌で、一発が消えることを確かめる" }
    }
    """
    state = discard(_fresh_state(), 12, declare_riichi=True)
    # 自分の次の手番に戻し、立直をせずに打牌する
    after = discard(replace(state, turn=0), 0)
    assert not after.ippatsu[0]


def test_ippatsu_is_off_when_the_rule_is_off() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_ippatsu_is_off_when_the_rule_is_off": "規則で一発を認めないとき、一発が付かないことを確かめる" }
    }
    """
    rules = RuleSet(ippatsu=False, double_riichi=False)
    state = replace(_fresh_state(), rules=rules)
    after = discard(state, 12, declare_riichi=True)
    assert after.riichi[0] and not after.ippatsu[0] and not after.double_riichi[0]


def test_random_rounds_keep_the_riichi_flags_consistent() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_random_rounds_keep_the_riichi_flags_consistent": "乱数の局を回しても、一発とダブル立直が立直の無い家に付かないことを確かめる" },
      "処理": ["30局を、局が終わるまで進める", "各手番の後で、一発とダブル立直が立直を伴うことを確かめる"]
    }
    """
    for seed in range(30):
        state = start_round(seed)
        for _ in range(400):
            if state.result is not None:
                break
            state, _event = play_turn(state)
            for seat in range(4):
                if state.ippatsu[seat] or state.double_riichi[seat]:
                    assert state.riichi[seat]


def _fresh_state():
    """
    JSON-like comment
    {
      "責務": { "_fresh_state": "テスト用に、東家の手牌を決めた局の状態を作る" },
      "戻り値": { "state": "手牌と捨て牌と赤牌を整えた局の状態" }
    }
    """
    state = start_round(0)
    return replace(
        state,
        hands=(tuple(HAND_KINDS), state.hands[1], state.hands[2], state.hands[3]),
        turn=0,
        discards=((), (), (), ()),
        reds=(frozenset(),) * 4,
        discard_red=((),) * 4,
    )
