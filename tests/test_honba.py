"""本場の支払い（半荘の進行の段階 2）のテスト。本場が0のときは従来と同じ結果になることも確かめる。"""

from mahjong.scoring import Score
from mahjong.settlement import settle

START = (25000, 25000, 25000, 25000)
NO_RIICHI = (False, False, False, False)
EMPTY = [0] * 34


# JSON-like comment
# {
#   "責務": { "score": "テスト用の点数を作る" },
#   "引数": { "total": "受け取る合計", "payments": "支払いの内訳" },
#   "戻り値": { "score": "点数" }
# }
def score(total, payments):
    return Score(han=1, fu=30, yaku=(), base=0, limit="", payments=payments, total=total)


# JSON-like comment
# {
#   "責務": { "test_ron_without_honba_is_unchanged": "本場0のロンは従来どおり和了点だけを払う" },
#   "処理": ["子（1番）が2番からロンする", "本場0で精算し、従来の結果と同じになることを確かめる"]
# }
def test_ron_without_honba_is_unchanged():
    s = score(2000, (("ron", 2000),))
    result = settle(("ron", (1,), 2), [EMPTY] * 4, NO_RIICHI, {1: s}, START, 0, honba=0)
    assert result.points == (25000, 27000, 23000, 25000)


# JSON-like comment
# {
#   "責務": { "test_ron_honba_is_paid_by_discarder": "ロンの本場は放銃者が300点 × 本場を払う" },
#   "処理": ["本場2で、1番が2番からロンする", "放銃者は600点余分に払い、和了者が受け取る"]
# }
def test_ron_honba_is_paid_by_discarder():
    s = score(2000, (("ron", 2000),))
    result = settle(("ron", (1,), 2), [EMPTY] * 4, NO_RIICHI, {1: s}, START, 0, honba=2)
    assert result.points == (25000, 27600, 22400, 25000)
    assert sum(result.points) == sum(START)


# JSON-like comment
# {
#   "責務": { "test_double_ron_honba_per_winner": "2家のロンでは、和了者ごとに本場を受け取る" },
#   "処理": ["本場1で、1番と3番が2番からロンする", "2番は、和了者ごとに300点（本場1本分）ずつ余分に払う"]
# }
def test_double_ron_honba_per_winner():
    s1 = score(1000, (("ron", 1000),))
    s3 = score(1000, (("ron", 1000),))
    result = settle(("ron", (1, 3), 2), [EMPTY] * 4, NO_RIICHI, {1: s1, 3: s3}, START, 0, honba=1)
    assert result.points == (25000, 26300, 22400, 26300)
    assert sum(result.points) == sum(START)


# JSON-like comment
# {
#   "責務": { "test_tsumo_honba_paid_by_each_payer": "ツモの本場は各家が100点 × 本場を払う" },
#   "処理": ["本場2で、子（1番）がツモする", "親と他の子は、それぞれ200点（100点 × 本場2）余分に払う"]
# }
def test_tsumo_honba_paid_by_each_payer():
    s = score(5200, (("dealer", 2600), ("child", 1300)))
    result = settle(("tsumo", 1), [EMPTY] * 4, NO_RIICHI, {1: s}, START, 0, honba=2)
    assert result.points == (22200, 30800, 23500, 23500)
    assert sum(result.points) == sum(START)


# JSON-like comment
# {
#   "責務": { "test_tsumo_by_dealer_uses_dealer_argument": "親が指定されたとき、親のツモは子の支払いになる" },
#   "処理": ["親1が、本場1でツモする", "他の3家は、それぞれ子の額と本場100点を払う"]
# }
def test_tsumo_by_dealer_uses_dealer_argument():
    s = score(6000, (("child", 2000),))
    result = settle(("tsumo", 1), [EMPTY] * 4, NO_RIICHI, {1: s}, START, 0, dealer=1, honba=1)
    assert result.points == (22900, 31300, 22900, 22900)
    assert sum(result.points) == sum(START)


# JSON-like comment
# {
#   "責務": { "test_ryukyoku_has_no_honba_payment": "流局では本場の支払いをしない" },
#   "処理": ["本場3で流局する", "持ち点は変わらない（聴牌者が無いので聴牌料も無い）"]
# }
def test_ryukyoku_has_no_honba_payment():
    result = settle(("ryukyoku",), [EMPTY] * 4, NO_RIICHI, {}, START, 0, honba=3)
    assert result.points == START
