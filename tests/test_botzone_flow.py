"""Botzone の bot の1局の流れ（配牌から、他家の打牌への明槓、嶺上牌の打牌まで）の統合テスト。

1本の要求列を審判の順（配牌、他家の山からの引き、他家の打牌、槓の通知、嶺上牌）に並べ、
各段階で bot が返す応答を確かめる。期待値は審判（judge/main.cpp）の流れから導いた。
公式の実行結果との照合は未実施。
"""

from __future__ import annotations

from mahjong_app.botzone import decide_response

from tests.test_botzone_win import _deal, _init

# 配牌: W5 が3枚、W1〜W3、T1〜T6、F1（東）の13枚
DEAL_13 = "W5 W5 W5 W1 W2 W3 T1 T2 T3 T4 T5 T6 F1"


def test_full_local_flow_from_deal_to_claimed_kong_and_replacement_discard() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_full_local_flow_from_deal_to_claimed_kong_and_replacement_discard": "配牌、他家の引き、他家の W5 打牌への明槓、槓の通知、嶺上牌の打牌までを1本の要求列で確かめる" },
      "処理": [
        "各段階で、要求に対する自分の応答が期待どおりかを確かめる",
        "最後の要求（他家の F1（東）の打牌）では、鳴かずに PASS することを確かめる"
      ]
    }
    """
    requests = [
        _init(0, 0),
        _deal(DEAL_13),
        "3 1 DRAW",          # 他家の引き（PASS）
        "3 1 PLAY W5",       # 他家の W5 打牌に、明槓（GANG）
        "3 0 GANG W5",       # 自分の明槓の通知（PASS）
        "2 W9",              # 嶺上牌（自分の打牌を返す）
        "3 2 DRAW",          # 他家の引き（PASS）
        "3 2 PLAY F1",        # 他家の F1（東）打牌には鳴かない（PASS）
    ]
    responses = [
        "PASS",              # 最初の要求
        "PASS",              # 配牌
        "PASS",              # 他家の引き
        "GANG",              # 明槓
        "PASS",              # 自分の明槓の通知
        "PLAY W9",           # 嶺上牌の打牌（W9 か F1。向聴数が同じなら種類の小さい W9）
        "PASS",              # 他家の引き
    ]
    assert decide_response(requests[:4], responses[:3]) == "GANG"
    assert decide_response(requests[:6], responses[:5]) in ("PLAY W9", "PLAY F1")
    assert decide_response(requests, responses) == "PASS"


def test_replacement_draw_after_claimed_kong_is_a_play_not_a_win() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_replacement_draw_after_claimed_kong_is_a_play_not_a_win": "明槓の嶺上牌は和了に足りないため、打牌になることを確かめる" }
    }
    """
    requests = [_init(0, 0), _deal(DEAL_13), "3 1 DRAW", "3 1 PLAY W5", "3 0 GANG W5", "2 W9"]
    responses = ["PASS", "PASS", "PASS", "GANG", "PASS"]
    answer = decide_response(requests, responses)
    assert answer.startswith("PLAY ")
