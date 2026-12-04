"""局の精算（点棒の移動）のテスト。"""

from mahjong.scoring import Score
from mahjong.settlement import settle
from mahjong.tiles import kind_of_name

START = (25000, 25000, 25000, 25000)
NO_RIICHI = (False, False, False, False)
EMPTY = [0] * 34
# 234m 234m 56p 678s 55s（13枚）。待ちは4pと7p（聴牌）
TENPAI = [0] * 34
for name in ["2m", "2m", "3m", "3m", "4m", "4m", "5p", "6p", "6s", "7s", "8s", "5s", "5s"]:
    TENPAI[kind_of_name(name)] += 1


def score(total, payments):
    # JSON-like comment
    # {
    #   "責務": { "score": "テスト用の点数を作る" },
    #   "引数": { "total": "受け取る合計", "payments": "支払いの内訳" },
    #   "戻り値": { "score": "点数" }
    # }
    return Score(han=1, fu=30, yaku=(), base=0, limit="", payments=payments, total=total)


def test_tsumo_by_child_is_paid_by_dealer_and_others():
    # 子（1番）が4翻20符を子ツモ: 親は2600、他の子は1300ずつ
    s = score(5200, (("dealer", 2600), ("child", 1300)))
    result = settle(("tsumo", 1), [EMPTY] * 4, NO_RIICHI, {1: s}, START, 0)
    assert result.points == (22400, 30200, 23700, 23700)
    assert sum(result.points) == sum(START)
    assert result.pot == 0


def test_ron_moves_points_from_discarder_and_takes_the_riichi_pot():
    # 0番が立直をして、2番の捨て牌でロン（7700点）。0番の立直棒1000点は0番が受け取る
    s = score(7700, (("ron", 7700),))
    result = settle(("ron", (0,), 2), [EMPTY] * 4, (True, False, False, False), {0: s}, START, 0)
    assert result.points == (32700, 25000, 17300, 25000)
    assert result.pot == 0
    assert result.winners == (0,)


def test_double_ron_gives_the_pot_to_the_first_winner():
    # 1番と3番が2番の捨て牌でロン。供託（立直棒1000点）は1番が受け取る
    s1 = score(2000, (("ron", 2000),))
    s3 = score(3900, (("ron", 3900),))
    result = settle(("ron", (1, 3), 2), [EMPTY] * 4, (False, True, False, False), {1: s1, 3: s3}, START, 0)
    # 1番は立直棒1000点を出し、2000点と供託1000点を受け取る（25000 - 1000 + 2000 + 1000）
    assert result.points == (25000, 25000 - 1000 + 2000 + 1000, 25000 - 2000 - 3900, 25000 + 3900)
    assert sum(result.points) + result.pot == sum(START)


def test_ryukyoku_one_tenpai_receives_three_thousand():
    # 流局で0番だけ聴牌: 0番は3000点を受け取り、他の3家が1000点ずつ支払う
    hands = [TENPAI, EMPTY, EMPTY, EMPTY]
    result = settle(("ryukyoku",), hands, NO_RIICHI, {}, START, 0)
    assert result.points == (28000, 24000, 24000, 24000)
    assert result.winners == ()


def test_ryukyoku_keeps_the_pot_for_the_next_round():
    # 流局では供託を次の局へ持ち越す
    result = settle(("ryukyoku",), [EMPTY] * 4, (True, False, False, False), {}, START, 0)
    assert result.pot == 1000
    assert result.points == (24000, 25000, 25000, 25000)
