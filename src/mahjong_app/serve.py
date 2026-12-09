"""MJAI の AI を、標準入出力・TCP・HTTP の JSON API で提供する。

どの経路も、同じ MjaiBot に同じイベントを渡し、同じ応答を返す。
設計: docs/features/ai-serving-api.md（ADR-0019）
"""

import concurrent.futures
import hmac
import ipaddress
import json
import logging
import socketserver
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Iterable, TextIO

from mahjong_app.mjai_bot import MjaiBot

# HTTP の API の版（パスの /v1 と対応する）
API_VERSION = 1
# 応答の既定の行動（何もしないこと）
NONE_REPLY = {"type": "none"}
# AI の応答の既定の制限時間（秒）。超えたら、その要求を 504 で拒否する
DEFAULT_TIMEOUT_SECONDS = 2.0
# 要求ごとの記録の出力先（標準エラー）。個人情報は記録しない
logger = logging.getLogger("mahjong_app.serve")


# JSON-like comment
# {
#   "責務": { "serve_lines": "MJAI のイベントを1行ずつ読み、各イベントへの応答を1行ずつ書く（標準入出力と TCP の共通の処理）" },
#   "処理": [
#     "空行は読み飛ばす",
#     "1行を JSON として読み、MjaiBot に渡す",
#     "応答を1行の JSON で書き、すぐに送る",
#     "end_game を処理したら終わる"
#   ],
#   "引数": {
#     "lines": "MJAI のイベントの1行ずつの列",
#     "write_line": "応答の1行（文字列）を書く関数",
#     "policy": "打牌を選ぶ関数（省略時は既定）"
#   },
#   "副作用": "1つの接続（または標準入出力）に対して、1つの MjaiBot を作る",
#   "エラー": { "ValueError": "JSON が不正、またはイベントが不正" }
# }
def serve_lines(lines: Iterable[str], write_line, policy=None) -> None:
    bot = MjaiBot(policy) if policy else MjaiBot()
    for line in lines:
        line = line.strip()
        if not line:
            continue
        reply = bot.handle(json.loads(line))
        write_line(json.dumps(reply, ensure_ascii=False, separators=(",", ":")))
        if bot.finished:
            return


# JSON-like comment
# {
#   "責務": { "serve_stdio": "標準入出力で、MJAI のイベントを受け取り、応答を返す" },
#   "引数": { "stdin": "入力のストリーム", "stdout": "出力のストリーム", "policy": "打牌を選ぶ関数（省略時は既定）" },
#   "副作用": "入出力のストリームを読み、書く（1行ごとに flush する）"
# }
def serve_stdio(stdin: TextIO, stdout: TextIO, policy=None) -> None:
    def write_line(text: str) -> None:
        stdout.write(text + "\n")
        stdout.flush()
    serve_lines(stdin, write_line, policy)


# JSON-like comment
# {
#   "責務": { "is_loopback": "待ち受け先が、この機の中（ループバック）だけかを判定する" },
#   "引数": { "host": "待ち受けの IP アドレスまたは名前" },
#   "戻り値": { "loopback": "ループバックなら真" }
# }
def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


# JSON-like comment
# {
#   "責務": { "_TcpHandler": "TCP の1接続を処理する。1接続で1対局の MJAI のイベントを読み、応答を返す" },
#   "副作用": "接続の読み書き。接続ごとに MjaiBot を作る"
# }
class _TcpHandler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        def write_line(text: str) -> None:
            self.wfile.write((text + "\n").encode("utf-8"))
            self.wfile.flush()
        lines = (raw.decode("utf-8") for raw in self.rfile)
        try:
            serve_lines(lines, write_line, self.server.policy)
        except ValueError:
            # 不正な入力の接続は閉じる（サーバーは続ける）
            return


# JSON-like comment
# {
#   "責務": { "make_tcp_server": "MJAI の TCP サーバーを作る（待ち受けは作るだけで、開始しない）" },
#   "処理": ["ループバック以外の待ち受けは拒否する（認証は次の段階で追加する）", "接続ごとに、並行して処理する"],
#   "引数": { "host": "待ち受けの IP アドレス（既定は 127.0.0.1）", "port": "待ち受けのポート（0 なら空いたポート）", "policy": "打牌を選ぶ関数" },
#   "戻り値": { "server": "待ち受けの TCP サーバー（serve_forever で動かす）" },
#   "エラー": { "ValueError": "ループバック以外の待ち受け" }
# }
def make_tcp_server(host: str, port: int, policy=None):
    if not is_loopback(host):
        raise ValueError("TCP はループバック（127.0.0.1 など）だけで待ち受けます")

    class Server(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    server = Server((host, port), _TcpHandler)
    server.policy = policy
    return server


# JSON-like comment
# {
#   "責務": { "openapi_document": "HTTP の API の OpenAPI の定義を作る" },
#   "戻り値": { "document": "OpenAPI 3.0 の辞書" }
# }
def openapi_document() -> dict:
    return {
        "openapi": "3.0.3",
        "info": {"title": "mahjong_app MJAI decide API", "version": str(API_VERSION)},
        "paths": {
            f"/v{API_VERSION}/health": {"get": {"summary": "生きているかの確認", "responses": {"200": {"description": "生きていて、版を返す"}}}},
            f"/v{API_VERSION}/decide": {
                "post": {
                    "summary": "MJAI のイベントの列（対局の先頭から）を受け取り、最後のイベントへの応答を返す",
                    "requestBody": {"content": {"application/json": {"schema": {
                        "type": "object",
                        "required": ["events"],
                        "properties": {"events": {"type": "array", "items": {"type": "object"}}},
                    }}}},
                    "responses": {"200": {"description": "{\"action\": 行動}"}, "400": {"description": "不正な要求"}},
                }
            },
        },
    }


# JSON-like comment
# {
#   "責務": { "decide_from_events": "MJAI のイベントの列を先頭から処理し、最後のイベントへの応答を返す" },
#   "引数": { "events": "MJAI のイベントの列（対局の先頭から）", "policy": "打牌を選ぶ関数" },
#   "戻り値": { "reply": "最後のイベントへの応答（行動の辞書）" },
#   "エラー": { "ValueError": "イベントが空、または不正" }
# }
def decide_from_events(events: list, policy=None) -> dict:
    if not events:
        raise ValueError("イベントが空です")
    bot = MjaiBot(policy) if policy else MjaiBot()
    reply = NONE_REPLY
    for event in events:
        reply = bot.handle(event)
    return reply


# JSON-like comment
# {
#   "責務": { "make_http_server": "HTTP の JSON API のサーバーを作る（待ち受けは作るだけで、開始しない）" },
#   "処理": [
#     "GET /v1/health は、生きていることと版を返す",
#     "GET /openapi.json は OpenAPI の定義を返す",
#     "POST /v1/decide は、events を先頭から処理し、最後の応答を {\"action\": 行動} で返す",
#     "token があれば、Authorization: Bearer の一致を全要求で確かめる（一致しなければ 401）",
#     "AI の応答が timeout 秒を超えたら 504 を返す",
#     "要求ごとに、経路・結果・時間を記録する（個人情報は含めない）"
#   ],
#   "引数": {
#     "host": "待ち受けの IP アドレス",
#     "port": "待ち受けのポート（0 なら空いたポート）",
#     "policy": "打牌を選ぶ関数",
#     "token": "認証のトークン（ループバック以外で待ち受けるときは必須）",
#     "timeout": "AI の応答の制限時間（秒）"
#   },
#   "戻り値": { "server": "待ち受けの HTTP サーバー（serve_forever で動かす）" },
#   "エラー": { "ValueError": "ループバック以外で、トークンがない" }
# }
def make_http_server(host: str, port: int, policy=None, token: str | None = None,
                     timeout: float = DEFAULT_TIMEOUT_SECONDS):
    if not is_loopback(host) and not token:
        raise ValueError("ループバック以外で待ち受けるには、トークン（--token-file）が必要です")
    # 時間切れの判定に使う。AI が固まっても、要求を返せるようにする
    executor = concurrent.futures.ThreadPoolExecutor(max_workers=4)

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: dict) -> None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            logger.info("%s %s %s", self.command, self.path, status)

        def _authorized(self) -> bool:
            if not token:
                return True
            given = self.headers.get("Authorization", "")
            expected = f"Bearer {token}"
            return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))

        def do_GET(self) -> None:
            if not self._authorized():
                self._send(401, {"error": "認証が必要です"})
                return
            if self.path == f"/v{API_VERSION}/health":
                self._send(200, {"ok": True, "version": API_VERSION, "ai": "mjai-min-shanten"})
            elif self.path == "/openapi.json":
                self._send(200, openapi_document())
            else:
                self._send(404, {"error": "見つからない"})

        def do_POST(self) -> None:
            if not self._authorized():
                self._send(401, {"error": "認証が必要です"})
                return
            if self.path != f"/v{API_VERSION}/decide":
                self._send(404, {"error": "見つからない"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                events = body["events"]
                if not isinstance(events, list):
                    raise ValueError("events は配列にする")
                # 各要素は辞書で、座席の番号は 0〜3 の範囲にする（不正な値は 400 で返す）
                for event in events:
                    if not isinstance(event, dict):
                        raise ValueError("events の要素は辞書にする")
                    for key in ("actor", "target"):
                        seat = event.get(key)
                        if seat is not None and (not isinstance(seat, int) or not 0 <= seat <= 3):
                            raise ValueError("座席の番号は 0〜3 にする")
                future = executor.submit(decide_from_events, events, policy)
                reply = future.result(timeout=timeout)
            except concurrent.futures.TimeoutError:
                self._send(504, {"error": "AI の応答が時間切れです"})
                return
            except (ValueError, KeyError, TypeError) as error:
                self._send(400, {"error": str(error)})
                return
            self._send(200, {"action": reply})

        def log_message(self, format, *args) -> None:
            # 標準の記録は使わず、_send の中で要求ごとに記録する
            return

    server = ThreadingHTTPServer((host, port), Handler)
    return server
