"""リーグの対戦（play）を、半荘（run_hanchan）で作る。

run_league に渡す play は、対戦の入力（MatchSpec）から座席の AI を引き、半荘を最後まで回して点数を返す。
AI の名前から関数を引く仕組みは league.py の Registry と AiEntry に従う。
設計: docs/features/ai-league.md、docs/features/hanchan.md（段階 4）
"""

import time
from collections.abc import Callable

from mahjong.ai_api import load_policy
from mahjong.hanchan_runner import run_hanchan
from mahjong.rule_presets import to_rule_set
from mahjong_app.league import MatchSpec, Registry, check_group


# JSON-like comment
# {
#   "責務": { "make_play": "登録の台帳から、対戦の関数（play）を作る。play は半荘を回して4家の点数を返す" },
#   "処理": [
#     "AI の関数は、対戦ごとに台帳の指定（spec）から読み直す（別のモジュールになるため、タイムアウトした対戦と状態を共有しない）",
#     "play は、座席の組が台帳の4つの異なる AI かを確かめ、ルールのプリセットを引く",
#     "play は、対戦のシードと、座席の関数の列で run_hanchan を呼び、最終点数を返す"
#   ],
#   "引数": {
#     "registry": "登録の台帳（AI の名前から、読み込みの指定を引く）",
#     "timeout": "対戦全体の制限時間（秒）。None は無制限。play の開始から数え、外部 AI の各座席に期限として渡す"
#   },
#   "戻り値": { "play": "対戦の入力を受け取り、座席0〜3の最終点数を返す関数" },
#   "補足": [
#     "読み込みに失敗した AI や、台帳にない名前は、play が例外を出す（run_league が失敗として記録する）",
#     "タイムアウトした対戦のスレッドは止まらないことがある。読み直した関数を使うので、後続の対戦とは関数を共有しない"
#   ]
# }
def make_play(registry: Registry, timeout: float | None = None) -> Callable[[MatchSpec], tuple[int, ...]]:
    # JSON-like comment
    # {
    #   "責務": { "play": "1対戦の半荘を回し、座席0〜3の最終点数を返す" },
    #   "処理": [
    #     "開始時刻から対戦の期限を計算する（timeout が None なら無し）",
    #     "座席の組を台帳に照らして検査する",
    #     "座席ごとに AI の関数を読み直し、列にする",
    #     "ルールのプリセットを引き、run_hanchan を対戦のシードで呼び、最終点数を返す",
    #     "最後に（例外が起きても）読み込んだ各座席の方針の close() を、あれば呼ぶ"
    #   ],
    #   "引数": { "match": "対戦の入力（座席の AI の名前、シード、ルール）" },
    #   "戻り値": { "points": "座席0〜3の最終点数（4つの整数）" },
    #   "エラー": { "ValueError": "座席の組が台帳の4つの異なる AI でない、または知らないルール" }
    # }
    def play(match: MatchSpec) -> tuple[int, ...]:
        deadline = None if timeout is None else time.monotonic() + timeout
        check_group(registry, match.seats)
        # 読み込んだ方針を、例外の有無にかかわらず対戦の終わりに閉じるための列
        policies: list = []
        try:
            for name in match.seats:
                policy = load_policy(registry.entries[name].spec)
                policies.append(policy)
                # 外部プロセスの AI だけ、対戦の期限を受け取る（期限後の判断は例外になる）
                set_deadline = getattr(policy, "set_deadline", None)
                if callable(set_deadline):
                    set_deadline(deadline)
            result = run_hanchan(match.seed, policies, rules=to_rule_set(match.rules))
            return result.points
        finally:
            # 外部プロセスの AI（close を持つもの）だけ終了させる。関数の AI は何もしない
            for policy in policies:
                close = getattr(policy, "close", None)
                if callable(close):
                    close()

    return play
