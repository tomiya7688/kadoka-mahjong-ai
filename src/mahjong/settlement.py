"""局の精算（点棒の移動）。和了の支払い、立直棒と供託、流局の聴牌料を計算する。

参照経路と対戦経路の両方がこの関数を使い、同じ結果になることを差分検証で確かめる。
"""

from dataclasses import dataclass

from mahjong.hand import waits
from mahjong.nagashi import nagashi_payments

# 本場1本あたりの支払い（ロンは放銃者が3本分、ツモは各家が1本分ずつ払う）
HONBA_POINTS = 100

# 立直棒の点数（立直の宣言のたびに1000点を供託する）
RIICHI_DEPOSIT = 1000
# 流局の聴牌料の合計（聴牌者と不聴者で分ける。採用ルールの荒牌平局）
NOTEN_TOTAL = 3000
# 家の数
SEAT_COUNT = 4


@dataclass(frozen=True)
class Settlement:
    # JSON-like comment
    # {
    #   "責務": { "Settlement": "局の精算の結果（家ごとの持ち点と供託）を保持する" },
    #   "フィールド": {
    #     "points": "家ごとの持ち点（精算後）",
    #     "pot": "供託の点数（精算後。次の局の和了者が受け取る）",
    #     "winners": "和了した家の座席の列（流局なら空）"
    #   }
    # }
    points: tuple[int, ...]
    pot: int
    winners: tuple[int, ...]


# JSON-like comment
# {
#   "責務": { "settle": "局の結果から、家ごとの持ち点と供託を精算する" },
#   "処理": [
#     "立直をした家から立直棒を受け取り、供託に加える",
#     "ツモなら、支払いの内訳どおりに他家から受け取る",
#     "ロンなら、放銃者から和了点数を受け取る（2家のロンはそれぞれ）",
#     "供託は和了者が受け取る（2家のロンは最初の和了者）",
#     "流局なら、聴牌者と不聴者の間で聴牌料を移す（3000点を分け合う）",
#     "和了なら本場を加える（ロンは放銃者が300点 × 本場、ツモは各家が100点 × 本場）"
#   ],
#   "引数": {
#     "result": "局の結果（(\"tsumo\", 和了した家)、(\"ron\", 和了した家の列, 捨てた家)、(\"ryukyoku\",)）",
#     "hand_counts": "家ごとの手牌の枚数（流局の聴牌判定に使う。長さ34の列を4つ）",
#     "riichi": "家ごとの立直の状態",
#     "scores": "和了した家ごとの点数（Score の辞書）",
#     "points": "精算前の家ごとの持ち点",
#     "pot": "精算前の供託",
#     "melds": "家ごとの副露の列（流局の聴牌判定に使う。省略時は副露なし）",
#     "dealer": "親の座席（既定は0。ツモの支払いの親に使う）",
#     "honba": "本場の数（既定は0。流局では払わない）"
#   },
#   "戻り値": { "settlement": "精算の結果" },
#   "エラー": { "ValueError": "局の結果がない、または和了の点数が足りない" },
#   "副作用": { "なし": "引数を変えず、新しい値を返す" },
#   "補足": ["持ち点の合計と供託の合計は、精算の前後で変わらない"]
# }
def settle(result, hand_counts, riichi, scores, points, pot, melds=None, dealer: int = 0,
           honba: int = 0) -> Settlement:
    if result is None:
        raise ValueError("局の結果がありません")
    pts = list(points)
    # 立直をした家は立直棒を供託に出す
    deposits = sum(1 for flag in riichi if flag)
    for seat, flag in enumerate(riichi):
        if flag:
            pts[seat] -= RIICHI_DEPOSIT
    pot_total = pot + deposits * RIICHI_DEPOSIT

    # 流し満貫は、他家からの満貫の自摸と同じ支払いをし、その後に流局の聴牌料を精算する
    if result[0] == "nagashi":
        for seat in result[1]:
            for payer, amount in nagashi_payments(seat, dealer):
                pts[payer] -= amount
                pts[seat] += amount
        result = ("ryukyoku",)

    kind = result[0]
    if kind == "tsumo":
        winner = result[1]
        score = _need(scores, winner)
        # 本場の分は、払う家ごとに加える（ツモは各家が本場1本分ずつ払う）
        for who, amount in _tsumo_payers(score, winner, dealer):
            pts[who] -= amount + HONBA_POINTS * honba
            pts[winner] += amount + HONBA_POINTS * honba
        pts[winner] += pot_total
        return Settlement(points=tuple(pts), pot=0, winners=(winner,))

    if kind == "ron":
        winners, discarder = result[1], result[2]
        # ロンの本場は、放銃者が和了者ごとに3本分（300点 × 本場）を払う
        honba_bonus = HONBA_POINTS * 3 * honba
        for seat in winners:
            score = _need(scores, seat)
            pts[seat] += score.total + honba_bonus
            pts[discarder] -= score.total + honba_bonus
        # 供託は、最初の和了者が受け取る
        pts[winners[0]] += pot_total
        return Settlement(points=tuple(pts), pot=0, winners=tuple(winners))

    # 流局: 聴牌者は3000点を分け合い、不聴者が同じ額を支払う
    all_melds = melds if melds is not None else [()] * SEAT_COUNT
    tenpai = [seat for seat in range(SEAT_COUNT) if waits(hand_counts[seat], all_melds[seat])]
    n = len(tenpai)
    if 0 < n < SEAT_COUNT:
        receive = NOTEN_TOTAL // n
        pay = NOTEN_TOTAL // (SEAT_COUNT - n)
        for seat in range(SEAT_COUNT):
            if seat in tenpai:
                pts[seat] += receive
            else:
                pts[seat] -= pay
    return Settlement(points=tuple(pts), pot=pot_total, winners=())


# JSON-like comment
# {
#   "責務": { "_tsumo_payers": "ツモ和了の支払いを、支払う家と金額の列にする" },
#   "処理": ["親が和了したなら、他の3家が子の支払いを払う", "子が和了したなら、親が親の支払いを、他の子が子の支払いを払う"],
#   "引数": { "score": "和了の点数", "winner": "和了した家" },
#   "戻り値": { "payers": "(支払う家, 金額) の列" }
# }
def _tsumo_payers(score, winner: int, dealer: int = 0):
    payments = dict(score.payments)
    if winner == dealer:
        child = payments["child"]
        return [(seat, child) for seat in range(SEAT_COUNT) if seat != winner]
    dealer_pay = payments["dealer"]
    child = payments["child"]
    return [(seat, dealer_pay if seat == dealer else child) for seat in range(SEAT_COUNT) if seat != winner]


# JSON-like comment
# {
#   "責務": { "_need": "和了した家の点数を取り出し、無ければ例外にする" },
#   "引数": { "scores": "和了した家ごとの点数", "seat": "和了した家" },
#   "戻り値": { "score": "点数" },
#   "エラー": { "ValueError": "その家の点数がない" }
# }
def _need(scores, seat: int):
    if seat not in scores or scores[seat] is None:
        raise ValueError(f"和了の点数がありません: 座席{seat}")
    return scores[seat]
