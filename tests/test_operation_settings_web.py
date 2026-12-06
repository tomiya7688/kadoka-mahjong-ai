"""設定画面（settings_web.py）のテスト。127.0.0.1 の一時ポートで実際に HTTP を送って確かめる。OS の入力には触らない。"""

import http.client
import json
import threading
from pathlib import Path
from urllib.parse import quote, urlencode

import pytest

from mahjong.operation.settings_web import make_settings_server, make_token, token_matches


@pytest.fixture
def server(tmp_path):
    # JSON-like comment
    # {
    #   "責務": { "server": "一時の設定ファイルと合言葉で、設定画面を 127.0.0.1 で待ち受けさせ、終わったら止める" },
    #   "戻り値": { "server": "待ち受けのサーバー（port、token、path を属性で持つ）" }
    # }
    path = tmp_path / "operation.json"
    token = make_token()
    srv = make_settings_server(path, token)
    srv.token = token
    srv.path = path
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv
    srv.shutdown()
    srv.server_close()


def request(srv, method, target, body=None, host=None):
    # JSON-like comment
    # {
    #   "責務": { "request": "設定画面へ要求を送り、状態と本文を返す" },
    #   "引数": { "method": "GET か POST", "target": "パス（合言葉を含む）", "body": "本文（任意）", "host": "Host を上書きする（任意）" },
    #   "戻り値": { "status": "HTTP の状態", "text": "本文" }
    # }
    port = srv.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {}
    if host is not None:
        headers["Host"] = host
    if body is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    conn.request(method, target, body=body, headers=headers)
    response = conn.getresponse()
    text = response.read().decode("utf-8")
    conn.close()
    return response.status, text


def test_server_listens_only_on_loopback(server):
    # JSON-like comment
    # {
    #   "責務": { "test": "待ち受けの場所は 127.0.0.1 だけ（外部のアドレスを受けない）" }
    # }
    assert server.server_address[0] == "127.0.0.1"


def test_page_is_served_with_the_right_token(server):
    # JSON-like comment
    # {
    #   "責務": { "test": "正しい合言葉なら、設定の画面（フォーム）を返す" }
    # }
    status, text = request(server, "GET", f"/?t={quote(server.token)}")
    assert status == 200
    assert "<form" in text and "emergency_hotkey" in text


@pytest.mark.parametrize("target", ["/", "/?t=wrong"])
def test_page_is_refused_without_the_right_token(server, target):
    # JSON-like comment
    # {
    #   "責務": { "test": "合言葉が無い、または違えば、画面を返さない" }
    # }
    status, _ = request(server, "GET", target)
    assert status == 403


def test_foreign_host_is_refused(server):
    # JSON-like comment
    # {
    #   "責務": { "test": "別のサイトの Host からの要求（再結合の攻撃）は、合言葉が正しくても拒否する" }
    # }
    status, _ = request(server, "GET", f"/?t={quote(server.token)}", host="evil.example:80")
    assert status == 403


def test_valid_save_writes_the_settings_file(server):
    # JSON-like comment
    # {
    #   "責務": { "test": "正しい値で保存すると、検査した内容が設定ファイルに書かれる" }
    # }
    body = urlencode({
        "token": server.token,
        "emergency_hotkey": "Alt_L+a",
        "confirm": "confirm",
        "confirm_batch": "2",
    })
    status, text = request(server, "POST", "/save", body=body)
    assert status == 200 and "保存しました" in text
    data = json.loads(Path(server.path).read_text(encoding="utf-8"))
    assert data == {"emergency_hotkey": "Alt_L+a", "confirm": True, "confirm_batch": 2}


def test_invalid_value_is_refused_and_nothing_is_written(server):
    # JSON-like comment
    # {
    #   "責務": { "test": "検査で誤りになった値は、保存せずに理由を返し、ファイルを作らない" }
    # }
    body = urlencode({"token": server.token, "emergency_hotkey": "Control_L", "confirm": "confirm", "confirm_batch": "1"})
    status, text = request(server, "POST", "/save", body=body)
    assert status == 400 and "保存しませんでした" in text
    assert not Path(server.path).exists()


def test_save_without_the_token_changes_nothing(server):
    # JSON-like comment
    # {
    #   "責務": { "test": "合言葉の無い保存は拒否し、ファイルを変えない" }
    # }
    body = urlencode({"emergency_hotkey": "Alt_L+a", "confirm_batch": "1"})
    status, _ = request(server, "POST", "/save", body=body)
    assert status == 403
    assert not Path(server.path).exists()


def test_non_integer_batch_is_refused(server):
    # JSON-like comment
    # {
    #   "責務": { "test": "確認の単位が整数でなければ、保存せずに拒否する" }
    # }
    body = urlencode({"token": server.token, "emergency_hotkey": "Alt_L+a", "confirm_batch": "many"})
    status, _ = request(server, "POST", "/save", body=body)
    assert status == 400
    assert not Path(server.path).exists()


def test_oversized_body_is_refused(server):
    # JSON-like comment
    # {
    #   "責務": { "test": "大きすぎる本文は、読まずに拒否する" }
    # }
    body = "x" * 10000
    status, _ = request(server, "POST", "/save", body=body)
    assert status == 413


def test_token_comparison():
    # JSON-like comment
    # {
    #   "責務": { "test": "合言葉の比較は、一致するときだけ真。空や違う値は偽" }
    # }
    token = make_token()
    assert token_matches(token, token)
    assert not token_matches("", token)
    assert not token_matches(token + "x", token)
