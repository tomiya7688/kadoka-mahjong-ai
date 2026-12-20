"""対局記録から、AI の名前ごとの平均順位を求める純粋関数を置く。学習の適応度の材料に使う。

順位（ranks）が無い記録は無視し、0として数えない。
設計: docs/features/ai-league.md
"""

from typing import Iterable

from mahjong_app.league import MatchRecord


# JSON-like comment
# {
#   "責務": { "average_ranks": "対局記録の列から、AI の名前ごとの平均順位（1が1位）を求める" },
#   "処理": [
#     "記録ごとに、順位（ranks）が無ければその記録を飛ばす",
#     "座席ごとに、座っていた AI の名前へ順位を積む",
#     "名前ごとに順位の合計と件数から平均を出す"
#   ],
#   "引数": { "records": "対局記録（MatchRecord）の列" },
#   "戻り値": { "averages": "AI の名前から平均順位（float）への辞書。記録が無ければ空の辞書" },
#   "補足": [
#     "順位が無い記録は無視する（黙って0にしない）",
#     "同じ AI が複数の席に座った場合は、全ての席の順位を平均する"
#   ]
# }
def average_ranks(records: Iterable[MatchRecord]) -> dict[str, float]:
    totals: dict[str, int] = {}
    counts: dict[str, int] = {}
    for record in records:
        if record.ranks is None:
            continue
        for seat, name in enumerate(record.match.seats):
            rank = record.ranks[seat]
            totals[name] = totals.get(name, 0) + rank
            counts[name] = counts.get(name, 0) + 1
    return {name: totals[name] / counts[name] for name in totals}
