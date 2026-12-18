"""UCB1 による行動の選択（探索の部品）。

行動ごとの報酬の合計と試行回数を受け取り、次に試す行動を一つ返す。乱数は使わず、同じ入力には必ず同じ結果を返す。
"""

import math

# 探索の既定の係数（UCB1 の標準値の近似）
DEFAULT_EXPLORATION_C = 1.41


# JSON-like comment
# {
#   "責務": { "ucb1_choose": "行動ごとの報酬の統計から、UCB1の式で次に試す行動の識別子を一つ選ぶ" },
#   "処理": [
#     "統計が空、全体の試行回数が0以下、係数が負、報酬が有限でない場合は ValueError にする",
#     "試行回数が0の行動があれば、識別子の並び順で最初のものを返す（未試行を優先）",
#     "それ以外は、平均報酬 + c * sqrt(ln(total) / 回数) が最大の行動を返す",
#     "同点は識別子の並び順で最初のものを返す"
#   ],
#   "引数": {
#     "stats": "行動の識別子から (合計の報酬, 試行回数) への辞書",
#     "total": "全体の試行回数（1以上の整数）",
#     "c": "探索の係数（0以上の実数）"
#   },
#   "戻り値": { "action": "選ばれた行動の識別子" },
#   "副作用": { "stats": "変更しない", "乱数": "使わない" },
#   "エラー": { "ValueError": "統計が空、total が0以下、c が負、報酬が有限でない場合" },
#   "補足": [
#     "試行回数が0の行動は、平均報酬と探索項を計算できないため先に扱う",
#     "total が1のとき ln(1) は0となり、探索項は0になる"
#   ]
# }
def ucb1_choose(stats: dict[str, tuple[float, int]], total: int, c: float = DEFAULT_EXPLORATION_C) -> str:
    # 空の統計からは選べないため、エラーにする
    if not stats:
        raise ValueError("stats が空です")
    # 全体の試行回数は正の整数でなければ ln が定義できない
    if total <= 0:
        raise ValueError("total は1以上である必要があります")
    # 探索の係数が負だと、探索項の意味が崩れるためエラーにする
    if c < 0:
        raise ValueError("c は0以上である必要があります")
    # 報酬の合計が有限でなければ、平均と比較が正しくできないためエラーにする
    for action in sorted(stats):
        reward_sum, _ = stats[action]
        if not math.isfinite(reward_sum):
            raise ValueError(f"報酬が有限ではありません: {action}")
    # 並び順で並べて、未試行の行動があれば最初のものを返す
    ordered = sorted(stats)
    for action in ordered:
        if stats[action][1] <= 0:
            return action
    # 各行動の UCB1 の値を計算し、同点は並び順が先のものを残す（厳密に大きい時だけ更新する）
    best_action = ordered[0]
    best_value = -math.inf
    log_total = math.log(total)
    for action in ordered:
        reward_sum, count = stats[action]
        value = reward_sum / count + c * math.sqrt(log_total / count)
        if value > best_value:
            best_value = value
            best_action = action
    return best_action
