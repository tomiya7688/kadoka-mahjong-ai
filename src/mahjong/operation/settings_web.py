"""操作の設定を、127.0.0.1 だけで待つローカルのウェブ画面で編集する（ADR-0010）。

安全の要件:
- 待ち受けは 127.0.0.1 だけ。外部のアドレスからは届かない。
- Host ヘッダーは、この待ち受けの 127.0.0.1 か localhost のポートだけを許す（別のサイトからの再結合を防ぐ）。
- 起動のたびに推測できない合言葉を作り、画面の URL と保存の要求に含める。合言葉が違う要求は拒否する。
- 保存は、届いた値を settings_from_dict で検査してから行う。誤りの値は保存しない。
- 保存は一時ファイルに書いてから置き換える（途中で壊れたファイルを残さない）。
"""

import hmac
import html
import json
import os
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from mahjong.operation.settings import OperationSettings, load_settings, settings_from_dict

LOOPBACK = "127.0.0.1"
MAX_BODY = 4096


# JSON-like comment
# {
#   "責務": { "make_token": "推測できない合言葉を作る（起動ごとに1回）" },
#   "戻り値": { "token": "URL に含められる英数字と記号の文字列" }
# }
def make_token() -> str:
    return secrets.token_urlsafe(32)


# JSON-like comment
# {
#   "責務": { "token_matches": "届いた合言葉が、起動時の合言葉と一致するかを、時間によらず比べる" },
#   "引数": { "given": "届いた合言葉", "expected": "起動時の合言葉" },
#   "戻り値": { "ok": "一致すれば真" }
# }
def token_matches(given: str, expected: str) -> bool:
    return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


# JSON-like comment
# {
#   "責務": { "settings_to_json_dict": "設定を、設定ファイルに書く辞書に変える" },
#   "引数": { "settings": "検査済みの設定" },
#   "戻り値": { "data": "設定ファイルの項目の辞書" }
# }
def settings_to_json_dict(settings: OperationSettings) -> dict:
    return {
        "emergency_hotkey": "+".join(settings.emergency_hotkey),
        "confirm": settings.confirm,
        "confirm_batch": settings.confirm_batch,
    }


# JSON-like comment
# {
#   "責務": { "save_settings_file": "設定を一時ファイルに書いてから、保存先へ置き換える" },
#   "引数": { "path": "保存先の設定ファイル", "settings": "検査済みの設定" },
#   "副作用": "保存先のファイルを置き換える",
#   "エラー": { "OSError": "書き込みや置き換えに失敗した" }
# }
def save_settings_file(path: Path, settings: OperationSettings) -> None:
    text = json.dumps(settings_to_json_dict(settings), ensure_ascii=False, indent=2) + "\n"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


# JSON-like comment
# {
#   "責務": { "form_to_settings_dict": "画面の入力（フォームの項目）を、settings_from_dict が読む辞書に変える" },
#   "引数": { "fields": "フォームの項目（名前から値のリストへの辞書）" },
#   "戻り値": { "data": "設定の辞書" },
#   "エラー": { "ValueError": "確認の単位が整数でない" }
# }
def form_to_settings_dict(fields: dict) -> dict:
    raw_batch = fields.get("confirm_batch", ["1"])[0].strip()
    try:
        batch = int(raw_batch)
    except ValueError as error:
        raise ValueError("確認の単位は整数で入力する") from error
    return {
        "emergency_hotkey": fields.get("emergency_hotkey", [""])[0].strip(),
        "confirm": "confirm" in fields,
        "confirm_batch": batch,
    }


# JSON-like comment
# {
#   "責務": { "render_page": "現在の設定を入れた、設定画面の HTML を作る（値は HTML として安全にする）" },
#   "引数": {
#     "settings": "表示する設定",
#     "token": "画面の保存で送り返す合言葉",
#     "message": "画面の上に出す文（空なら何も出さない）"
#   },
#   "戻り値": { "page": "HTML の文字列" }
# }
def render_page(settings: OperationSettings, token: str, message: str = "") -> str:
    hotkey = html.escape("+".join(settings.emergency_hotkey), quote=True)
    checked = " checked" if settings.confirm else ""
    notice = f"<p>{html.escape(message)}</p>" if message else ""
    return f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><title>操作の設定</title></head>
<body>
<h1>操作の設定</h1>
{notice}
<form method="post" action="/save">
<input type="hidden" name="token" value="{html.escape(token, quote=True)}">
<p><label>緊急停止の組み合わせ（例: Control_L+Alt_L+Escape）<br>
<input type="text" name="emergency_hotkey" value="{hotkey}" size="40"></label></p>
<p><label><input type="checkbox" name="confirm"{checked}> 送る前に確認する</label></p>
<p><label>確認の単位（1 以上の整数）<br>
<input type="number" name="confirm_batch" min="1" value="{settings.confirm_batch}"></label></p>
<p><button type="submit">保存</button></p>
</form>
</body></html>
"""


# JSON-like comment
# {
#   "責務": { "make_handler": "合言葉と設定ファイルの場所を持つ、要求の処理（BaseHTTPRequestHandler の子クラス）を作る" },
#   "引数": { "token": "起動時の合言葉", "path": "設定ファイルの場所" },
#   "戻り値": { "handler": "要求の処理のクラス" }
# }
def make_handler(token: str, path: Path):
    class SettingsHandler(BaseHTTPRequestHandler):
        # JSON-like comment
        # {
        #   "責務": { "_send": "状態と本文を返す（本文は UTF-8）" },
        #   "引数": { "status": "HTTP の状態", "body": "本文", "ctype": "内容の種類" }
        # }
        def _send(self, status: int, body: str, ctype: str = "text/html; charset=utf-8") -> None:
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        # JSON-like comment
        # {
        #   "責務": { "_host_ok": "Host ヘッダーが、この待ち受けの 127.0.0.1 か localhost のポートかを確かめる" },
        #   "戻り値": { "ok": "許す値なら真" }
        # }
        def _host_ok(self) -> bool:
            port = self.server.server_address[1]
            return self.headers.get("Host", "") in (f"{LOOPBACK}:{port}", f"localhost:{port}")

        # JSON-like comment
        # {
        #   "責務": { "do_GET": "合言葉があれば、現在の設定の画面を返す" },
        #   "副作用": "なし（読むだけ）"
        # }
        def do_GET(self) -> None:
            if not self._host_ok():
                self._send(403, "許可されていない Host です", "text/plain; charset=utf-8")
                return
            query = parse_qs(urlsplit(self.path).query)
            given = query.get("t", [""])[0]
            if not token_matches(given, token):
                self._send(403, "合言葉が違います", "text/plain; charset=utf-8")
                return
            current = load_settings(path) if path.exists() else OperationSettings()
            self._send(200, render_page(current, token))

        # JSON-like comment
        # {
        #   "責務": { "do_POST": "合言葉と Host を確かめ、届いた設定を検査してから保存する" },
        #   "処理": [
        #     "Host が違えば拒否する",
        #     "本文が大きすぎれば拒否する",
        #     "合言葉が違えば拒否する",
        #     "検査で誤りになれば、保存せずに理由を返す",
        #     "正しければ保存し、保存した内容を返す"
        #   ],
        #   "副作用": "正しい設定だけ、設定ファイルを置き換える"
        # }
        def do_POST(self) -> None:
            if not self._host_ok():
                self._send(403, "許可されていない Host です", "text/plain; charset=utf-8")
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1
            if length < 0 or length > MAX_BODY:
                self._send(413, "本文の大きさが許されていません", "text/plain; charset=utf-8")
                return
            fields = parse_qs(self.rfile.read(length).decode("utf-8", "replace"), keep_blank_values=True)
            if not token_matches(fields.get("token", [""])[0], token):
                self._send(403, "合言葉が違います", "text/plain; charset=utf-8")
                return
            try:
                settings = settings_from_dict(form_to_settings_dict(fields))
            except ValueError as error:
                page = render_page(OperationSettings(), token, f"保存しませんでした: {error}")
                self._send(400, page)
                return
            save_settings_file(path, settings)
            self._send(200, render_page(settings, token, "保存しました"))

        # JSON-like comment
        # {
        #   "責務": { "log_message": "標準出力へ要求の記録を出さない（合言葉を残さないため）" }
        # }
        def log_message(self, format, *args) -> None:
            return

    return SettingsHandler


# JSON-like comment
# {
#   "責務": { "make_settings_server": "127.0.0.1 だけで待つ、設定画面のサーバーを作る（まだ待ち始めない）" },
#   "引数": { "path": "設定ファイルの場所", "token": "合言葉", "port": "ポート（0 なら空いている番号）" },
#   "戻り値": { "server": "待ち受けのサーバー" }
# }
def make_settings_server(path: Path, token: str, port: int = 0) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((LOOPBACK, port), make_handler(token, Path(path)))
