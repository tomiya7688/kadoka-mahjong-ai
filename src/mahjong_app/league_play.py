"""リーグの対戦（play）を、半荘（run_hanchan）で作る。

run_league に渡す play は、対戦の入力（MatchSpec）から座席の AI を引き、半荘を最後まで回して点数を返す。
AI の名前から関数を引く仕組みは league.py の Registry と AiEntry に従う。
設計: docs/features/ai-league.md、docs/features/hanchan.md（段階 4）
"""

from collections.abc import Callable

from mahjong.ai_api import load_policy
from mahjong.hanchan_runner import run_hanchan
from mahjong.rules import preset
from mahjong_app.league import MatchSpec, Registry, check_group


# JSON-like comment
# {
#   "責務": { "make_play": "登録の台帳から、対戦の関数（play）を作る。play は半荘を回して4家の点数を返す" },
#   "処理": [
#     "AI の関数は、初めて使う時に台帳の指定（spec）から読み込み、同じ名前は1回だけ読む",
#     "play は、座席の組が台帳の4つの異なる AI かを確かめ、ルールのプリセットを引く",
#     "play は、対戦のシードと、座席の関数の列で run_hanchan を呼ぶ"
#   ],
#   "引数": { "registry": "登録の台帳（AI の名前から、読み込みの指定を引く）" },
#   "戻り値": { "play": "対戦の入力を受け取り、座席0〜3の最終点数を返す関数" },
#   "補足": [
#     "読み込みに失敗した AI や、台帳にない名前は、play が例外を出す（run_league が失敗として記録する）",
#     "対戦は直列に呼ばれる前提で、読み込みの辞書に排他は持たない"
#   ]
# }
def make_play(registry: Registry) -> Callable[[MatchSpec], tuple[int, ...]]:
    # 読み込んだ AI の関数を、名前ごとに1回だけ作るための辞書
    loaded: dict[str, Callable] = {}

    # JSON-like comment
    # {
    #   "責務": { "play": "1対戦の半荘を回し、座席0〜3の最終点数を返す" },
    #   "処理": [
    #     "座席の組を台帳に照らして検査する",
    #     "座席ごとに AI の関数を読み込み（読み込み済みならそれを使う）、列にする",
    #     "ルールのプリセットを引き、run_hanchan を対戦のシードで呼ぶ"
    #   ],
    #   "引数": { "match": "対戦の入力（座席の AI の名前、シード、ルール）" },
    #   "戻り値": { "points": "座席0〜3の最終点数（4つの整数）" },
    #   "エラー": { "ValueError": "座席の組が台帳の4つの異なる AI でない、または知らないルール" }
    # }
    def play(match: MatchSpec) -> tuple[int, ...]:
        check_group(registry, match.seats)
        policies = []
        for name in match.seats:
            if name not in loaded:
                loaded[name] = load_policy(registry.entries[name].spec)
            policies.append(loaded[name])
        return run_hanchan(match.seed, policies, rules=preset(match.rules))

    return play
