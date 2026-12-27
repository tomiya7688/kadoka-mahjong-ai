"""学習の前後の重みを比べて、更新を採用するかどうかを決める純粋関数を置く。

判定は平均順位（小さいほど良い）だけで行う。改善した更新だけ採用し、改善しなければ元の重みに戻す。
設計の根拠: ADR-0027（将棋リポジトリの採用判定を参考にした）
"""

import math

ADOPT = "adopt"
REJECT = "reject"


# JSON-like comment
# {
#   "責務": { "_check_number": "値が有限の実数（bool を除く）であることを確かめる" },
#   "処理": [
#     "bool は数ではないとして ValueError にする",
#     "int と float 以外の型は ValueError にする",
#     "nan と無限大は ValueError にする"
#   ],
#   "引数": {
#     "value": "検査する値",
#     "name": "エラーメッセージに出す引数名"
#   },
#   "戻り値": { "value": "検査を通った値（そのまま返す）" },
#   "エラー": { "ValueError": "数値でない、bool、有限でない値のいずれかの時" },
#   "補足": ["型の判定は isinstance で行い、bool は int の部分型なので別に弾く"]
# }
def _check_number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数値である必要があります: {value!r}")
    if not math.isfinite(value):
        raise ValueError(f"{name} は有限の数値である必要があります: {value!r}")
    return value


# JSON-like comment
# {
#   "責務": { "decide_adoption": "学習の前後の平均順位から、更新を採用するか（adopt）棄却するか（reject）を決める" },
#   "処理": [
#     "before_average_rank と after_average_rank が有限の数値かを検査する",
#     "min_gain が有限の数値で、負でないかを検査する",
#     "改善量（before - after）を求める",
#     "改善量が 0 より大きく、かつ min_gain 以上なら adopt を返す",
#     "それ以外（悪化・同値・改善不足）は reject を返す"
#   ],
#   "引数": {
#     "before_average_rank": "学習前の重みの平均順位（小さいほど良い）",
#     "after_average_rank": "学習後の重みの平均順位（小さいほど良い）",
#     "min_gain": "採用に必要な最小の改善量。0 以上。省略時は 0.0"
#   },
#   "戻り値": { "decision": "\"adopt\" か \"reject\"" },
#   "エラー": {
#     "ValueError": "いずれかの引数が数値でない、bool、有限でない、または min_gain が負の時"
#   },
#   "補足": [
#     "同値（改善量 0）は min_gain が 0 でも reject にする（改善していないため）",
#     "改善量がちょうど min_gain の時は adopt にする（境界は含む）",
#     "副作用はない（重みの保存や復元は呼び出し側が行う）"
#   ]
# }
def decide_adoption(
    before_average_rank: float,
    after_average_rank: float,
    min_gain: float = 0.0,
) -> str:
    before = _check_number(before_average_rank, "before_average_rank")
    after = _check_number(after_average_rank, "after_average_rank")
    gain_threshold = _check_number(min_gain, "min_gain")
    if gain_threshold < 0:
        raise ValueError(f"min_gain は 0 以上である必要があります: {min_gain!r}")

    # 改善量。正なら after が before より小さい（順位が良くなった）
    gain = before - after
    if gain > 0 and gain >= gain_threshold:
        return ADOPT
    return REJECT
