"""1局を、4家の AI（判断関数）で最後まで回す。

各家の判断（自摸和了、打牌、ロン、副露、見送り）を、利用者の AI（ai_api の関数）に任せる。
判断は、その家の視点の状態ビュー（StateView）から作り、合法な行動だけを受け付ける。
設計: docs/features/ai-interface.md、docs/features/game-engine.md
"""

from mahjong.ai_api import checked_decision
from mahjong.reference import RoundState, play_turn, start_round
from mahjong.rules import DEFAULT_RULES, RuleSet
from mahjong.state_view import build_view

# 1局の手番の上限（無限に回らないための安全装置）
MAX_STEPS_PER_ROUND = 1000


# JSON-like comment
# {
#   "責務": { "run_round": "1局を、4家の AI で、結果が出るまで回す" },
#   "処理": [
#     "局の状態を、シードから作る",
#     "手番ごとに、play_turn へ判断関数を渡して1手番を進める",
#     "判断関数は、行動する家の視点の状態ビューを作り、その家の AI に行動を選ばせる",
#     "AI の行動が合法でなければ、例外にして止める（既定の行動で続けない）",
#     "結果（和了、流局など）が出たら、その局の状態を返す"
#   ],
#   "引数": {
#     "seed": "牌山を作る乱数の種",
#     "policies": "座席0〜3の AI の関数（状態ビューを受け取り、行動の辞書を返す）",
#     "rules": "ルールの設定（既定は DEFAULT_RULES）"
#   },
#   "戻り値": { "state": "結果の入った局の状態（state.result が設定されている）" },
#   "エラー": {
#     "IllegalDecision": "AI が合法でない行動を返した",
#     "RuntimeError": "手番を進めても結果が出ない（手数の上限を超えた）"
#   },
#   "副作用": "AI の関数を呼び出す（AI の中の副作用は、その AI の責任）"
# }
def run_round(seed: int, policies: list, rules: RuleSet = DEFAULT_RULES, dealer: int = 0,
              round_wind: int = 0) -> RoundState:
    if len(policies) != 4:
        raise ValueError(f"AI は4家分が必要（今は {len(policies)} 家）")

    def decide(state: RoundState, seat: int, discarder: int | None) -> dict:
        # 行動する家の視点で状態ビューを作り、その家の AI に選ばせる
        return checked_decision(policies[seat], build_view(state, seat, discarder))

    state = start_round(seed, rules, dealer, round_wind)
    for _ in range(MAX_STEPS_PER_ROUND):
        if state.result is not None:
            return state
        state, _event = play_turn(state, decide)
    raise RuntimeError(f"手数の上限 {MAX_STEPS_PER_ROUND} を超えても、局が終わらなかった")
