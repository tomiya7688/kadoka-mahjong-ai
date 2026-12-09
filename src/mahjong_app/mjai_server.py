"""MJAI Server（公開の HTTP API）のクライアント。

サーバーの AI（モデル）に、MJAI のイベントを送り、行動を受け取る。認証は Bearer トークン。
仕様: https://mjai-doc.7xcnnw11phu.eu.org/config.json（OpenAPI）、
https://mjai-blog.7xcnnw11phu.eu.org/guide.html、https://mjai-blog.7xcnnw11phu.eu.org/mjai-4p.html
設計: docs/features/ai-connectors.md、ADR-0020
"""

import json
import urllib.error
import urllib.request

# 応答の本文が空（行動がない）ことを表す text/plain の値
NO_ACTION_TEXT = ""
# 既定の制限時間（秒）
DEFAULT_TIMEOUT_SECONDS = 5.0


class MjaiServerError(Exception):
    """サーバーが、エラー（認証の失敗、不正な要求など）を返したことを表す。"""


# JSON-like comment
# {
#   "責務": { "MjaiServerClient": "MJAI Server の HTTP API（start・batch・stop）を呼ぶ" },
#   "フィールド": {
#     "base_url": "サーバーの URL（例: https://mjai.7xcnnw11phu.eu.org）",
#     "token": "セッションのトークン（Bearer）",
#     "timeout": "1回の要求の制限時間（秒）",
#     "opener": "HTTP の要求を送る関数（テストで差し替える。既定は urllib）"
#   },
#   "副作用": "HTTP の要求を送る（ネットワークを使う）"
# }
class MjaiServerClient:
    def __init__(self, base_url: str, token: str, timeout: float = DEFAULT_TIMEOUT_SECONDS, opener=None):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.opener = opener or urllib.request.urlopen

    # JSON-like comment
    # {
    #   "責務": { "_request": "1回の HTTP 要求を送り、応答の本文（text）を返す" },
    #   "引数": { "method": "GET または POST", "path": "パス（例: /mjai/start）", "body": "JSON にできる本文（省略可）" },
    #   "戻り値": { "text": "応答の本文の文字列" },
    #   "エラー": { "MjaiServerError": "サーバーがエラーを返した（本文の error を含む）" }
    # }
    def _request(self, method: str, path: str, body=None) -> str:
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(self.base_url + path, data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        })
        try:
            with self.opener(request, timeout=self.timeout) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")
            raise MjaiServerError(f"{error.code}: {detail}") from error

    # JSON-like comment
    # {
    #   "責務": { "start": "bot を初期化する（自分の座席と、seq の上限を送る）" },
    #   "引数": { "seat": "自分の座席（0〜3）", "bound": "seq の上限（0 なら上限なし）", "model": "モデル名（省略可）" },
    #   "戻り値": { "info": "サーバーの応答（id、bound、使ったモデル）" }
    # }
    def start(self, seat: int, bound: int = 0, model: str | None = None) -> dict:
        body = {"id": seat, "bound": bound}
        if model:
            body["model"] = model
        return json.loads(self._request("POST", "/mjai/start", body))

    # JSON-like comment
    # {
    #   "責務": { "batch": "MJAI のイベント（seq つき）を送り、行動があれば受け取る" },
    #   "引数": { "items": "{seq, data} の辞書の列。data は MJAI のイベント（can_act を含む）" },
    #   "戻り値": { "action": "行動の辞書（{seq, act} の act）。行動がなければ None" }
    # }
    def batch(self, items: list[dict]) -> dict | None:
        text = self._request("POST", "/mjai/batch", items)
        if text.strip() == NO_ACTION_TEXT:
            return None
        response = json.loads(text)
        return response.get("act")

    # JSON-like comment
    # {
    #   "責務": { "stop": "bot を停止する（次の対局の前に、初期化をやり直せるようにする）" }
    # }
    def stop(self) -> None:
        self._request("POST", "/mjai/stop")


# JSON-like comment
# {
#   "責務": { "RemoteBot": "MJAI Server の bot を、1つの対局の MJAI のイベントの受け口にする" },
#   "フィールド": {
#     "client": "MjaiServerClient",
#     "seat": "自分の座席",
#     "seq": "次に送る seq（0 から始まる。bound が 0 のときも単調増加する）"
#   },
#   "副作用": "start でサーバーの bot を初期化する。イベントごとに batch を送る"
# }
class RemoteBot:
    def __init__(self, client: MjaiServerClient, seat: int):
        self.client = client
        self.seat = seat
        self.seq = 0
        self.client.start(seat, bound=0)

    # JSON-like comment
    # {
    #   "責務": { "handle": "1つの MJAI のイベントを送り、そのイベントへの行動（あれば）を返す" },
    #   "処理": [
    #     "自分のツモと、他家の打牌（ロン・鳴きの機会）には can_act を真にする",
    #     "イベントを seq つきで batch に送る",
    #     "行動があれば返す。なければ none を返す"
    #   ],
    #   "引数": { "event": "MJAI のイベント（辞書）" },
    #   "戻り値": { "reply": "行動の辞書、または {\"type\": \"none\"}" }
    # }
    def handle(self, event: dict) -> dict:
        can_act = (event.get("type") == "tsumo" and event.get("actor") == self.seat) or (
            event.get("type") == "dahai" and event.get("actor") != self.seat)
        self.seq += 1
        data = dict(event, can_act=can_act)
        action = self.client.batch([{"seq": self.seq, "data": data}])
        return action if action is not None else {"type": "none"}
