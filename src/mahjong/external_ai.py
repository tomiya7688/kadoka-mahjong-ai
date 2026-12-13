"""外部プロセスの AI（標準入出力で接続する）。

指定が「exec:起動コマンド」の形のとき、外部プロセスを1つ起動し、1回の判断ごとに
標準入力へ状態ビュー（StateView.to_dict()）の JSON を1行で書き、標準出力から行動の JSON を1行で読む。
返された行動は ai_api.checked_decision で検査し、合法でなければ IllegalDecision にする。
設計: docs/features/ai-interface.md「外部プロセスの AI（標準入出力）」
"""

import json
import queue
import shlex
import subprocess
import threading
import time
from typing import IO

from mahjong.ai_api import checked_decision
from mahjong.state_view import StateView


class ExternalAIError(RuntimeError):
    """外部プロセスの AI が、判断を返せなかったことを表す（制限時間の超過、JSON として読めない行、プロセスの終了）。"""


# JSON-like comment
# {
#   "責務": { "ExternalPolicy": "外部プロセスを1つ起動し、1回の判断ごとに標準入出力で行動を受け取る方針" },
#   "フィールド": {
#     "_process": "起動した外部プロセス（subprocess.Popen）",
#     "_lines": "標準出力の行を読み取りスレッドから受け渡す待ち行列（行、終わりは None）",
#     "_timeout": "1回の判断の制限時間（秒）",
#     "_deadline": "対戦全体の期限（time.monotonic の時刻。None は無制限）",
#     "_close_timeout": "close でプロセスの終了を待つ上限（秒）",
#     "_closed": "close 済みかどうか"
#   },
#   "処理": [
#     "起動コマンドを shlex で分け、shell=False で起動する（標準入出力は text/UTF-8、行単位、標準エラーはそのまま流す）",
#     "標準出力を読み取るスレッドを立て、行を待ち行列へ入れる",
#     "判断のたびに、状態ビューの JSON を1行で書き、制限時間内に1行を読む",
#     "読んだ行の JSON を、checked_decision で合法かどうか検査する"
#   ],
#   "引数": {
#     "command": "起動コマンド（例: python3 my_bot.py）",
#     "timeout": "1回の判断の制限時間（秒）。既定は 2 秒（AI のリーグの 1手の上限と同じ）",
#     "close_timeout": "close でプロセスの終了を待つ上限（秒）。既定は 1 秒"
#   },
#   "副作用": "外部プロセスを起動する。close() で標準入力を閉じ、プロセスを終了させる",
#   "エラー": {
#     "ExternalAIError": "制限時間の超過、JSON として読めない行、プロセスの終了、書き込みの失敗",
#     "IllegalDecision": "返された行動が view.legal の中にない（checked_decision から伝える）"
#   },
#   "補足": [
#     "外部プロセスの例外は既定の行動で続けず、そのまま呼び出し元へ伝える",
#     "読み取りスレッドは daemon にする。プロセスが止まらなくても、本体の終了を妨げない"
#   ]
# }
class ExternalPolicy:
    def __init__(
        self, command: str, timeout: float = 2.0, close_timeout: float = 1.0
    ) -> None:
        # 起動コマンドを空白で分ける（引用符は shlex が解釈する）
        argv = shlex.split(command)
        if not argv:
            raise ValueError("外部 AI の起動コマンドが空")
        self._timeout = timeout
        self._close_timeout = close_timeout
        self._closed = False
        self._deadline: float | None = None
        # 標準エラーは流したまま（パイプにしない）。標準入出力は行単位の UTF-8 テキスト
        self._process = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=None,
            shell=False,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        self._lines: queue.Queue = queue.Queue()
        reader = threading.Thread(
            target=self._read_lines, args=(self._process.stdout,), daemon=True
        )
        reader.start()

    # JSON-like comment
    # {
    #   "責務": { "_read_lines": "標準出力を1行ずつ読み、待ち行列へ入れる（終わりは None）" },
    #   "処理": [
    #     "標準出力を行ごとに読み、待ち行列へ入れる",
    #     "読み終わり（プロセスの終了）で None を入れる"
    #   ],
    #   "引数": { "stream": "外部プロセスの標準出力" },
    #   "副作用": "待ち行列へ入れる（読み取りスレッドから呼ばれる）"
    # }
    def _read_lines(self, stream: IO[str]) -> None:
        for line in stream:
            self._lines.put(line)
        self._lines.put(None)

    # JSON-like comment
    # {
    #   "責務": { "set_deadline": "対戦全体の期限を設定する" },
    #   "引数": { "deadline": "期限（time.monotonic の時刻）。None なら無制限" },
    #   "副作用": "以後の判断の制限時間が、2秒（timeout）と残りの対戦時間の小さい方になる"
    # }
    def set_deadline(self, deadline: float | None) -> None:
        self._deadline = deadline

    # JSON-like comment
    # {
    #   "責務": { "_send": "状態の JSON を別スレッドで標準入力へ書き、期限まで終わりを待つ" },
    #   "処理": [
    #     "書き込みと flush を送信スレッドで行う（子が読まないとブロックするため）",
    #     "スレッドの終了を期限まで待つ。過ぎたら子を kill し、スレッドの終了を待つ"
    #   ],
    #   "引数": { "line": "送る1行（改行つき）", "end": "この判断の期限（time.monotonic の時刻）" },
    #   "エラー": { "ExternalAIError": "書き込みの失敗、または期限の超過（子は強制終了済み）" },
    #   "副作用": "標準入力へ書く。期限を過ぎたら子プロセスを kill する"
    # }
    def _send(self, line: str, end: float) -> None:
        errors: list[BaseException] = []

        def write() -> None:
            try:
                self._process.stdin.write(line)
                self._process.stdin.flush()
            except (BrokenPipeError, OSError, ValueError) as error:
                errors.append(error)

        sender = threading.Thread(target=write, daemon=True)
        sender.start()
        sender.join(timeout=max(0.0, end - time.monotonic()))
        if sender.is_alive():
            # 子が読まず書き込みが止まっている。強制終了してパイプを壊し、送信スレッドを回収する
            self._process.kill()
            sender.join()
            raise ExternalAIError("外部 AI へ制限時間内に状態を送れない（強制終了した）")
        if errors:
            raise ExternalAIError(
                f"外部 AI へ書けない（プロセスが終了した可能性）: {errors[0]}"
            ) from errors[0]

    # JSON-like comment
    # {
    #   "責務": { "_exchange": "状態ビューを1行で送り、行動の1行を制限時間内に受け取る（検査はしない）" },
    #   "処理": [
    #     "制限時間を、timeout と残りの対戦時間の小さい方にする（残りが 0 以下なら判断しない）",
    #     "状態ビューの JSON を1行で _send で送る",
    #     "待ち行列から残りの制限時間内に1行を取る",
    #     "行を JSON として読み、辞書を返す"
    #   ],
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "action": "外部プロセスが返した行動の辞書（合法かどうかは未検査）" },
    #   "エラー": {
    #     "ExternalAIError": "対戦の制限時間の超過、書き込みの失敗、応答の超過、プロセスの終了、JSON として読めない行"
    #   },
    #   "副作用": "外部プロセスの標準入力へ書き、標準出力から読む"
    # }
    def _exchange(self, view: StateView) -> dict:
        now = time.monotonic()
        limit = self._timeout
        if self._deadline is not None:
            remaining = self._deadline - now
            if remaining <= 0:
                raise ExternalAIError("対戦の制限時間を超えた")
            limit = min(limit, remaining)
        end = now + limit
        payload = json.dumps(view.to_dict(), ensure_ascii=False, separators=(",", ":"))
        self._send(payload + "\n", end)
        try:
            line = self._lines.get(timeout=max(0.0, end - time.monotonic()))
        except queue.Empty as error:
            raise ExternalAIError(
                f"外部 AI が {limit:.3g} 秒以内に応答しない"
            ) from error
        if line is None:
            raise ExternalAIError("外部 AI が終了した（応答が無い）")
        try:
            action = json.loads(line)
        except json.JSONDecodeError as error:
            raise ExternalAIError(
                f"外部 AI の応答が JSON として読めない: {line.strip()!r}"
            ) from error
        return action

    # JSON-like comment
    # {
    #   "責務": { "__call__": "状態ビューを外部プロセスへ渡し、合法な行動を返す（AI の関数と同じ呼び方）" },
    #   "処理": [
    #     "_exchange で、外部プロセスから行動を受け取る",
    #     "checked_decision で、行動が view.legal の中にあるか検査する"
    #   ],
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "action": "合法な行動の辞書" },
    #   "エラー": {
    #     "ExternalAIError": "_exchange の失敗（制限時間の超過、JSON として読めない行、プロセスの終了）",
    #     "IllegalDecision": "返された行動が合法な行動の中にない",
    #     "TypeError": "返された値が辞書でない"
    #   }
    # }
    def __call__(self, view: StateView) -> dict:
        return checked_decision(self._exchange, view)

    # JSON-like comment
    # {
    #   "責務": { "close": "対戦の終わりに、外部プロセスを終了させる" },
    #   "処理": [
    #     "標準入力を閉じ、外部プロセスに終わりを伝える",
    #     "待ち時間（close_timeout）までプロセスの終了を待つ",
    #     "待ち時間を過ぎたら、プロセスを強制終了する"
    #   ],
    #   "副作用": "標準入力を閉じ、外部プロセスを終了させる（必要なら強制終了する）。2回目以降は何もしない",
    #   "補足": ["例外は出さない（終了処理の失敗で対戦の結果を壊さないため）"]
    # }
    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._process.stdin.close()
        except OSError:
            # 既に閉じている、または壊れている場合は、そのまま終了を待つ
            pass
        try:
            self._process.wait(timeout=self._close_timeout)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
