"""公開枚数（鳴かれた捨て牌の扱い）のテスト。

設計: docs/features/game-engine.md の「公開枚数（鳴かれた捨て牌の扱い）」。
鳴かれた捨て牌は、捨て牌の履歴（discards）に残したまま taken で区別し、公開枚数では副露の牌だけで数える。
期待値は、手牌・副露・捨て牌の枚数を数えた結果から直接導いた。
"""

from __future__ import annotations

from dataclasses import replace

from mahjong import reference
from mahjong.fast import FastRound
from mahjong.hand import choose_open_discard
from mahjong.open_hand import MELD_PON
from mahjong.reference import discard, start_round
from mahjong.state_view import _visible_counts
from mahjong.tiles import KIND_COUNT

# 1m（種類 0）を捨てて、他家がポンする。捨て牌は 1m 1枚
CALLED_KIND = 0
# 1m を含む13枚（1m は1枚）。捨てて、ポンされる側
DISCARDER_HAND = (0, 2, 4, 6, 8, 9, 11, 13, 15, 17, 18, 20, 22)
# 1m を2枚含む13枚。捨てた1m と合わせてポンする
CALLER_HAND = (0, 0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12)
# 1m を含まない13枚（公開枚数の確認用）
PLAIN_HAND = (1, 2, 4, 6, 8, 9, 11, 13, 15, 17, 18, 20, 22)


def _base_state(hands):
    """
    JSON-like comment
    {
      "責務": { "_base_state": "公開枚数のテスト用に、捨て牌と副露のない局の状態を作る" },
      "引数": { "hands": "家ごとの手牌（昇順の種類の列）" },
      "戻り値": { "state": "手番が0番の家の局の状態" }
    }
    """
    state = start_round(0)
    return replace(
        state,
        hands=tuple(hands),
        discards=((), (), (), ()),
        melds=((), (), (), ()),
        reds=(frozenset(),) * 4,
        discard_red=((),) * 4,
        taken=((),) * 4,
        calls=0,
        turn=0,
    )


def _decide(state, seat, discarder):
    """
    JSON-like comment
    {
      "責務": { "_decide": "テスト用の判断。1家目が1mをポンし、ポンした家が打牌し、他は見送る" },
      "引数": {
        "state": "局の状態",
        "seat": "判断する家",
        "discarder": "捨てた家（打牌の判断なら None）"
      },
      "戻り値": { "action": "判断関数の答え（行動の辞書）" }
    }
    """
    if discarder is None:
        # 打牌の判断は、手牌の最後の牌を捨てる
        return {"type": "discard", "kind": state.hands[seat][-1], "riichi": False}
    if seat == 1 and discarder == 0:
        return {"type": "call", "meld": MELD_PON, "kind": CALLED_KIND}
    return {"type": "pass"}


def _called_state():
    """
    JSON-like comment
    {
      "責務": { "_called_state": "0番の家が1mを捨て、1番の家がポンした後の局の状態を作る" },
      "戻り値": { "state": "ポンの後の局の状態（1番の家の手番から打牌した後）" }
    }
    """
    state = _base_state((DISCARDER_HAND, CALLER_HAND, PLAIN_HAND, PLAIN_HAND))
    state = discard(state, CALLED_KIND)
    after, event = reference._resolve(state, 0, CALLED_KIND, _decide)
    assert event == "call"
    return after


def test_called_discard_is_marked_taken_and_history_kept() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_called_discard_is_marked_taken_and_history_kept": "鳴かれた捨て牌は taken が真になり、捨て牌の履歴の長さは変わらないことを確かめる" }
    }
    """
    state = _called_state()
    # 0番の家の捨て牌は1枚のまま。その1枚は鳴かれた
    assert len(state.discards[0]) == 1
    assert state.taken[0] == (True,)
    assert state.discards[0] == (CALLED_KIND,)
    # 1番の家が打牌した牌は、まだ鳴かれていない
    assert len(state.discards[1]) == 1
    assert state.taken[1] == (False,)


def test_called_tile_counts_as_meld_only() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_called_tile_counts_as_meld_only": "鳴かれた1mは副露の3枚だけで数え、捨て牌の分と合わせて二重にならないことを確かめる" }
    }
    """
    state = _called_state()
    # 2番の家から見ると、1m は副露の3枚（手牌には無い、捨て牌は鳴かれたので数えない）
    visible = _visible_counts(state, 2, [])
    assert visible[CALLED_KIND] == 3
    assert visible[CALLED_KIND] <= 4
    # 1番の家から見ると、手牌に1mは無く、副露の3枚だけ
    assert _visible_counts(state, 1, [])[CALLED_KIND] == 3


def test_discard_only_round_counts_are_unchanged() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_discard_only_round_counts_are_unchanged": "鳴きがない局では、公開枚数が手牌と捨て牌の枚数の和と一致することを確かめる" }
    }
    """
    state = _base_state((DISCARDER_HAND, CALLER_HAND, PLAIN_HAND, PLAIN_HAND))
    # 鳴きなしで、家が順に1枚ずつ捨てる（手番は家の順）
    for turn in range(4):
        state = replace(state, turn=turn)
        state = discard(state, state.hands[turn][-1])
    # 全ての捨て牌は鳴かれていない
    assert state.taken == ((False,), (False,), (False,), (False,))
    for seat in range(4):
        expected = [0] * KIND_COUNT
        for kind in state.hands[seat]:
            expected[kind] += 1
        for other in range(4):
            for kind in state.discards[other]:
                expected[kind] += 1
        assert _visible_counts(state, seat, []) == expected


def _to_counts(hand):
    """
    JSON-like comment
    {
      "責務": { "_to_counts": "手牌の種類の列を、種類ごとの枚数の列に変換する" },
      "引数": { "hand": "牌の種類の列" },
      "戻り値": { "counts": "牌の種類ごとの枚数（長さ34）" }
    }
    """
    counts = [0] * KIND_COUNT
    for kind in hand:
        counts[kind] += 1
    return counts


def _fast_called_round():
    """
    JSON-like comment
    {
      "責務": { "_fast_called_round": "対戦経路（FastRound）で、0番の家が1mを捨て、1番の家がポンした後の局を作る" },
      "処理": [
        "参照経路と同じ手牌の枚数を入れ、0番の家が1mを捨てる",
        "_resolve で鳴きを調べる（副露の判断は対戦経路の既定の方針）"
      ],
      "戻り値": { "round": "ポンの後の対戦経路の局（副露・捨て牌・鳴かれた印を含む）", "event": "_resolve の結果" }
    }
    """
    round_ = FastRound(0)
    hands = (DISCARDER_HAND, CALLER_HAND, PLAIN_HAND, PLAIN_HAND)
    round_.counts = [_to_counts(hand) for hand in hands]
    round_.reds = [frozenset() for _ in range(4)]
    round_.turn = 0
    round_._discard_tile(0, CALLED_KIND)
    event = round_._resolve(0, CALLED_KIND)
    return round_, event


def _to_reference_state(round_):
    """
    JSON-like comment
    {
      "責務": { "_to_reference_state": "対戦経路の局を、公開枚数の計算に使う参照経路の形（RoundState）へ写す" },
      "引数": { "round_": "対戦経路の局" },
      "戻り値": { "state": "手牌・副露・捨て牌・鳴かれた印を写した参照経路の局の状態" }
    }
    """
    return replace(
        start_round(0),
        hands=round_.hands(),
        melds=tuple(tuple(meld) for meld in round_.melds),
        discards=tuple(tuple(discards) for discards in round_.discards),
        discard_red=tuple(tuple(red) for red in round_.discard_red),
        taken=tuple(tuple(taken) for taken in round_.taken),
    )


def _decide_like_fast(state, seat, discarder):
    """
    JSON-like comment
    {
      "責務": { "_decide_like_fast": "対戦経路と同じ打牌の方針（副露後の打牌は choose_open_discard）で、参照経路の判断を返す" },
      "引数": {
        "state": "局の状態",
        "seat": "判断する家",
        "discarder": "捨てた家（打牌の判断なら None）"
      },
      "戻り値": { "action": "判断関数の答え（行動の辞書）" }
    }
    """
    if discarder is None:
        return {"type": "discard", "kind": choose_open_discard(_to_counts(state.hands[seat])), "riichi": False}
    return _decide(state, seat, discarder)


def _reference_called_state():
    """
    JSON-like comment
    {
      "責務": { "_reference_called_state": "参照経路で、0番の家が1mを捨て、1番の家がポンした後の局を作る（打牌の方針は対戦経路と同じ）" },
      "戻り値": { "state": "ポンの後の参照経路の局の状態" }
    }
    """
    state = _base_state((DISCARDER_HAND, CALLER_HAND, PLAIN_HAND, PLAIN_HAND))
    state = discard(state, CALLED_KIND)
    after, event = reference._resolve(state, 0, CALLED_KIND, _decide_like_fast)
    assert event == "call"
    return after


def test_fast_path_matches_reference_on_call() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_fast_path_matches_reference_on_call": "同じ鳴きの流れを参照経路と対戦経路で行い、taken と公開枚数が一致することを確かめる" }
    }
    """
    ref = _reference_called_state()
    fast, event = _fast_called_round()
    assert event == "call"
    fast_state = _to_reference_state(fast)
    # 鳴かれた印（taken）は両経路で一致し、鳴かれた捨て牌は真になる
    assert fast_state.taken == ref.taken
    assert fast.taken[0] == [True]
    assert fast.taken[1] == [False]
    # 公開枚数は全ての家の視点で一致する
    for seat in range(4):
        assert _visible_counts(fast_state, seat, []) == _visible_counts(ref, seat, [])
