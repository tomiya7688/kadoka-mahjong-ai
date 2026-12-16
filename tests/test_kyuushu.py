"""九種九牌の宣言のテスト（第一ツモの直後だけ、么九牌が9種類以上あるときに流局として宣言できる）。"""

from dataclasses import replace

import pytest

from mahjong.fast import FastRound
from mahjong.interface import ACTION_KYUUSHU, ACTION_TYPES, legal_actions
from mahjong.kyuushu import can_declare_kyuushu
from mahjong.open_hand import MELD_PON
from mahjong.reference import play_turn, start_round
from mahjong.tiles import kind_of_name

# 九種九牌の検証に使うシード（固定にして再現できるようにする）
SEEDS = (1, 2, 3, 5, 8)
# 么九牌（1m 9m 1p 9p 1s 9s と字牌）の9種類を含む、第一ツモ後の14枚の手牌
NINE_KINDS = ["1m", "9m", "1p", "9p", "1s", "9s", "1z", "2z", "3z", "4z", "5z", "6z", "7z", "1m"]
# 么九牌が8種類だけの、14枚の手牌（残りは么九牌でない数牌）
EIGHT_KINDS = ["1m", "9m", "1p", "9p", "1s", "9s", "1z", "2z", "4m", "5m", "6m", "4p", "5p", "6p"]


def counts_of(names):
    # JSON-like comment
    # {
    #   "責務": { "counts_of": "牌の名前の列から、種類ごとの枚数の列を作る" },
    #   "引数": { "names": "牌の名前の列（例: 1m、7z）" },
    #   "戻り値": { "counts": "枚数の列（長さ34）" }
    # }
    counts = [0] * 34
    for name in names:
        counts[kind_of_name(name)] += 1
    return counts


def kinds_of(names):
    # JSON-like comment
    # {
    #   "責務": { "kinds_of": "牌の名前の列を、牌の種類の昇順タプルにする（手牌の形式）" },
    #   "引数": { "names": "牌の名前の列" },
    #   "戻り値": { "kinds": "牌の種類の昇順タプル" }
    # }
    return tuple(sorted(kind_of_name(name) for name in names))


def with_hand(state, seat, names):
    # JSON-like comment
    # {
    #   "責務": { "with_hand": "指定の家の手牌を、指定の牌の名前の列に置き換えた局の状態を作る" },
    #   "引数": { "state": "局の状態", "seat": "手牌を置き換える家", "names": "牌の名前の列" },
    #   "戻り値": { "state": "手牌を置き換えた局の状態" }
    # }
    hands = list(state.hands)
    hands[seat] = kinds_of(names)
    return replace(state, hands=tuple(hands))


def drawn_state(seed, names):
    # JSON-like comment
    # {
    #   "責務": { "drawn_state": "第一ツモの直後（手番の家が14枚持ち、last_draw がある）の局の状態を作る" },
    #   "引数": { "seed": "局のシード", "names": "手番の家の14枚の牌の名前の列" },
    #   "戻り値": { "state": "第一ツモの直後の局の状態" }
    # }
    state = with_hand(start_round(seed), 0, names)
    return replace(state, last_draw=kind_of_name(names[-1]))


def test_nine_kinds_on_first_draw_make_kyuushu_legal():
    # 第一ツモで么九牌が9種類以上あると、合法手に九種九牌が入る
    for seed in SEEDS:
        state = drawn_state(seed, NINE_KINDS)
        assert {"type": ACTION_KYUUSHU} in legal_actions(state, 0)


def test_eight_kinds_do_not_make_kyuushu_legal():
    # 么九牌が8種類以下なら、合法手に九種九牌は入らない
    for seed in SEEDS:
        state = drawn_state(seed, EIGHT_KINDS)
        assert {"type": ACTION_KYUUSHU} not in legal_actions(state, 0)


def test_kyuushu_is_a_known_action_type():
    # 九種九牌は既知の行動の種類に入る（外部AIの返答の検査で受け入れる）
    assert ACTION_KYUUSHU == "kyuushu"
    assert ACTION_KYUUSHU in ACTION_TYPES


def test_declaring_kyuushu_on_the_reference_path_ends_the_round_as_ryukyoku():
    # 参照経路で宣言すると、局は流局になる（イベントは ryukyoku）
    for seed in SEEDS:
        state = with_hand(start_round(seed), 0, NINE_KINDS[:13])
        after, event = play_turn(state, lambda s, seat, discarder: {"type": ACTION_KYUUSHU})
        assert event == "ryukyoku"
        assert after.result == ("ryukyoku",)


def test_not_declaring_kyuushu_discards_as_usual():
    # 宣言しない（打牌を返す）なら、流局にならず打牌する
    state = with_hand(start_round(SEEDS[0]), 0, NINE_KINDS[:13])
    kind = state.hands[0][0]
    after, event = play_turn(state, lambda s, seat, discarder: {"type": "discard", "kind": kind, "riichi": False})
    assert event != "ryukyoku"
    assert after.discards[0] == (kind,)


def test_kyuushu_is_not_allowed_after_the_first_discard_or_a_call_or_a_meld():
    # 第一ツモでなくなった（捨て牌がある、鳴きがある、副露がある、最初の周回でない）と、九種九牌は入らない
    seed = SEEDS[0]
    base = drawn_state(seed, NINE_KINDS)
    # 自分の捨て牌がある
    with_discard = replace(base, discards=((kind_of_name("2m"),), (), (), ()))
    assert {"type": ACTION_KYUUSHU} not in legal_actions(with_discard, 0)
    # 鳴きがあった（局の鳴きの数が1以上）
    with_calls = replace(base, calls=1)
    assert {"type": ACTION_KYUUSHU} not in legal_actions(with_calls, 0)
    # 他の家に副露がある
    melds = ((), ((MELD_PON, kind_of_name("5p")),), (), ())
    with_meld = replace(base, melds=melds)
    assert {"type": ACTION_KYUUSHU} not in legal_actions(with_meld, 0)
    # 局の全捨て牌が家の数以上（自分の捨て牌は無いが、最初の周回ではない）
    others = replace(base, discards=((), (kind_of_name("2m"),), (kind_of_name("3m"),), (kind_of_name("4m"), kind_of_name("5m"))))
    assert {"type": ACTION_KYUUSHU} not in legal_actions(others, 0)


def test_can_declare_kyuushu_matches_the_conditions():
    # 判定関数は、手牌の么九牌の種類と第一ツモの条件だけを見る
    nine = counts_of(NINE_KINDS)
    eight = counts_of(EIGHT_KINDS)
    empty = [(), (), (), ()]
    no_melds = ((), (), (), ())
    assert can_declare_kyuushu(nine, empty, 0, 0, no_melds)
    assert not can_declare_kyuushu(eight, empty, 0, 0, no_melds)
    assert not can_declare_kyuushu(nine, [(1,), (), (), ()], 0, 0, no_melds)
    assert not can_declare_kyuushu(nine, empty, 0, 1, no_melds)
    assert not can_declare_kyuushu(nine, empty, 0, 0, ((), (("p", 5),), (), ()))


@pytest.mark.parametrize("seed", SEEDS)
def test_reference_and_fast_paths_agree_on_kyuushu(seed):
    # 参照経路と高速経路で、宣言した時の結果（result と event）と手牌が一致する
    names = NINE_KINDS[:13]
    state = with_hand(start_round(seed), 0, names)
    after, event = play_turn(state, lambda s, seat, discarder: {"type": ACTION_KYUUSHU})

    fast = FastRound(seed)
    fast.counts[0] = counts_of(names)
    fast_event = fast.play_turn(declare_kyuushu=True)

    assert event == fast_event == "ryukyoku"
    assert after.result == fast.result == ("ryukyoku",)
    assert after.hands[0] == tuple(sorted(i for i, n in enumerate(fast.counts[0]) for _ in range(n)))


def test_fast_path_refuses_kyuushu_when_the_conditions_are_not_met():
    # 高速経路で、鳴きがあるのに宣言すると例外になる（状態は流局にならない）
    fast = FastRound(SEEDS[0])
    fast.counts[0] = counts_of(NINE_KINDS[:13])
    fast.calls = 1
    with pytest.raises(RuntimeError):
        fast.play_turn(declare_kyuushu=True)
    assert fast.result is None
