"""半荘を、4家の AI（判断関数）で最後まで回す。

局は round_runner.run_round で回し、局の結果は settle で精算し、親・本場・供託・終局は
hanchan.advance で進める。終局したら standings で最終点数を出す。
設計: docs/features/hanchan.md（段階 4）
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from mahjong.hand import waits
from mahjong.hanchan import (
    RETURN_POINTS,
    SEAT_COUNT,
    START_POINTS,
    HanchanState,
    advance,
    round_wind,
    standings,
    start_hanchan,
)
from mahjong.reference import RoundState, ron_score, tsumo_score
from mahjong.round_runner import run_round
from mahjong.rules import DEFAULT_RULES, RuleSet
from mahjong.settlement import Settlement, settle

# 半荘1回あたりに回す局の数の上限（無限に回らないための安全装置。本場の連続などで超えないように大きく取る）
MAX_ROUNDS_PER_HANCHAN = 200
# 牌の種類の数
KIND_COUNT = 34


# JSON-like comment
# {
#   "責務": { "RoundLog": "半荘の中の1局の結果（親、本場、和了した家）を保持する" },
#   "フィールド": {
#     "dealer": "その局の親の座席",
#     "honba": "その局の本場の数",
#     "winners": "和了した家の座席の列（流局なら空）"
#   }
# }
@dataclass(frozen=True)
class RoundLog:
    dealer: int
    honba: int
    winners: tuple[int, ...]


# JSON-like comment
# {
#   "責務": { "HanchanResult": "半荘の結果（最終点数、局数、各局の結果）を保持する" },
#   "フィールド": {
#     "points": "座席0〜3の最終点数（残った供託を1位に加えた後）",
#     "rounds": "回した局の列（連荘も1局として数える、順番どおり）"
#   }
# }
@dataclass(frozen=True)
class HanchanResult:
    points: tuple[int, ...]
    rounds: tuple[RoundLog, ...]


# JSON-like comment
# {
#   "責務": { "_round_seed": "半荘のシードと局の通し番号から、その局の牌山のシードを決める" },
#   "処理": ["半荘のシードに、局の通し番号を足した値を、32ビットに収める（同じ入力なら同じ値）"],
#   "引数": {
#     "seed": "半荘のシード",
#     "played": "この半荘で既に回した局の数（0から。本場の連続も1局として数える）"
#   },
#   "戻り値": { "seed": "局の牌山のシード（32ビット）" }
# }
def _round_seed(seed: int, played: int) -> int:
    return (seed * 1_000_003 + played) % (2**32)


# JSON-like comment
# {
#   "責務": { "_hand_counts": "手牌（牌の種類の列）から、種類ごとの枚数の列を作る" },
#   "処理": ["長さ34の列を0で作り、手牌の各牌の種類の枚数を数える"],
#   "引数": { "hand": "手牌の牌の種類の列（重複あり）" },
#   "戻り値": { "counts": "種類ごとの枚数（長さ34）" }
# }
def _hand_counts(hand: tuple[int, ...]) -> list[int]:
    counts = [0] * KIND_COUNT
    for kind in hand:
        counts[kind] += 1
    return counts


# JSON-like comment
# {
#   "責務": { "_settle_round": "終局した1局の結果を、点棒の精算と、親・本場の進行の入力にする" },
#   "処理": [
#     "和了なら、和了した家ごとの点数を求める（ツモは tsumo_score、ロンは ron_score）",
#     "流局（流し満貫を含む）なら、点数は使わない",
#     "手牌の枚数の列と副露から、settle で精算する（本場と親は半荘の状態の値）",
#     "親が和了したか、流局で親が聴牌していたかを求める（advance の入力）"
#   ],
#   "引数": {
#     "state": "終局した局の状態（result が設定済み）",
#     "hanchan": "局の開始時点の半荘の状態（親・本場・供託・持ち点を使う）"
#   },
#   "戻り値": {
#     "settlement": "精算の結果（持ち点と供託）",
#     "draw": "流局か",
#     "winner_is_dealer": "親が和了したか（流局なら None）",
#     "dealer_tenpai": "親が聴牌していたか（流局の連荘の判定に使う）"
#   },
#   "エラー": { "ValueError": "局の結果がない（settle が出す）" },
#   "副作用": { "なし": "引数を変えない" }
# }
def _settle_round(state: RoundState, hanchan: HanchanState) -> tuple[Settlement, bool, bool | None, bool]:
    result = state.result
    dealer = hanchan.dealer
    hand_counts = [_hand_counts(hand) for hand in state.hands]
    dealer_tenpai = bool(waits(hand_counts[dealer], state.melds[dealer]))

    scores: dict = {}
    winner_is_dealer: bool | None = None
    draw = False
    if result[0] == "tsumo":
        winner = result[1]
        scores = {winner: tsumo_score(state)}
        winner_is_dealer = winner == dealer
    elif result[0] == "ron":
        winners = result[1]
        scores = {seat: ron_score(state, seat) for seat in winners}
        winner_is_dealer = dealer in winners
    else:
        # 流局と流し満貫は、どちらも流局として扱う（点数は使わない）
        draw = True

    settlement = settle(
        result, hand_counts, state.riichi, scores, hanchan.points, hanchan.pot,
        melds=state.melds, dealer=dealer, honba=hanchan.honba,
    )
    return settlement, draw, winner_is_dealer, dealer_tenpai


# JSON-like comment
# {
#   "責務": { "run_hanchan": "半荘を、局の連続として最後まで回し、4家の最終点数を返す" },
#   "処理": [
#     "半荘の開始状態を作り、局の通し番号 0 から順に局を回す",
#     "各局は run_round で回し、結果を _settle_round で精算し、advance で親・本場・供託・終局を進める",
#     "局のシードは、半荘のシードと通し番号から決める（同じシードなら同じ結果）",
#     "終局したら standings で順位と最終点数を出し、点数の列を返す"
#   ],
#   "引数": {
#     "seed": "半荘のシード（局のシードの元になる）",
#     "policies": "座席0〜3の AI の関数（状態ビューを受け取り、行動の辞書を返す）",
#     "length": "半荘の長さ（east は東風戦、south は東南戦）",
#     "start_points": "開始点",
#     "rules": "局のルールの設定（既定は DEFAULT_RULES）"
#   },
#   "戻り値": { "result": "HanchanResult。最終点数（残った供託を1位に加えた後。合計は 開始点 × 4）と、回した局の列" } },
#   "エラー": {
#     "ValueError": "AI が4家分でない、半荘の長さが不正",
#     "RuntimeError": "局の数が上限（MAX_ROUNDS_PER_HANCHAN）を超えても終局しなかった",
#     "IllegalDecision": "AI が合法でない行動を返した（run_round が送り出す）"
#   },
#   "副作用": { "なし": "AI の関数を呼ぶ（AI の中の副作用は、その AI の責任）" },
#   "補足": [
#     "供託（立直棒）は、局の精算から次の局へ持ち越す（advance が pot を持つ）。半荘をまたぐ持ち越しはしない",
#     "終局時に残った供託は、standings が1位の点数に加える"
#   ]
# }
def run_hanchan(
    seed: int,
    policies: Sequence[Callable],
    length: str = "south",
    start_points: int = START_POINTS,
    rules: RuleSet = DEFAULT_RULES,
) -> HanchanResult:
    if len(policies) != SEAT_COUNT:
        raise ValueError(f"AI は4家分が必要（今は {len(policies)} 家）")
    state = start_hanchan(length, start_points)
    logs: list[RoundLog] = []
    for played in range(MAX_ROUNDS_PER_HANCHAN):
        round_state = run_round(
            _round_seed(seed, played), list(policies), rules,
            dealer=state.dealer, round_wind=round_wind(state.round_index),
        )
        settlement, draw, winner_is_dealer, dealer_tenpai = _settle_round(round_state, state)
        logs.append(RoundLog(state.dealer, state.honba, tuple(settlement.winners)))
        state = advance(
            state, settlement=settlement, dealer_tenpai=dealer_tenpai,
            winner_is_dealer=winner_is_dealer, draw=draw,
        )
        if state.finished:
            rows = standings(state, RETURN_POINTS, start_points)
            points = tuple(final for _seat, _rank, final, _score in rows)
            return HanchanResult(points, tuple(logs))
    raise RuntimeError(f"局の数の上限 {MAX_ROUNDS_PER_HANCHAN} を超えても、半荘が終わらなかった")
