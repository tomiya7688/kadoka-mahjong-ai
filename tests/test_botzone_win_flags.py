"""Botzone の和了の標記（絶張・槓）のテスト。

審判（judge/main.cpp）は、和了の判定に次の標記を付ける。
- 見えた枚数（shownTile）が3なら絶張（WIN_FLAG_4TH_TILE）。ロンは打牌を数える前の枚数、自摸は手牌の牌を数えない。
- 槓に関係する和了（抢槓・嶺上開花）なら WIN_FLAG_ABOUT_KONG。
番種計算は差し替えて、渡された標記だけを確かめる（番種の値は fan_calculator のテストで確かめる）。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from mahjong_app import botzone
from mahjong_app.botzone import _Table, decide_response
from mahjong_app.fan_tiles import WIN_FLAG_4TH_TILE, WIN_FLAG_ABOUT_KONG

# 七対子の門前13枚（W1 W1 W3 W3 W5 W5 W7 W7 W9 W9 T2 T2 T4）。和了牌は F1 を使う
SEVEN_PAIRS_13 = "W1 W1 W3 W3 W5 W5 W7 W7 W9 W9 T2 T2 T4"
# F1 を3枚と、残り10枚（嶺上の試験で使う。F1 を暗槓すると、残りの10枚が手牌になる）
KONG_HAND_13 = "F1 F1 F1 W1 W3 W5 W7 W9 T2 T2 T4 T5 T6"


# JSON-like comment
# {
#   "責務": { "_init": "座席を与える最初の要求（0行）を作る" },
#   "処理": [ "座席の番号を入れた0行を返す" ],
#   "引数": { "me": "自分の座席（0〜3）" },
#   "戻り値": { "request": "0 行の文字列" },
#   "副作用": {},
#   "補足": [ "圏風は東（0）に固定する" ]
# }
def _init(me: int = 0) -> str:
    return f"0 {me} 0"


# JSON-like comment
# {
#   "責務": { "_deal": "初期配牌の要求（1行）を作る" },
#   "処理": [ "花牌の数を0にした1行に、配牌の13枚を続けて返す" ],
#   "引数": { "cards": "自分の13枚（空白区切り）" },
#   "戻り値": { "request": "1 行の文字列" },
#   "副作用": {},
#   "補足": [ "花牌は無い前提で作る" ]
# }
def _deal(cards: str) -> str:
    return f"1 0 0 0 0 {cards}"


# JSON-like comment
# {
#   "責務": { "flags": "番種計算の呼び出しで渡された和了の標記を、呼び出しの順に記録する" },
#   "処理": [ "botzone.calculate_fan を、標記を記録して和了（100点）を返す偽物に差し替える" ],
#   "引数": {},
#   "戻り値": { "recorded": "番種計算に渡された和了の標記の列（呼び出しの順）" },
#   "副作用": { "botzone.calculate_fan": "偽物に差し替える（テストの後に元へ戻る）" },
#   "補足": [ "番種の値は見ない。標記だけを確かめる" ]
# }
@pytest.fixture
def flags(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    recorded: list[int] = []

    # JSON-like comment
    # {
    #   "責務": { "fake": "番種計算の代わりに、標記を記録し、和了（100点）を返す" },
    #   "処理": [ "win_flag を記録し、点数100と空の番種の一覧を返す" ],
    #   "引数": { "win_flag": "和了の標記" },
    #   "戻り値": { "result": "点数（100）と番種の一覧（空）を持つ値" },
    #   "副作用": { "recorded": "和了の標記を末尾に追加する" },
    #   "補足": [ "他の引数（位置引数・キーワード引数）は使わない" ]
    # }
    def fake(*args, win_flag: int, **kwargs):
        recorded.append(win_flag)
        return SimpleNamespace(points=100, names=lambda: [])

    monkeypatch.setattr(botzone, "calculate_fan", fake)
    return recorded


# JSON-like comment
# {
#   "責務": { "test_ron_on_the_fourth_visible_tile_sets_4th_tile": "他家の3枚目の打牌（F1 の4枚目）でロンすると、絶張の標記が付く" },
#   "処理": [ "他家の F1 の打牌を3回見せ、4回目の打牌でロンを求める", "渡された標記に絶張が含まれることを確かめる" ],
#   "引数": { "flags": "番種計算に渡された標記の記録" },
#   "戻り値": {},
#   "副作用": {},
#   "補足": [ "見えた枚数は、他家の打牌3回で3。ロンの判定は打牌を数える前の枚数で行う" ]
# }
def test_ron_on_the_fourth_visible_tile_sets_4th_tile(flags: list[int]) -> None:
    requests = [_init(), _deal(SEVEN_PAIRS_13), "3 1 PLAY F1", "3 2 PLAY F1", "3 3 PLAY F1", "3 1 PLAY F1"]
    assert decide_response(requests, ["", "", "PASS", "PASS", "PASS"]) == "HU"
    assert flags and flags[-1] & WIN_FLAG_4TH_TILE


# JSON-like comment
# {
#   "責務": { "test_ron_on_the_third_visible_tile_has_no_4th_tile": "見えた枚数が2のとき（3枚目の打牌）のロンは、絶張の標記が付かない" },
#   "処理": [ "他家の F1 の打牌を2回見せ、3回目の打牌でロンを求める", "渡された標記に絶張が含まれないことを確かめる" ],
#   "引数": { "flags": "番種計算に渡された標記の記録" },
#   "戻り値": {},
#   "副作用": {},
#   "補足": [ "ロンの判定は、打牌を数える前の枚数（2）で行う" ]
# }
def test_ron_on_the_third_visible_tile_has_no_4th_tile(flags: list[int]) -> None:
    requests = [_init(), _deal(SEVEN_PAIRS_13), "3 1 PLAY F1", "3 2 PLAY F1", "3 1 PLAY F1"]
    assert decide_response(requests, ["", "", "PASS", "PASS"]) == "HU"
    assert flags and not flags[-1] & WIN_FLAG_4TH_TILE


# JSON-like comment
# {
#   "責務": { "test_self_draw_on_the_fourth_visible_tile_sets_4th_tile": "卓に3枚見えている牌を自摸して和了すると、絶張の標記が付く" },
#   "処理": [ "他家の F1 の打牌を3回見せ、F1 を自摸して和了を求める", "渡された標記に絶張が含まれることを確かめる" ],
#   "引数": { "flags": "番種計算に渡された標記の記録" },
#   "戻り値": {},
#   "副作用": {},
#   "補足": [ "自分の手牌の牌は数えない。他家の打牌3枚だけで3" ]
# }
def test_self_draw_on_the_fourth_visible_tile_sets_4th_tile(flags: list[int]) -> None:
    requests = [_init(), _deal(SEVEN_PAIRS_13), "3 1 PLAY F1", "3 2 PLAY F1", "3 3 PLAY F1", "2 F1"]
    assert decide_response(requests, ["", "", "PASS", "PASS", "PASS"]) == "HU"
    assert flags and flags[-1] & WIN_FLAG_4TH_TILE


# JSON-like comment
# {
#   "責務": { "test_pon_counts_three_visible_tiles": "打牌1枚と他家のポン2枚で見えた枚数が3になり、ロンで絶張の標記が付く" },
#   "処理": [ "他家の F1 の打牌を見せ、その F1 を鳴いた家のポン（新しい打牌は T5）を見せる", "別の家が F1 を打牌し、その打牌でロンを求める", "渡された標記に絶張が含まれることを確かめる" ],
#   "引数": { "flags": "番種計算に渡された標記の記録" },
#   "戻り値": {},
#   "副作用": {},
#   "補足": [ "ポンの通知の牌（T5）は、鳴いた後の新しい打牌。鳴かれた F1 は、手牌の2枚と合わせて3枚になる" ]
# }
def test_pon_counts_three_visible_tiles(flags: list[int]) -> None:
    requests = [_init(), _deal(SEVEN_PAIRS_13), "3 1 PLAY F1", "3 2 PENG T5", "3 3 DRAW", "3 3 PLAY F1"]
    assert decide_response(requests, ["", "", "PASS", "PASS", "PASS"]) == "HU"
    assert flags and flags[-1] & WIN_FLAG_4TH_TILE


# JSON-like comment
# {
#   "責務": { "test_pon_and_chi_count_the_called_tile_and_the_new_discard": "鳴かれた打牌と、鳴いた後の新しい打牌を、別々に数える" },
#   "処理": [ "ポンの通知（T5）の後の見えた枚数を確かめる", "チーの通知（中の牌 W3、新しい打牌 W5）の後の見えた枚数を確かめる" ],
#   "引数": {},
#   "戻り値": {},
#   "副作用": {},
#   "補足": [ "鳴かれた打牌は、通知の前に既に1枚数えてある（打牌の行）" ]
# }
def test_pon_and_chi_count_the_called_tile_and_the_new_discard() -> None:
    table = _Table()
    for name in SEVEN_PAIRS_13.split():
        table.counts[botzone.tile_kind_of(name)] += 1
    table.apply("3 1 PLAY F1", "PASS", False)
    table.apply("3 2 PENG T5", "PASS", False)
    assert table.shown[botzone.tile_kind_of("F1")] == 3
    assert table.shown[botzone.tile_kind_of("T5")] == 1
    assert table.last_discard == botzone.tile_kind_of("T5")
    table.apply("3 3 PLAY W2", "PASS", False)
    table.apply("3 0 CHI W3 W5", "PASS", False)
    assert table.shown[botzone.tile_kind_of("W2")] == 1
    assert table.shown[botzone.tile_kind_of("W3")] == 1
    assert table.shown[botzone.tile_kind_of("W4")] == 1
    assert table.shown[botzone.tile_kind_of("W5")] == 1
    assert table.last_discard == botzone.tile_kind_of("W5")


# JSON-like comment
# {
#   "責務": { "test_robbing_a_kong_sets_about_kong_and_not_4th_tile": "他家の補槓（F1 の4枚目）に抢槓すると、槓の標記が付き、絶張の標記は付かない" },
#   "処理": [ "他家のF1の打牌をポンし、その鳴いた家の自摸（F1 の4枚目）で補槓を見せ、抢槓を求める", "槓の標記が付き、絶張が付かないことを確かめる" ],
#   "引数": { "flags": "番種計算に渡された標記の記録" },
#   "戻り値": {},
#   "副作用": {},
#   "補足": [ "審判は、補槓の時に見えた枚数を4にしてから判定する" ]
# }
def test_robbing_a_kong_sets_about_kong_and_not_4th_tile(flags: list[int]) -> None:
    requests = [_init(), _deal(SEVEN_PAIRS_13), "3 1 PLAY F1", "3 2 PENG W9", "3 2 DRAW", "3 2 BUGANG F1"]
    assert decide_response(requests, ["", "", "PASS", "PASS", "PASS"]) == "HU"
    assert flags and flags[-1] & WIN_FLAG_ABOUT_KONG
    assert not flags[-1] & WIN_FLAG_4TH_TILE


# JSON-like comment
# {
#   "責務": { "test_draw_after_own_kong_is_the_rinshan_tile": "自分が暗槓をした後の自摸（嶺上牌）は、槓の標記が付く。槓の応答は、実際の応答の経路（履歴）で与える" },
#   "処理": [ "F1 を3枚持つ手で、F1 の自摸に暗槓（GANG F1）を応答として与える", "次の自摸（W9）で和了を求め、槓の標記が付くことを確かめる" ],
#   "引数": { "flags": "番種計算に渡された標記の記録" },
#   "戻り値": {},
#   "副作用": {},
#   "補足": [ "F1 を4枚そろえて暗槓し、次の自摸（W9）で和了する。槓の記録は次の自摸で消費される" ]
# }
def test_draw_after_own_kong_is_the_rinshan_tile(flags: list[int]) -> None:
    requests = [_init(), _deal(KONG_HAND_13), "2 F1", "2 W9"]
    assert decide_response(requests, ["", "", "GANG F1"]) == "HU"
    assert flags and flags[-1] & WIN_FLAG_ABOUT_KONG
