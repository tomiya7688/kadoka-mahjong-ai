"""役・符・点数の計算のテスト。既知の例（翻・符と点数の組）で確かめる。"""

from mahjong.scoring import Context, score_hand
from mahjong.tiles import kind_of_name


def counts_from(names: list[str]) -> list[int]:
    # JSON-like comment
    # {
    #   "責務": { "counts_from": "牌の名前の列を、枚数の列（長さ34）に変換するテスト用の補助関数" },
    #   "引数": { "names": "牌の名前（例: 1m）の列" },
    #   "戻り値": { "counts": "牌の種類ごとの枚数（長さ34）" }
    # }
    counts = [0] * 34
    for name in names:
        counts[kind_of_name(name)] += 1
    return counts


# 234m 234m 567p 678s 55s。7p でロン和了すると、断么九・平和・一盃口の3翻30符
HAND_PINFU_IIPEIKOU = ["2m", "3m", "4m", "2m", "3m", "4m", "5p", "6p", "7p", "6s", "7s", "8s", "5s", "5s"]
# 234m 456p 678s 567m 55p。4m でツモ和了すると、立直・門前清自摸和・断么九・平和の4翻20符
HAND_TSUMO_PINFU = ["2m", "3m", "4m", "4p", "5p", "6p", "6s", "7s", "8s", "5m", "6m", "7m", "5p", "5p"]


def test_ron_pinfu_iipeikou_dealer_and_non_dealer():
    counts = counts_from(HAND_PINFU_IIPEIKOU)
    win = kind_of_name("7p")
    # 子のロン: 3翻30符は3900点
    child = score_hand(counts, win, Context())
    assert child is not None
    assert (child.han, child.fu, child.base) == (3, 30, 960)
    assert child.total == 3900
    # 親のロン: 3翻30符は5800点
    dealer = score_hand(counts, win, Context(dealer=True))
    assert dealer.total == 5800
    assert {name for name, _ in child.yaku} == {"断么九", "平和", "一盃口"}


def test_tsumo_mangan_with_riichi():
    # 立直・ツモ・断么九・平和・一盃口で5翻は満貫。子のツモは親4000・子2000
    counts = counts_from(HAND_PINFU_IIPEIKOU)
    score = score_hand(counts, kind_of_name("7p"), Context(riichi=True, tsumo=True))
    assert score.han == 5
    assert score.limit == "満貫"
    assert score.base == 2000
    assert score.payments == (("dealer", 4000), ("child", 2000))
    assert score.total == 8000


def test_tsumo_pinfu_twenty_fu_four_han():
    # 4翻20符の子ツモは1300・2600。親ツモは各2600
    counts = counts_from(HAND_TSUMO_PINFU)
    win = kind_of_name("4m")
    child = score_hand(counts, win, Context(riichi=True, tsumo=True))
    assert (child.han, child.fu) == (4, 20)
    assert child.payments == (("dealer", 2600), ("child", 1300))
    assert child.total == 5200
    dealer = score_hand(counts, win, Context(riichi=True, tsumo=True, dealer=True))
    assert dealer.payments == (("child", 2600),)
    assert dealer.total == 7800


def test_chiitoitsu_three_han_twenty_five_fu():
    # 2m4m6m8m 2p4p6p の七対子に断么九。3翻25符の子ロンは3200点
    names = ["2m", "2m", "4m", "4m", "6m", "6m", "8m", "8m", "2p", "2p", "4p", "4p", "6p", "6p"]
    score = score_hand(counts_from(names), kind_of_name("6p"), Context())
    assert (score.han, score.fu) == (3, 25)
    assert score.total == 3200
    assert score.total == score.payments[0][1]


def test_yakuhai_haku_tsumo_is_thirty_fu_two_han():
    # 白白白 と 234m 456p 678s 55s、白でツモ。役牌と門前清自摸和で2翻30符の子ツモは500・1000
    names = ["5z", "5z", "5z", "2m", "3m", "4m", "4p", "5p", "6p", "6s", "7s", "8s", "5s", "5s"]
    counts = counts_from(names)
    score = score_hand(counts, kind_of_name("5z"), Context(tsumo=True))
    assert (score.han, score.fu) == (2, 30)
    assert score.payments == (("dealer", 1000), ("child", 500))


def test_no_yaku_returns_none():
    # 役がない（役牌でもなく、断么九でもない）形は和了にならない
    names = ["1m", "1m", "1m", "9m", "9m", "9m", "1p", "2p", "3p", "7s", "8s", "9s", "1z", "1z"]
    assert score_hand(counts_from(names), kind_of_name("1z"), Context()) is None


def test_dora_adds_han_to_reach_mangan():
    # 立直・断么九・平和・一盃口の4翻に、ドラ1枚を足して5翻。子のロンは満貫の8000点
    score = score_hand(counts_from(HAND_PINFU_IIPEIKOU), kind_of_name("7p"), Context(riichi=True, dora=1))
    assert score.han == 5
    assert score.limit == "満貫"
    assert score.total == 8000
