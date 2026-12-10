"""親と場風の指定（半荘の進行の段階 1）のテスト。既定の値では従来と同じになることも確かめる。"""

import pytest

from mahjong.fast import FastRound
from mahjong.nagashi import MANGAN_CHILD_PAYS, MANGAN_DEALER_PAYS, nagashi_payments
from mahjong.reference import play_turn, start_round
from mahjong.scoring import first_draw_flags, ron_context, tsumo_context
from mahjong.state_view import build_view

SEED = 12345
EMPTY_DISCARDS = ((), (), (), ())


# JSON-like comment
# {
#   "責務": { "test_default_start_is_dealer_zero_east": "既定の局は親0・東場で始まる" },
#   "処理": ["引数なしで局を作る", "親・手番・場風が既定値であることを確かめる"]
# }
def test_default_start_is_dealer_zero_east():
    state = start_round(SEED)
    assert (state.dealer, state.turn, state.round_wind) == (0, 0, 0)


# JSON-like comment
# {
#   "責務": { "test_dealer_sets_first_turn": "親を指定すると、その家から手番が始まる" },
#   "処理": ["親2で局を作る", "親と手番が2であることを確かめる"]
# }
def test_dealer_sets_first_turn():
    state = start_round(SEED, dealer=2, round_wind=1)
    assert (state.dealer, state.turn, state.round_wind) == (2, 2, 1)


# JSON-like comment
# {
#   "責務": { "test_invalid_dealer_rejected": "座席の範囲外の親は誤りにする" },
#   "処理": ["親4を指定する", "ValueError になることを確かめる"]
# }
def test_invalid_dealer_rejected():
    with pytest.raises(ValueError):
        start_round(SEED, dealer=4)


# JSON-like comment
# {
#   "責務": { "test_seat_wind_follows_dealer": "自風は親からの距離で決まる" },
#   "処理": ["親1のとき、座席2の自風は南（1）になる", "親の座席は親として扱われる"]
# }
def test_seat_wind_follows_dealer():
    ctx = tsumo_context(2, dealer=1, round_wind=1)
    assert ctx.seat_wind == 1
    assert ctx.dealer is False
    assert ctx.round_wind == 1
    dealer_ctx = ron_context(1, dealer=1)
    assert dealer_ctx.dealer is True
    assert dealer_ctx.seat_wind == 0


# JSON-like comment
# {
#   "責務": { "test_default_contexts_unchanged": "親を指定しない呼び出しは従来どおり" },
#   "処理": ["既定の引数で、座席1の自風が南になることを確かめる", "親ではないことを確かめる"]
# }
def test_default_contexts_unchanged():
    ctx = tsumo_context(1)
    assert ctx.seat_wind == 1
    assert ctx.dealer is False
    assert tsumo_context(0).dealer is True


# JSON-like comment
# {
#   "責務": { "test_first_draw_follows_dealer": "天和は親の配牌直後の自摸を指す" },
#   "処理": ["親1の手番で、捨て牌も鳴きも無ければ天和になることを確かめる"]
# }
def test_first_draw_follows_dealer():
    assert first_draw_flags(1, EMPTY_DISCARDS, 0, dealer=1) == (True, False)
    assert first_draw_flags(0, EMPTY_DISCARDS, 0) == (True, False)


# JSON-like comment
# {
#   "責務": { "test_nagashi_payments_follow_dealer": "流し満貫の支払いは親に基づいて決まる" },
#   "処理": ["親1の流し満貫では、全家が親の額を払う", "親以外の流し満貫では、親だけが親の額を払う"]
# }
def test_nagashi_payments_follow_dealer():
    dealer_payments = nagashi_payments(1, dealer=1)
    assert {amount for _, amount in dealer_payments} == {MANGAN_DEALER_PAYS}
    child_payments = dict(nagashi_payments(2, dealer=1))
    assert child_payments[1] == MANGAN_DEALER_PAYS
    assert child_payments[0] == MANGAN_CHILD_PAYS


# JSON-like comment
# {
#   "責務": { "test_view_follows_dealer": "状態ビューの親と自風は、局の親に基づく" },
#   "処理": ["親1の局で、座席1は親、座席2の自風は南になることを確かめる"]
# }
def test_view_follows_dealer():
    state = start_round(SEED, dealer=1)
    assert build_view(state, 1).dealer is True
    view = build_view(state, 2)
    assert view.dealer is False
    assert view.seat_wind == 1


# JSON-like comment
# {
#   "責務": { "test_fast_path_starts_at_dealer": "高速経路も、指定した親から手番が始まる" },
#   "処理": ["親3で高速経路の局を作り、手番が3であることを確かめる"]
# }
def test_fast_path_starts_at_dealer():
    fast = FastRound(SEED, dealer=3, round_wind=1)
    assert (fast.dealer, fast.turn, fast.round_wind) == (3, 3, 1)


# JSON-like comment
# {
#   "責務": { "_run_both": "親と場風を指定して、参照経路と対戦経路で1局を最後まで進める" },
#   "引数": { "seed": "局のシード", "dealer": "親の座席", "round_wind": "場風" },
#   "戻り値": { "pair": "(参照経路の結果と手牌, 対戦経路の結果と手牌)" }
# }
def _run_both(seed: int, dealer: int, round_wind: int):
    state = start_round(seed, dealer=dealer, round_wind=round_wind)
    ref_events = []
    while True:
        state, event = play_turn(state)
        if event in ("discard", "call"):
            ref_events.append((event, state.discards[(state.turn - 1) % 4][-1]))
        else:
            ref_events.append((event, -1))
            break
    fast = FastRound(seed, dealer=dealer, round_wind=round_wind)
    fast_events = []
    while True:
        event = fast.play_turn()
        if event in ("discard", "call"):
            fast_events.append((event, fast.discards[(fast.turn - 1) % 4][-1]))
        else:
            fast_events.append((event, -1))
            break
    return (ref_events, state.hands), (fast_events, fast.hands())


# JSON-like comment
# {
#   "責務": { "test_both_paths_agree_with_dealer": "親と場風を変えても、参照経路と対戦経路の結果が一致する" },
#   "処理": ["親0〜3と場風0・1の組で、シード0〜4の局を両方で進める", "手番ごとの結果と最終手牌が一致することを確かめる"]
# }
@pytest.mark.parametrize("dealer", range(4))
@pytest.mark.parametrize("round_wind", [0, 1])
def test_both_paths_agree_with_dealer(dealer: int, round_wind: int):
    for seed in range(5):
        ref, fast = _run_both(seed, dealer, round_wind)
        assert fast == ref
