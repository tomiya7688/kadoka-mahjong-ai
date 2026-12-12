"""利用者のAIの読み込みと、返された行動の検査。

AI は「ファイルのパス:関数名」の形で指定する。関数は状態ビュー（StateView）を受け取り、
その視点で合法な行動（StateView.legal の要素）の辞書を1つ返す。
合法でない行動は、送る前に IllegalDecision で拒否する。
設計: docs/features/ai-interface.md、ADR-0013（docs/decisions/0013-ai-plugin-interface.md）
"""

import importlib.util
from pathlib import Path
from typing import Callable

from mahjong.state_view import StateView


class IllegalDecision(Exception):
    """AI が、合法でない行動を返したことを表す。行動は送らない。"""


# JSON-like comment
# {
#   "責務": { "load_policy": "指定から AI の関数を読み込む。「exec:」で始まれば外部プロセスの AI を起動し、それ以外は「ファイルのパス:関数名」として読む" },
#   "処理": [
#     "指定が「exec:」で始まれば、後ろを起動コマンドとして ExternalPolicy を作って返す（プロセスは読み込みのときに起動する）",
#     "そうでなければ、最後の「:」で、パスと関数名に分ける",
#     "ファイルを Python のモジュールとして読む",
#     "関数名の属性を取り出し、呼び出せるかを確かめる"
#   ],
#   "引数": { "spec": "「ファイルのパス:関数名」（例: my_ai.py:decide）、または「exec:起動コマンド」（例: exec:python3 my_bot.py）" },
#   "戻り値": { "policy": "状態ビューを受け取り、行動の辞書を返す関数（外部プロセスの場合は close() を持つ ExternalPolicy）" },
#   "エラー": {
#     "ValueError": "指定の形が違う、関数名がない、呼び出せない、起動コマンドが空",
#     "FileNotFoundError": "ファイルが無い"
#   },
#   "副作用": "指定のファイルを Python として実行する、または外部プロセスを起動する（利用者が書いたコードだけを指定すること）",
#   "補足": ["外部プロセスの接続は mahjong.external_ai。循環を避けるため、exec: のときだけ遅延して読む"]
# }
def load_policy(spec: str) -> Callable[[StateView], dict]:
    # 「exec:」の指定は外部プロセスの AI として起動する（標準入出力で接続）
    if spec.startswith("exec:"):
        # 循環 import を避けるため、外部プロセスの指定のときだけ読む
        from mahjong.external_ai import ExternalPolicy

        return ExternalPolicy(spec.removeprefix("exec:"))
    # 最後のコロンで、ファイルのパスと関数名に分ける（Windows の「C:」を壊さないため）
    path_text, sep, func_name = spec.rpartition(":")
    if not sep or not path_text or not func_name:
        raise ValueError(f"AI の指定は「ファイルのパス:関数名」にする（今は {spec!r}）")
    path = Path(path_text)
    if not path.is_file():
        raise FileNotFoundError(f"AI のファイルが見つからない: {path}")
    module_spec = importlib.util.spec_from_file_location("user_ai", path)
    if module_spec is None or module_spec.loader is None:
        raise ValueError(f"AI のファイルを読めない: {path}")
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    policy = getattr(module, func_name, None)
    if not callable(policy):
        raise ValueError(f"AI の関数が見つからないか、呼び出せない: {func_name!r}（{path}）")
    return policy


# JSON-like comment
# {
#   "責務": { "checked_decision": "AI を呼び、返された行動が合法な行動の中にあるかを確かめる" },
#   "処理": [
#     "AI の関数に状態ビューを渡す",
#     "返された行動が view.legal にあるか確かめる",
#     "合法なら、その行動を返す"
#   ],
#   "引数": { "policy": "状態ビューを受け取り、行動の辞書を返す関数", "view": "1家の視点の状態ビュー" },
#   "戻り値": { "action": "合法な行動の辞書" },
#   "エラー": {
#     "IllegalDecision": "返された行動が合法な行動の中にない（送ってはいけない）",
#     "TypeError": "返された値が辞書でない"
#   },
#   "補足": ["AI の中で発生した例外は、そのまま呼び出し元へ伝える（既定の行動で続けない）"]
# }
def checked_decision(policy: Callable[[StateView], dict], view: StateView) -> dict:
    action = policy(view)
    if not isinstance(action, dict):
        raise TypeError(f"AI は行動の辞書を返す（今は {type(action).__name__}）")
    if action not in view.legal:
        raise IllegalDecision(f"合法でない行動: {action}（合法な行動: {list(view.legal)}）")
    return action
