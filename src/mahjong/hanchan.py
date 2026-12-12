"""半荘の進行（親の移動、連荘、本場、供託、終局、トビ、延長、順位、ウマとオカ）。

純粋な状態遷移だけを持ち、副作用はない。局の精算は settlement.py が行い、その結果をここで取り込む。
"""

from dataclasses import dataclass, replace

# 半荘の長さごとの最後の局の番号（0始まり）
LAST_ROUND = {"east": 3, "south": 7}
# 返し点、開始点（暫定の既定値）
RETURN_POINTS = 30000
START_POINTS = 25000
# ウマ（千点単位。1位から4位の順。暫定の既定値）
UMA = (20, 10, -10, -20)
# 家の数
SEAT_COUNT = 4


@dataclass(frozen=True)
class HanchanState:
    # JSON-like comment
    # {
    #   "責務": { "HanchanState": "半荘の進行状態を保持する" },
    #   "フィールド": {
    #     "length": "半荘の長さ（east は東風戦、south は東南戦）",
    #     "round_index": "局の番号（0始まり。東風戦の最後は3、東南戦の最後は7）",
    #     "dealer": "今の局の親の座席（0から3）",
    #     "honba": "本場の数",
    #     "pot": "供託の点数",
    #     "points": "家ごとの持ち点",
    #     "finished": "半荘が終わったか",
    #     "extension_used": "延長局に入ったか"
    #   }
    # }
    length: str
    round_index: int
    dealer: int
    honba: int
    pot: int
    points: tuple[int, ...]
    finished: bool
    extension_used: bool


# JSON-like comment
# {
#   "責務": { "start_hanchan": "半荘の開始状態を作る" },
#   "処理": ["親0、局の番号0、本場0、供託0にし、持ち点を開始点×4にする"],
#   "引数": { "length": "半荘の長さ（east または south）", "start_points": "開始点" },
#   "戻り値": { "state": "開始状態" },
#   "エラー": { "ValueError": "半荘の長さが不正" },
#   "副作用": { "なし": "新しい値を返す" }
# }
def start_hanchan(length: str = "south", start_points: int = START_POINTS) -> HanchanState:
    if length not in LAST_ROUND:
        raise ValueError(f"半荘の長さが不正です: {length}")
    return HanchanState(length, 0, 0, 0, 0, (start_points,) * SEAT_COUNT, False, False)


# JSON-like comment
# {
#   "責務": { "round_wind": "局の番号から場風を求める" },
#   "引数": { "round_index": "局の番号（0始まり）" },
#   "戻り値": { "wind": "場風（0東、1南、2西、3北）" },
#   "エラー": { "ValueError": "局の番号が負" }
# }
def round_wind(round_index: int) -> int:
    if round_index < 0:
        raise ValueError("局の番号が負です")
    return round_index // 4


# JSON-like comment
# {
#   "責務": { "advance": "1局の精算結果を取り込み、次の局（または終局）の状態を返す" },
#   "処理": [
#     "持ち点と供託を精算結果で置き換える",
#     "トビ（0点未満の家がある）なら終局にする",
#     "親の和了は連荘で本場1、子の和了は親が移って本場0",
#     "流局は、親が聴牌なら連荘、不聴なら親が移り、どちらも本場に1を足す",
#     "局の番号は、親が移った時だけ1増やす",
#     "最後の局の後は、親がトップで返し点以上なら終局、それ以外は延長局を1局行う（局の番号は最後+1）",
#     "延長局の後は、終局にする"
#   ],
#   "引数": {
#     "state": "今の状態",
#     "settlement": "今局の精算結果（持ち点と供託を取り込む）",
#     "dealer_tenpai": "流局で親が聴牌していたか（和了では見ない）",
#     "winner_is_dealer": "親が和了したか（和了の時に必須。流局では None）",
#     "draw": "流局か"
#   },
#   "戻り値": { "state": "次の状態" },
#   "エラー": { "ValueError": "終局済み、親の座席が不正、持ち点の数が不正、和了で winner_is_dealer が None" },
#   "副作用": { "なし": "引数を変えず、新しい値を返す" },
#   "補足": ["トップの同点は座席番号の小さい方", "延長局を行う時は extension_used を True にする"]
# }
def advance(state: HanchanState, *, settlement, dealer_tenpai: bool,
            winner_is_dealer: bool | None, draw: bool) -> HanchanState:
    if state.finished:
        raise ValueError("半荘は終了しています")
    if not 0 <= state.dealer < SEAT_COUNT:
        raise ValueError(f"親の座席が不正です: {state.dealer}")
    if len(settlement.points) != SEAT_COUNT:
        raise ValueError("持ち点は4家分が必要です")
    if not draw and winner_is_dealer is None:
        raise ValueError("和了では winner_is_dealer が必要です")

    # 精算の結果を取り込む
    points = tuple(settlement.points)
    pot = settlement.pot
    bust = any(p < 0 for p in points)

    # 次局の親と本場を表どおりに決める
    if draw:
        moved = not dealer_tenpai
        honba = state.honba + 1
    elif winner_is_dealer:
        moved = False
        honba = 1
    else:
        moved = True
        honba = 0
    dealer = (state.dealer + 1) % SEAT_COUNT if moved else state.dealer
    round_index = state.round_index + (1 if moved else 0)

    finished = bust
    extension_used = state.extension_used
    if not finished:
        if state.extension_used:
            # 延長局の後は、トビ以外を見ずに終局
            finished = True
        elif state.round_index == LAST_ROUND[state.length]:
            top = max(range(SEAT_COUNT), key=lambda s: (points[s], -s))
            if top == state.dealer and points[top] >= RETURN_POINTS:
                finished = True
            else:
                # 延長局を1局行う（局の番号は親の移動に関係なく最後+1）
                round_index = LAST_ROUND[state.length] + 1
                extension_used = True
    return replace(state, round_index=round_index, dealer=dealer, honba=honba, pot=pot,
                   points=points, finished=finished, extension_used=extension_used)


# JSON-like comment
# {
#   "責務": { "standings": "終局した半荘の順位と最終得点を求める" },
#   "処理": [
#     "持ち点の大きい順（同点は座席番号の小さい方が上）に順位を付ける",
#     "残った供託を1位の点数に加える（状態は変えない）",
#     "得点 = (点数 - 返し点) + ウマ×1000 + （1位のみ）オカ（(返し点 - 開始点)×4）"
#   ],
#   "引数": { "state": "終局した状態", "return_points": "返し点", "start_points": "開始点", "uma": "ウマ（千点単位、1位から4位）" },
#   "戻り値": { "rows": "(座席, 順位, 最終点数, 得点) の列（座席順）。得点の合計は0" },
#   "エラー": { "ValueError": "終局していない、またはウマの数が不正" },
#   "副作用": { "なし": "state を変えない" }
# }
def standings(state: HanchanState, return_points: int = RETURN_POINTS,
              start_points: int = START_POINTS, uma: tuple[int, ...] = UMA
              ) -> list[tuple[int, int, int, int]]:
    if not state.finished:
        raise ValueError("半荘が終了していません")
    if len(uma) != SEAT_COUNT or len(state.points) != SEAT_COUNT:
        raise ValueError("ウマと持ち点は4家分が必要です")
    order = sorted(range(SEAT_COUNT), key=lambda s: (-state.points[s], s))
    oka = (return_points - start_points) * SEAT_COUNT
    rows = []
    for seat in range(SEAT_COUNT):
        rank = order.index(seat) + 1
        final = state.points[seat] + (state.pot if rank == 1 else 0)
        score = (final - return_points) + uma[rank - 1] * 1000 + (oka if rank == 1 else 0)
        rows.append((seat, rank, final, score))
    return rows
