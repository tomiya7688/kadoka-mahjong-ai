"""Botzone の bot の和了（HU）のテスト。

期待値は、公式の審判（judge/main.cpp）の和了の判定（花牌を含む翻数が 8 + 花牌数 以上）と、
番種計算の移植（fan_calculator.py）の代表例から導いた。公式の実行結果との照合は未実施。
"""

from __future__ import annotations

from mahjong_app.botzone import decide_response

# 七対子の門前13枚（W1 W3 W5 W7 W9 の対子と T2 の対子、T4 の1枚）
SEVEN_PAIRS_13 = "W1 W1 W3 W3 W5 W5 W7 W7 W9 W9 T2 T2 T4"


def _init(me: int = 0, quan: int = 0) -> str:
    """
    JSON-like comment
    {
      "責務": { "_init": "座席と圏風を与える最初の要求（0行）を作る" },
      "引数": {
        "me": "自分の座席（0〜3）",
        "quan": "圏風（0=東、1=南、2=西、3=北）"
      },
      "戻り値": { "request": "0 行の文字列" }
    }
    """
    return f"0 {me} {quan}"


def _deal(cards: str, flowers: tuple[int, int, int, int] = (0, 0, 0, 0)) -> str:
    """
    JSON-like comment
    {
      "責務": { "_deal": "初期配牌の要求（1行）を作る" },
      "引数": {
        "cards": "自分の13枚（空白区切り）",
        "flowers": "4人の花牌の数"
      },
      "戻り値": { "request": "1 行の文字列" }
    }
    """
    head = " ".join(str(count) for count in flowers)
    return f"1 {head} {cards}"


def test_self_draw_completes_seven_pairs() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_self_draw_completes_seven_pairs": "七対子の和了形に、自摸の牌で和了できることを確かめる" },
      "補足": [ "自摸の和了（HU）を返す。自摸は引いた牌を含む手牌で判定する" ]
    }
    """
    requests = [_init(), _deal(SEVEN_PAIRS_13), "2 T4"]
    assert decide_response(requests, ["", ""]) == "HU"


def test_discard_completes_seven_pairs_as_ron() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_discard_completes_seven_pairs_as_ron": "他家の打牌で七対子が完成するとき、ロンの和了（HU）を返すことを確かめる" },
      "補足": [ "ロンの判定では、打牌を和了牌として門前13枚と合わせる" ]
    }
    """
    requests = [_init(), _deal(SEVEN_PAIRS_13), "3 1 PLAY T4"]
    assert decide_response(requests, ["", ""]) == "HU"


def test_non_winning_draw_is_not_a_win() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_non_winning_draw_is_not_a_win": "和了の形にならない引き牌では、和了（HU）を返さないことを確かめる" },
      "補足": [ "打牌（PLAY）になる" ]
    }
    """
    requests = [_init(), _deal(SEVEN_PAIRS_13), "2 W2"]
    response = decide_response(requests, ["", ""])
    assert response.startswith("PLAY ")


def test_flowers_do_not_block_a_complete_hand() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_flowers_do_not_block_a_complete_hand": "花牌がある自摸の和了でも、花牌を除いた翻数が8以上なら和了することを確かめる" },
      "補足": [ "無番和（8翻）が成立するため、完成した手は花牌を除いても8翻以上になる" ]
    }
    """
    requests = [_init(), _deal(SEVEN_PAIRS_13, flowers=(1, 0, 0, 0)), "3 0 BUHUA H1", "2 T4"]
    assert decide_response(requests, ["", "", ""]) == "HU"


def test_win_flags_follow_the_judge_for_the_wall_last_rule(monkeypatch) -> None:
    """
    JSON-like comment
    {
      "責務": { "test_win_flags_follow_the_judge_for_the_wall_last_rule": "山が残っている時は、海底・妙手の標記を付けないことを確かめる（審判と同じ条件の下側）" },
      "補足": [
        "審判は、起点（ロンなら打牌した家、自摸なら自分）の次の家の山が空なら WIN_FLAG_WALL_LAST を付ける",
        "計算の入力だけを、置き換えた関数で取り出して確かめる"
      ]
    }
    """
    import mahjong_app.botzone as botzone
    from mahjong_app.fan_tiles import WIN_FLAG_WALL_LAST

    seen: list[int] = []

    def fake_calculate_fan(fixed, standing, win, *, win_flag, **kwargs):
        seen.append(win_flag)
        raise botzone.FanError("TEST", "テスト用")

    monkeypatch.setattr(botzone, "calculate_fan", fake_calculate_fan)
    # 山が残っている通常の場合（次の家の山が空ではない）は、海底の標記を付けない
    requests = [_init(), _deal(SEVEN_PAIRS_13), "3 1 PLAY T4"]
    decide_response(requests, ["", ""])
    assert seen and not any(flag & WIN_FLAG_WALL_LAST for flag in seen)
