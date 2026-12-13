"""アプリ層（MJAI の AI の提供）のテスト。

標準入出力・TCP・HTTP の3経路が、同じイベントに同じ応答を返すことを確かめる（差分検証）。
設計: docs/features/ai-serving-api.md（ADR-0019）
"""

import http.client
import io
import json
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from mahjong_app.mjai_bot import parse_tile, tile_name
from mahjong_app.serve import decide_from_events, make_http_server, make_tcp_server, serve_lines

# 聴牌していない手（立直の判定が出ないように）。赤い5を含む
HAND_ME = ["1m", "2m", "4m", "5mr", "7m", "9m", "1p", "3p", "5p", "7p", "9p", "E", "S"]

# 自分（座席0）の対局の例。他家の手牌は伏せる（?）
EVENTS = [
    {"type": "start_game", "id": 0},
    {"type": "start_kyoku", "bakaze": "E", "kyoku": 1, "honba": 0, "kyotaku": 0, "oya": 0,
     "dora_marker": "1p", "scores": [25000, 25000, 25000, 25000],
     "tehais": [HAND_ME, ["?"] * 13, ["?"] * 13, ["?"] * 13]},
    {"type": "tsumo", "actor": 0, "pai": "P"},
    {"type": "dahai", "actor": 0, "pai": "P", "tsumogiri": True},
    {"type": "tsumo", "actor": 1, "pai": "?"},
    {"type": "dahai", "actor": 1, "pai": "N", "tsumogiri": False},
    {"type": "dahai", "actor": 0, "pai": "E", "tsumogiri": False},
    {"type": "tsumo", "actor": 0, "pai": "9m"},
    {"type": "end_kyoku"},
    {"type": "end_game"},
]


def test_tile_names_round_trip_including_red_five():
    # 赤い5（5mr）は種類 4 の赤。字牌は 27〜33
    assert parse_tile("5mr") == (4, True)
    assert tile_name(4, True) == "5mr"
    assert parse_tile("C") == (33, False)
    assert tile_name(27) == "E"


@pytest.mark.parametrize("bad", ["0m", "3mr", "10p", "Z", "?"])
def test_bad_tile_names_are_rejected(bad):
    with pytest.raises(ValueError):
        parse_tile(bad)


def test_bot_discards_its_own_draw_and_stays_silent_on_others_turns():
    replies = [decide_from_events(EVENTS[: i + 1]) for i in range(len(EVENTS))]
    # 自分のツモ（P）には打牌で応える。打牌は今の手牌（14枚）の牌
    assert replies[2]["type"] == "dahai"
    assert replies[2]["actor"] == 0
    assert replies[2]["pai"] in HAND_ME + ["P"]
    # 他家のツモ・打牌には none
    assert replies[4] == {"type": "none"}
    assert replies[5] == {"type": "none"}
    # 他家の打牌（N）はロンできないので none
    assert replies[6] == {"type": "none"}
    assert replies[-1] == {"type": "none"}


# 門前の 234m 567m 345p 678s と 77s（待ちは 7s の単騎）。断么九のみの形
TANYAO_WAIT = ["2m", "3m", "4m", "5m", "6m", "7m", "3p", "4p", "5p", "6s", "7s", "8s", "7s"]


def _tanyao_start(events_after):
    tehais = [TANYAO_WAIT, ["?"] * 13, ["?"] * 13, ["?"] * 13]
    return [
        {"type": "start_game", "id": 0},
        {"type": "start_kyoku", "bakaze": "E", "kyoku": 1, "honba": 0, "kyotaku": 0, "oya": 1,
         "dora_marker": "1p", "scores": [25000] * 4, "tehais": tehais},
    ] + events_after


def test_bot_tsumo_wins_with_a_yaku():
    # 7s を自分でツモると、断么九のみの和了（hora）を返す
    events = _tanyao_start([{"type": "tsumo", "actor": 0, "pai": "7s"}])
    reply = decide_from_events(events)
    assert reply == {"type": "hora", "actor": 0, "target": 0, "pai": "7s"}


def test_bot_ron_wins_on_another_players_discard():
    # 他家が 7s を捨てると、ロンで和了を返す（フリテンなし）
    events = _tanyao_start([{"type": "tsumo", "actor": 1, "pai": "?"},
                            {"type": "dahai", "actor": 1, "pai": "7s", "tsumogiri": False}])
    reply = decide_from_events(events)
    assert reply == {"type": "hora", "actor": 0, "target": 1, "pai": "7s"}


def test_bot_does_not_ron_without_a_yaku():
    # 役のない形（和了形だが役なし）は、ロンしない
    # 123m 456p 789p 111s と、待ち（W の単騎）。役（断么九・役牌・一気通貫など）はない
    tehais = [["1m", "2m", "3m", "4p", "5p", "6p", "7p", "8p", "9p", "1s", "1s", "1s", "W"], ["?"] * 13,
              ["?"] * 13, ["?"] * 13]
    events = [
        {"type": "start_game", "id": 0},
        {"type": "start_kyoku", "bakaze": "E", "kyoku": 1, "honba": 0, "kyotaku": 0, "oya": 1,
         "dora_marker": "1p", "scores": [25000] * 4, "tehais": tehais},
        {"type": "dahai", "actor": 1, "pai": "W", "tsumogiri": False},
    ]
    assert decide_from_events(events) == {"type": "none"}


def test_serve_lines_stops_after_end_game():
    out: list[str] = []
    serve_lines((json.dumps(event) for event in EVENTS), out.append)
    assert len(out) == len(EVENTS)


def test_stdin_style_input_with_blank_lines_is_accepted():
    out: list[str] = []
    lines = ["", json.dumps(EVENTS[0]), "   ", json.dumps(EVENTS[1])]
    serve_lines(lines, out.append)
    assert out == [json.dumps({"type": "none"}, separators=(",", ":"))] * 2


def test_unknown_event_is_rejected():
    with pytest.raises(ValueError):
        decide_from_events([{"type": "no_such_event"}])


def test_tcp_refuses_non_loopback_hosts():
    with pytest.raises(ValueError):
        make_tcp_server("0.0.0.0", 0)


def test_http_refuses_non_loopback_without_token():
    with pytest.raises(ValueError):
        make_http_server("0.0.0.0", 0)


def _serve_http(policy=None, token=None, timeout=2.0):
    server = make_http_server("127.0.0.1", 0, policy=policy, token=token, timeout=timeout)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def test_http_token_is_required_when_set():
    server = _serve_http(token="secret-token")
    host, port = server.server_address
    try:
        conn = http.client.HTTPConnection(host, port, timeout=5)
        conn.request("GET", "/v1/health")
        assert conn.getresponse().status == 401
        conn = http.client.HTTPConnection(host, port, timeout=5)
        conn.request("GET", "/v1/health", headers={"Authorization": "Bearer wrong"})
        assert conn.getresponse().status == 401
        conn = http.client.HTTPConnection(host, port, timeout=5)
        conn.request("GET", "/v1/health", headers={"Authorization": "Bearer secret-token"})
        assert conn.getresponse().status == 200
    finally:
        server.shutdown()
        server.server_close()


def test_http_returns_504_when_the_ai_is_too_slow():
    import time

    def slow_policy(view):
        time.sleep(1.0)
        return 0

    server = _serve_http(policy=slow_policy, timeout=0.1)
    host, port = server.server_address
    try:
        conn = http.client.HTTPConnection(host, port, timeout=5)
        conn.request("POST", "/v1/decide", body=json.dumps({"events": EVENTS[:3]}))
        assert conn.getresponse().status == 504
    finally:
        server.shutdown()
        server.server_close()


def _stdio_replies() -> list[dict]:
    out: list[str] = []
    serve_lines((json.dumps(event) for event in EVENTS), out.append)
    return [json.loads(line) for line in out]


def _tcp_replies() -> list[dict]:
    server = make_tcp_server("127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with socket.create_connection(server.server_address, timeout=5) as conn:
            conn.sendall("".join(json.dumps(e) + "\n" for e in EVENTS).encode("utf-8"))
            conn.shutdown(socket.SHUT_WR)
            data = b""
            while chunk := conn.recv(65536):
                data += chunk
        return [json.loads(line) for line in data.decode("utf-8").splitlines()]
    finally:
        server.shutdown()
        server.server_close()


def _http_replies() -> list[dict]:
    server = make_http_server("127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        replies = []
        for i in range(len(EVENTS)):
            conn = http.client.HTTPConnection(host, port, timeout=5)
            conn.request("POST", "/v1/decide", body=json.dumps({"events": EVENTS[: i + 1]}),
                         headers={"Content-Type": "application/json"})
            response = conn.getresponse()
            assert response.status == 200
            replies.append(json.loads(response.read())["action"])
            conn.close()
        return replies
    finally:
        server.shutdown()
        server.server_close()


def test_three_transports_return_the_same_replies():
    # 差分検証: 標準入出力・TCP・HTTP で、同じイベントに同じ応答
    stdio = _stdio_replies()
    assert _tcp_replies() == stdio
    assert _http_replies() == stdio


def test_http_health_and_bad_request():
    server = make_http_server("127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        conn = http.client.HTTPConnection(host, port, timeout=5)
        conn.request("GET", "/v1/health")
        assert json.loads(conn.getresponse().read())["ok"] is True
        conn = http.client.HTTPConnection(host, port, timeout=5)
        conn.request("POST", "/v1/decide", body="{not json")
        assert conn.getresponse().status == 400
    finally:
        server.shutdown()
        server.server_close()


def test_cli_stdio_runs_the_bot_as_a_child_process():
    src = Path(__file__).resolve().parents[1] / "src"
    env = dict(os.environ, PYTHONPATH=str(src))
    payload = "".join(json.dumps(e) + "\n" for e in EVENTS)
    result = subprocess.run([sys.executable, "-m", "mahjong_app", "serve", "--stdio"], input=payload,
                            capture_output=True, text=True, env=env, timeout=60)
    assert result.returncode == 0, result.stderr
    assert len(result.stdout.splitlines()) == len(EVENTS)


def test_user_policy_is_loaded_from_a_file_and_its_illegal_kind_is_rejected(tmp_path):
    from mahjong.ai_api import load_policy

    good = tmp_path / "good_ai.py"
    good.write_text("def first_in_hand(view):\n    return next(k for k, n in enumerate(view.counts) if n)\n",
                    encoding="utf-8")
    policy = load_policy(f"{good}:first_in_hand")
    reply = decide_from_events(EVENTS[:3], policy)
    assert reply["type"] == "dahai"

    bad = tmp_path / "bad_ai.py"
    bad.write_text("def never_held(view):\n    return 0 if view.counts[0] == 0 else 33\n", encoding="utf-8")
    with pytest.raises(ValueError):
        decide_from_events(EVENTS[:3], load_policy(f"{bad}:never_held"))


# 4m を2枚持つ手（4m で鳴くと向聴数が 3 から 2 になる。mahjong.shanten で確かめた形）
PON_HAND = ["4m", "4m", "1p", "2p", "3p", "6s", "7s", "8s", "E", "W", "P", "9p", "5p"]
# 5m 6m を持つ手（上家の 7m でチーすると向聴数が 4 から小さくなる。ポンはできない形）
CHI_HAND = ["1m", "2m", "3m", "5m", "6m", "2p", "4p", "6p", "6s", "9s", "S", "W", "P"]


def _start_with(hand, extra):
    tehais = [hand, ["?"] * 13, ["?"] * 13, ["?"] * 13]
    return [
        {"type": "start_game", "id": 0},
        {"type": "start_kyoku", "bakaze": "E", "kyoku": 1, "honba": 0, "kyotaku": 0, "oya": 1,
         "dora_marker": "1p", "scores": [25000] * 4, "tehais": tehais},
    ] + extra


def test_bot_pons_when_it_improves_the_hand_and_then_discards_not_the_same_tile():
    events = _start_with(PON_HAND, [{"type": "dahai", "actor": 1, "pai": "4m", "tsumogiri": False}])
    reply = decide_from_events(events)
    assert reply == {"type": "pon", "actor": 0, "target": 1, "pai": "4m", "consumed": ["4m", "4m"]}
    # サーバーが自分の鳴きを返したあとは、打牌を返す。喰い替えで 4m は捨てない
    echo = {"type": "pon", "actor": 0, "target": 1, "pai": "4m", "consumed": ["4m", "4m"]}
    after = decide_from_events(events + [echo])
    assert after["type"] == "dahai"
    assert after["pai"] != "4m"


def test_bot_chis_only_from_the_left_seat():
    # 左（上家）は座席 3。上家の 7m ならチーできる。対面（座席 1）の 7m では、チーしない
    from_left = _start_with(CHI_HAND, [{"type": "dahai", "actor": 3, "pai": "7m", "tsumogiri": False}])
    reply = decide_from_events(from_left)
    assert reply == {"type": "chi", "actor": 0, "target": 3, "pai": "7m", "consumed": ["5m", "6m"]}
    from_across = _start_with(CHI_HAND, [{"type": "dahai", "actor": 1, "pai": "7m", "tsumogiri": False}])
    assert decide_from_events(from_across) == {"type": "none"}


def _start_with_hand(hand, extra):
    tehais = [hand, ["?"] * 13, ["?"] * 13, ["?"] * 13]
    return [
        {"type": "start_game", "id": 0},
        {"type": "start_kyoku", "bakaze": "E", "kyoku": 1, "honba": 0, "kyotaku": 0, "oya": 1,
         "dora_marker": "1p", "scores": [25000] * 4, "tehais": tehais},
    ] + extra


# 2m3m4m 5m6m7m 3p4p5p 6s7s8s と 5s の単騎（聴牌）。断么九の役がある
RIICHI_HAND = ["2m", "3m", "4m", "5m", "6m", "7m", "3p", "4p", "5p", "6s", "7s", "8s", "5s"]


def test_bot_declares_riichi_when_tenpai_with_a_yaku_and_then_cuts_the_drawn_tile():
    events = _start_with_hand(RIICHI_HAND, [{"type": "tsumo", "actor": 0, "pai": "E"}])
    assert decide_from_events(events) == {"type": "reach", "actor": 0}
    # サーバーの reach の通知に、摸切り（聴牌を保つ E）で応える
    after_reach = events + [{"type": "reach", "actor": 0}]
    assert decide_from_events(after_reach) == {"type": "dahai", "actor": 0, "pai": "E", "tsumogiri": True}
    # 立直の後のツモは、必ず摸切り
    after_accept = after_reach + [{"type": "dahai", "actor": 0, "pai": "E", "tsumogiri": True},
                                  {"type": "reach_accepted", "actor": 0},
                                  {"type": "tsumo", "actor": 0, "pai": "N"}]
    assert decide_from_events(after_accept) == {"type": "dahai", "actor": 0, "pai": "N", "tsumogiri": True}


def test_bot_does_not_declare_riichi_without_a_yaku():
    # 役のない聴牌（1m 9m と字牌の単騎など）では、立直しない
    no_yaku = ["1m", "2m", "3m", "7p", "8p", "9p", "1s", "1s", "1s", "9m", "9m", "P", "F"]
    events = _start_with_hand(no_yaku, [{"type": "tsumo", "actor": 0, "pai": "C"}])
    assert decide_from_events(events)["type"] != "reach"


def test_bot_makes_a_concealed_kan_when_it_does_not_hurt_the_hand():
    hand = ["1m", "1m", "1m", "1m", "2p", "3p", "4p", "5s", "6s", "7s", "E", "S", "W"]
    events = _start_with_hand(hand, [{"type": "tsumo", "actor": 0, "pai": "9s"}])
    reply = decide_from_events(events)
    assert reply == {"type": "ankan", "actor": 0, "consumed": ["1m", "1m", "1m", "1m"]}
    # 通知のあとは none。嶺上牌（ツモ）で打牌する
    after_kan = events + [{"type": "ankan", "actor": 0, "consumed": ["1m", "1m", "1m", "1m"]},
                         {"type": "tsumo", "actor": 0, "pai": "N"}]
    assert decide_from_events(after_kan)["type"] == "dahai"


# 6p を3枚（刻子）、C を3枚持つ手。他家の C で大明槓（または ポン）ができ、向聴数が悪くならない
KAN_HAND = ["2m", "6m", "7m", "3p", "6p", "6p", "6p", "5s", "8s", "F", "C", "C", "C"]


def test_bot_calls_a_daiminkan_or_pon_on_another_players_discard_when_it_does_not_hurt():
    events = _start_with_hand(KAN_HAND, [{"type": "dahai", "actor": 1, "pai": "C", "tsumogiri": False}])
    reply = decide_from_events(events)
    assert reply["type"] in ("daiminkan", "pon")
    assert reply["target"] == 1
    assert reply["consumed"] == (["C", "C", "C"] if reply["type"] == "daiminkan" else ["C", "C"])


def test_bot_completes_a_daiminkan_by_drawing_the_replacement_tile():
    # 大明槓の通知（自分）には none。サーバーの嶺上牌（ツモ）で打牌する
    kan = {"type": "daiminkan", "actor": 0, "target": 1, "pai": "C", "consumed": ["C", "C", "C"]}
    events = _start_with_hand(KAN_HAND, [{"type": "dahai", "actor": 1, "pai": "C", "tsumogiri": False}, kan])
    assert decide_from_events(events) == {"type": "none"}
    replacement = events + [{"type": "tsumo", "actor": 0, "pai": "N"}]
    assert decide_from_events(replacement)["type"] == "dahai"


def test_bot_rons_on_another_players_added_kan_when_it_completes_the_hand():
    # 5s の単騎（RIICHI_HAND）に、他家の加槓（5s）でロン（槍槓）する
    kakan = {"type": "kakan", "actor": 1, "pai": "5s", "consumed": ["5s", "5s", "5s"]}
    events = _start_with_hand(RIICHI_HAND, [kakan])
    assert decide_from_events(events) == {"type": "hora", "actor": 0, "target": 1, "pai": "5s"}


def test_dora_counts_the_indicator_successor_and_red_fives():
    # 表示牌 4s の次は 5s。手牌の 5s（1枚）と、赤い 5m（1枚）で、ドラは 2 枚
    from mahjong_app.mjai_bot import MjaiBot

    hand = ["2m", "3m", "4m", "5mr", "6m", "7m", "3p", "4p", "5p", "6s", "7s", "8s", "5s"]
    bot = MjaiBot()
    bot.handle({"type": "start_game", "id": 0})
    bot.handle({"type": "start_kyoku", "bakaze": "E", "kyoku": 1, "honba": 0, "kyotaku": 0, "oya": 1,
                "dora_marker": "4s", "scores": [25000] * 4, "tehais": [hand, ["?"] * 13, ["?"] * 13, ["?"] * 13]})
    assert bot._dora_total() == 2
    # 新しいドラ表示牌（3m の次は 4m）が出ると、手牌の 4m の分だけ増える（4m は手牌に1枚）
    bot.handle({"type": "dora", "dora_marker": "3m"})
    assert bot._dora_total() == 3


def test_red_five_in_a_meld_counts_as_dora():
    # 表示牌 4m の次は 5m。5mr と 5m で他家の 5m をポンすると、副露の赤い5も数える（手牌で 3、ポン後は 3 枚 + 副露の赤 1 枚 = 4）
    from mahjong_app.mjai_bot import MjaiBot

    hand = ["5mr", "5m", "1p", "2p", "3p", "4s", "5s", "6s", "7m", "8m", "9m", "E", "S"]
    bot = MjaiBot()
    bot.handle({"type": "start_game", "id": 0})
    bot.handle({"type": "start_kyoku", "bakaze": "E", "kyoku": 1, "honba": 0, "kyotaku": 0, "oya": 1,
                "dora_marker": "4m", "scores": [25000] * 4, "tehais": [hand, ["?"] * 13, ["?"] * 13, ["?"] * 13]})
    assert bot._dora_total() == 3
    bot.handle({"type": "pon", "actor": 0, "target": 1, "pai": "5m", "consumed": ["5mr", "5m"]})
    assert bot.meld_reds == 1
    assert bot._dora_total() == 4


def test_policy_receives_the_table_view_with_discards_dora_and_riichi():
    from mahjong_app.mjai_bot import MjaiBot
    from mahjong_app.table_view import TableView

    seen = []

    def record(view: TableView) -> int:
        seen.append(view)
        return next(k for k, n in enumerate(view.counts) if n)

    bot = MjaiBot(policy=record)
    bot.handle({"type": "start_game", "id": 0})
    bot.handle({"type": "start_kyoku", "bakaze": "S", "kyoku": 2, "honba": 0, "kyotaku": 0, "oya": 2,
                "dora_marker": "4m", "scores": [25000] * 4, "tehais": [HAND_ME, ["?"] * 13, ["?"] * 13, ["?"] * 13]})
    bot.handle({"type": "dahai", "actor": 1, "pai": "9p", "tsumogiri": False})
    bot.handle({"type": "reach_accepted", "actor": 1})
    bot.handle({"type": "tsumo", "actor": 0, "pai": "P"})
    view = seen[-1]
    assert view.seat == 0
    assert view.round_wind == 1
    assert view.seat_wind == 2  # 親は座席2。座席0 の自風は (0 - 2) % 4 = 2（西）
    # dora_kinds は表示牌の種類（4m は 3）。ドラは表示牌の次の牌
    assert view.dora_kinds == (3,)
    # 他家（座席1）の打牌 9p（種類 17）と、立直の受理
    assert view.discards[1] == (17,)
    assert view.riichi[1] is True
    assert view.fixed_melds == 0


def test_serve_rejects_exec_ai(capsys):
    from mahjong_app.__main__ import main

    assert main(["serve", "--stdio", "--ai", "exec:python3 bot.py"]) == 2
    assert "exec:" in capsys.readouterr().err
