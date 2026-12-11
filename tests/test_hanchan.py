"""半荘の進行（段階 3）のテスト。"""

from dataclasses import replace

import pytest

from mahjong.hanchan import advance, round_wind, standings, start_hanchan
from mahjong.settlement import Settlement


# JSON-like comment
# {
#   "責務": { "st": "テスト用の精算結果を作る" },
#   "引数": { "points": "持ち点", "pot": "供託" },
#   "戻り値": { "settlement": "精算結果" }
# }
def st(points, pot=0):
    return Settlement(tuple(points), pot, ())


EVEN = (25000,) * 4


# JSON-like comment
# {
#   "責務": { "win": "テスト用に和了で進める" },
#   "引数": { "state": "状態", "dealer": "親の和了か", "points": "持ち点", "pot": "供託" },
#   "戻り値": { "state": "次の状態" }
# }
def win(state, dealer, points=EVEN, pot=0):
    return advance(state, settlement=st(points, pot), dealer_tenpai=False,
                   winner_is_dealer=dealer, draw=False)


# JSON-like comment
# {
#   "責務": { "draw": "テスト用に流局で進める" },
#   "引数": { "state": "状態", "tenpai": "親が聴牌か", "points": "持ち点", "pot": "供託" },
#   "戻り値": { "state": "次の状態" }
# }
def draw(state, tenpai, points=EVEN, pot=0):
    return advance(state, settlement=st(points, pot), dealer_tenpai=tenpai,
                   winner_is_dealer=None, draw=True)


# JSON-like comment
# {
#   "責務": { "test_start": "開始状態を確かめる" }
# }
def test_start():
    s = start_hanchan()
    assert (s.dealer, s.round_index, s.honba, s.pot) == (0, 0, 0, 0)
    assert s.points == EVEN and not s.finished and not s.extension_used
    assert round_wind(0) == 0 and round_wind(4) == 1 and round_wind(8) == 2
    with pytest.raises(ValueError):
        start_hanchan("bad")


# JSON-like comment
# {
#   "責務": { "test_dealer_win_and_child_win": "親の和了は連荘、子の和了は親が移る" }
# }
def test_dealer_win_and_child_win():
    s = win(start_hanchan(), True)
    assert (s.dealer, s.honba, s.round_index) == (0, 1, 0)
    s = win(s, False)
    assert (s.dealer, s.honba, s.round_index) == (1, 0, 1)


# JSON-like comment
# {
#   "責務": { "test_draw": "流局は、親の聴牌で連荘、不聴で移動。どちらも本場が増える" }
# }
def test_draw():
    s = draw(start_hanchan(), True)
    assert (s.dealer, s.honba, s.round_index) == (0, 1, 0)
    s = draw(s, False)
    assert (s.dealer, s.honba, s.round_index) == (1, 2, 1)


# JSON-like comment
# {
#   "責務": { "test_pot_carried": "流局の供託は次局へ持ち越す" }
# }
def test_pot_carried():
    s = draw(start_hanchan(), True, (24000, 25000, 25000, 25000), 1000)
    assert s.pot == 1000 and s.points[0] == 24000


# JSON-like comment
# {
#   "責務": { "test_no_end_before_last": "最後の局より前では終局しない" }
# }
@pytest.mark.parametrize("length,last", [("east", 3), ("south", 7)])
def test_no_end_before_last(length, last):
    s = replace(start_hanchan(length), round_index=last - 1, dealer=(last - 1) % 4)
    s = win(s, False, (40000, 20000, 20000, 20000))
    assert s.round_index == last and not s.finished


# JSON-like comment
# {
#   "責務": { "test_ends_when_dealer_top": "最後の局で親がトップかつ返し点以上なら終局" }
# }
@pytest.mark.parametrize("length,last", [("east", 3), ("south", 7)])
def test_ends_when_dealer_top(length, last):
    s = replace(start_hanchan(length), round_index=last, dealer=3)
    r = win(s, True, (20000, 20000, 20000, 40000))
    assert r.finished and not r.extension_used


# JSON-like comment
# {
#   "責務": { "test_extension": "親がトップでなければ延長局を行い、その後で終わる" }
# }
@pytest.mark.parametrize("length,last", [("east", 3), ("south", 7)])
def test_extension(length, last):
    s = replace(start_hanchan(length), round_index=last, dealer=3)
    r = win(s, True, (40000, 20000, 20000, 20000))
    assert not r.finished and r.extension_used
    assert (r.round_index, r.dealer, r.honba) == (last + 1, 3, 1)
    # 親がトップでも返し点未満なら延長
    r2 = win(s, False, (20000, 20000, 20000, 29000), 0)
    assert r2.extension_used and r2.round_index == last + 1 and r2.dealer == 0
    # 延長局の後はトップ判定を見ずに終局
    assert win(r, False, (40000, 20000, 20000, 20000)).finished


# JSON-like comment
# {
#   "責務": { "test_bust": "トビで即終了" }
# }
def test_bust():
    r = win(start_hanchan(), False, (50000, 30000, 25000, -5000))
    assert r.finished


# JSON-like comment
# {
#   "責務": { "test_standings": "順位、供託の加算、合計0、同点の順位" }
# }
def test_standings():
    s = replace(start_hanchan(), finished=True, dealer=0, pot=1000,
                points=(37000, 24000, 20000, 18000))
    rows = standings(s)
    assert rows[0][1:3] == (1, 38000)
    assert sum(r[3] for r in rows) == 0
    assert s.pot == 1000
    tie = replace(s, pot=0, points=(25000, 25000, 25000, 25000))
    assert [r[1] for r in standings(tie)] == [1, 2, 3, 4]
    assert sum(r[3] for r in standings(tie)) == 0
    with pytest.raises(ValueError):
        standings(start_hanchan())
