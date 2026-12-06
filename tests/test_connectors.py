"""外部の API への接続（Botzone の入出力、MJAI Server の HTTP API）のテスト。

外部のサービスには接続せず、ローカルの模擬サーバーで仕様どおりの応答を確かめる。
設計: docs/features/ai-connectors.md、ADR-0020
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from mahjong_app.botzone import decide_response, parse_input, run_botzone, tile_kind_of, tile_name_of
from mahjong_app.mjai_server import MjaiServerClient, MjaiServerError, RemoteBot

HAND_13 = "W1 W2 W3 W4 W5 W6 W7 W8 W9 B1 B2 B3 F1"


# ---- Botzone ----

def test_botzone_tile_names_round_trip_for_all_34_kinds():
    for kind in range(34):
        assert tile_kind_of(tile_name_of(kind)) == kind
    # 三元牌: J1 は中（赤）、J2 は發（緑）、J3 は白
    assert tile_kind_of("J1") == 33
    assert tile_kind_of("J3") == 31


def test_botzone_flower_tiles_are_rejected_as_hand_tiles():
    with pytest.raises(ValueError):
        tile_kind_of("H1")


def test_botzone_simple_io_draw_gets_a_play_from_the_hand():
    text = f"3\n0 0 1 2\nPASS\n1 1 2 1 1 {HAND_13}\nPASS\n2 T6\n"
    line = run_botzone(text)
    assert line.startswith("PLAY ")
    # 打牌は、手牌（13枚と引いた T6）の牌のどれか
    assert line.split()[1] in HAND_13.split() + ["T6"]


def test_botzone_json_io_gives_the_same_answer_as_simple_io():
    simple = f"3\n0 0 1 2\nPASS\n1 1 2 1 1 {HAND_13}\nPASS\n2 T6\n"
    payload = json.dumps({"requests": ["0 0 1 2", f"1 1 2 1 1 {HAND_13}", "2 T6"], "responses": ["PASS", "PASS"]})
    assert run_botzone(payload) == run_botzone(simple)


def test_botzone_passes_on_other_players_plays_and_never_declares_a_win():
    # 他家の打牌（PLAY）には PASS。鳴きも和了もしない
    text = f"3\n0 0 1 2\nPASS\n1 1 2 1 1 {HAND_13}\nPASS\n3 1 PLAY W5\n"
    assert run_botzone(text) == "PASS"
    assert "HU" not in run_botzone(f"3\n0 0 1 2\nPASS\n1 1 2 1 1 {HAND_13}\nPASS\n2 T6\n")


def test_botzone_past_play_is_removed_from_the_hand_on_replay():
    # 過去の打牌（PLAY W1）は手牌から除かれる。次の打牌は W1 を持たない
    requests = ["0 0 1 2", f"1 1 2 1 1 {HAND_13}", "2 T6", "3 1 PLAY W5", "2 B5"]
    responses = ["PASS", "PASS", "PLAY W1", "PASS"]
    answer = decide_response(requests, responses)
    assert answer.startswith("PLAY ")
    assert answer != "PLAY W1"


def test_botzone_rejects_malformed_simple_input():
    with pytest.raises(ValueError):
        parse_input("3\n0 0 1 2\nPASS\n")


# ---- MJAI Server（模擬サーバー） ----

GOOD_TOKEN = "good-token"


def _make_mock_server():
    seen = {"starts": [], "stops": 0}

    class Handler(BaseHTTPRequestHandler):
        def _json(self, status, body):
            data = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _text(self, status, text):
            data = text.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _authorized(self):
            if self.headers.get("Authorization") == f"Bearer {GOOD_TOKEN}":
                return True
            self._json(401, {"error": "unauthorized"})
            return False

        def do_POST(self):
            if not self._authorized():
                return
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length) or b"null")
            if self.path == "/mjai/start":
                seen["starts"].append(body["id"])
                self._json(200, {"id": body["id"], "bound": body["bound"], "type": 0})
            elif self.path == "/mjai/batch":
                # tsumo で can_act なら摸切りを返す。それ以外は行動なし（空の text/plain）
                for item in body:
                    data = item["data"]
                    if data.get("can_act") and data["type"] == "tsumo":
                        act = {"type": "dahai", "actor": data["actor"], "pai": data["pai"], "tsumogiri": True}
                        self._json(200, {"seq": item["seq"], "act": act})
                        return
                self._text(200, "")
            elif self.path == "/mjai/stop":
                seen["stops"] += 1
                self._json(200, {})
            else:
                self._json(404, {"error": "not found"})

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, seen


def test_mjai_server_remote_bot_returns_the_servers_action_for_our_draw():
    server, seen = _make_mock_server()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        client = MjaiServerClient(base, GOOD_TOKEN)
        bot = RemoteBot(client, seat=0)
        assert seen["starts"] == [0]
        # 自分のツモ（can_act）には、サーバーの打牌が返る
        assert bot.handle({"type": "tsumo", "actor": 0, "pai": "5m"}) == {
            "type": "dahai", "actor": 0, "pai": "5m", "tsumogiri": True}
        # 他家のツモには行動がない
        assert bot.handle({"type": "tsumo", "actor": 1, "pai": "?"}) == {"type": "none"}
        client.stop()
        assert seen["stops"] == 1
    finally:
        server.shutdown()
        server.server_close()


def test_mjai_server_rejects_a_wrong_token_with_an_error():
    server, _ = _make_mock_server()
    try:
        client = MjaiServerClient(f"http://127.0.0.1:{server.server_address[1]}", "wrong")
        with pytest.raises(MjaiServerError):
            client.start(0, bound=0)
    finally:
        server.shutdown()
        server.server_close()
