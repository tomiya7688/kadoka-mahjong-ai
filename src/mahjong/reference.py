"""参照経路: 不変な状態で局を進める。規則を読みやすく書き、検証の基準にする。

行動を適用するたびに新しい RoundState を返す。状態を書き換えない。
"""

from dataclasses import dataclass, replace

from mahjong.agari import is_agari
from mahjong.dora import count_dora
from mahjong.policy import choose_discard
from mahjong.ron import ron_check, ron_points
from mahjong.scoring import Score, score_hand, tsumo_context
from mahjong.tiles import KIND_COUNT
from mahjong.wall import DEAD_WALL_SIZE, build_wall

# 配牌の枚数（1家あたり）
HAND_SIZE = 13
# 家の数
SEAT_COUNT = 4


# JSON-like comment
# {
#   "責務": { "IllegalAction": "規則に反する行動が指定されたことを表す" },
#   "補足": ["例外が起きても、状態は変わらない"]
# }
class IllegalAction(Exception):
    """規則に反する行動を、状態を変えずに拒否するための例外。"""


# JSON-like comment
# {
#   "責務": { "RoundState": "局の進行に必要な状態を、変更しない値として保持する" },
#   "フィールド": {
#     "wall": "牌山。先頭から順に引く牌の種類の列（王牌を含む）",
#     "hands": "家ごとの手牌（牌の種類の昇順タプル）",
#     "discards": "家ごとの捨て牌（捨てた順）",
#     "turn": "現在の手番の家（0〜3）",
#     "draw_pos": "次に引く牌の位置",
#     "last_draw": "直前のツモ牌の種類。打牌の後と配牌直後は None",
#     "riichi": "家ごとの立直の状態",
#     "result": "局の結果。進行中は None。(\"tsumo\", 和了した家)、(\"ron\", ロンした家の列, 捨てた家)、(\"ryukyoku\",) のいずれか"
#   },
#   "補足": ["状態は不変のため、行動の適用は新しい値を返す"]
# }
@dataclass(frozen=True)
class RoundState:
    wall: tuple[int, ...]
    hands: tuple[tuple[int, ...], ...]
    discards: tuple[tuple[int, ...], ...]
    turn: int
    draw_pos: int
    last_draw: int | None = None
    riichi: tuple[bool, ...] = (False,) * SEAT_COUNT
    result: tuple | None = None
    passed: tuple[bool, ...] = (False,) * SEAT_COUNT


# JSON-like comment
# {
#   "責務": { "start_round": "シードから配牌済みの局の初期状態を作る" },
#   "処理": ["牌山を作る", "各家に13枚ずつ配る", "手番を親（0番）にする"],
#   "引数": { "seed": "牌山を作るシード" },
#   "戻り値": { "state": "配牌直後の局の状態" },
#   "補足": ["親は最初のツモで14枚目を引く"]
# }
def start_round(seed: int) -> RoundState:
    # 牌山を作り、先頭から13枚ずつ配る
    wall = build_wall(seed)
    hands = tuple(
        tuple(sorted(wall[seat * HAND_SIZE:(seat + 1) * HAND_SIZE]))
        for seat in range(SEAT_COUNT)
    )
    # 配った分だけ山の位置を進める
    return RoundState(
        wall=wall,
        hands=hands,
        discards=tuple(() for _ in range(SEAT_COUNT)),
        turn=0,
        draw_pos=HAND_SIZE * SEAT_COUNT,
    )


# JSON-like comment
# {
#   "責務": { "draw": "現在の手番の家が山から1枚引く" },
#   "処理": ["王牌を除いた山が残っているか確かめる", "次の牌を手牌に加える"],
#   "引数": { "state": "現在の局の状態" },
#   "戻り値": { "state": "ツモ後の状態", "tile": "引いた牌の種類。山が尽きていれば None" },
#   "補足": ["山が尽きている場合は、状態を変えずに None を返す（流局の判定に使う）"]
# }
def draw(state: RoundState) -> tuple[RoundState, int | None]:
    # 王牌を除いた山が尽きていれば引けない
    live_end = len(state.wall) - DEAD_WALL_SIZE
    if state.draw_pos >= live_end:
        return state, None
    # 引いた牌を手牌に加えて、昇順を保つ
    tile = state.wall[state.draw_pos]
    hands = list(state.hands)
    hands[state.turn] = tuple(sorted(hands[state.turn] + (tile,)))
    new_state = RoundState(
        wall=state.wall,
        hands=tuple(hands),
        discards=state.discards,
        turn=state.turn,
        draw_pos=state.draw_pos + 1,
        last_draw=tile,
        riichi=state.riichi,
        passed=state.passed,
    )
    return new_state, tile


# JSON-like comment
# {
#   "責務": { "discard": "現在の手番の家が、手牌から1枚捨てる（立直を宣言する場合を含む）" },
#   "処理": ["手牌にその牌があるか確かめる", "手牌から1枚取り除く", "捨て牌に加える", "立直を宣言するなら、その家の立直を真にする", "手番を次の家に進める"],
#   "引数": {
#     "state": "現在の局の状態",
#     "kind": "捨てる牌の種類",
#     "declare_riichi": "この打牌で立直を宣言するなら真"
#   },
#   "戻り値": { "state": "打牌後の状態" },
#   "エラー": { "IllegalAction": "手牌にその牌がない" }
# }
def discard(state: RoundState, kind: int, declare_riichi: bool = False) -> RoundState:
    # 手牌にない牌は捨てられない
    hand = list(state.hands[state.turn])
    if kind not in hand:
        raise IllegalAction(f"手牌にない牌は捨てられません: {kind}")
    # 同じ種類が複数あっても、1枚だけ取り除く
    hand.remove(kind)
    hands = list(state.hands)
    hands[state.turn] = tuple(hand)
    discards = list(state.discards)
    discards[state.turn] = discards[state.turn] + (kind,)
    riichi = list(state.riichi)
    if declare_riichi:
        riichi[state.turn] = True
    # 同巡の見逃しは自分の打牌で解除する（立直中の見逃しは局の終わりまで続く）
    passed = list(state.passed)
    if not riichi[state.turn]:
        passed[state.turn] = False
    return RoundState(
        wall=state.wall,
        hands=tuple(hands),
        discards=tuple(discards),
        turn=(state.turn + 1) % SEAT_COUNT,
        draw_pos=state.draw_pos,
        last_draw=None,
        riichi=tuple(riichi),
        passed=tuple(passed),
    )


# JSON-like comment
# {
#   "責務": { "play_turn": "現在の手番の家が、ツモして和了するか、打牌する。打牌には他家のロンの判定を含む" },
#   "処理": [
#     "ツモする。山が尽きていれば流局とする",
#     "和了形で役があれば、ツモ和了とする",
#     "そうでなければ打牌の方針に従って捨てる",
#     "他家の中で、捨て牌でロンできる家を調べる",
#     "3家がロンできるなら流局とする（三家和了は流局とする規則）",
#     "1家か2家がロンできるなら、その家たちのロン和了とする（ダブロン）",
#     "誰もロンしなければ、次の家の手番に進める"
#   ],
#   "引数": { "state": "現在の局の状態" },
#   "戻り値": { "state": "手番の処理後の状態", "event": "tsumo、ron、ryukyoku、discard のいずれか" },
#   "補足": ["役がない和了形は和了にならない", "打牌の方針は検証用の単純な規則（policy.choose_discard）"]
# }
def play_turn(state: RoundState) -> tuple[RoundState, str]:
    # ツモできなければ山が尽きており、流局とする
    drawn_state, tile = draw(state)
    if tile is None:
        return replace(state, result=("ryukyoku",)), "ryukyoku"
    turn = drawn_state.turn
    # 手牌（14枚）が和了形で、役があればツモ和了とする
    counts = _counts(drawn_state.hands[turn])
    if is_agari(counts) and score_hand(counts, tile, _tsumo_context(drawn_state, counts)) is not None:
        return replace(drawn_state, result=("tsumo", turn)), "tsumo"
    # 和了できなければ、打牌の方針に従って捨てる
    kind, declare = choose_discard(counts, tile, drawn_state.riichi[turn])
    after = discard(drawn_state, kind, declare)
    # 他家のロンを調べる（捨てた家の次から順に）
    seats, blocked = ron_check(
        [_counts(hand) for hand in after.hands],
        after.discards,
        after.riichi,
        after.passed,
        after.wall,
        turn,
        kind,
    )
    # フリテンで見逃した家は、同巡（または立直中なら局の終わり）までロンできない
    passed = list(after.passed)
    for seat in blocked:
        passed[seat] = True
    after = replace(after, passed=tuple(passed))
    if len(seats) == SEAT_COUNT - 1:
        return replace(after, result=("ryukyoku",)), "ryukyoku"
    if seats:
        return replace(after, result=("ron", tuple(seats), turn)), "ron"
    return after, "discard"


# JSON-like comment
# {
#   "責務": { "tsumo_score": "直前のツモで和了した場合の点数を求める" },
#   "処理": ["直前のツモ牌がなければ None を返す", "手番の家の手牌と、ツモ牌から点数を計算する"],
#   "引数": { "state": "ツモ和了の直後の局の状態" },
#   "戻り値": { "score": "点数の結果。和了でなければ None" }
# }
def tsumo_score(state: RoundState) -> Score | None:
    if state.last_draw is None:
        return None
    counts = _counts(state.hands[state.turn])
    return score_hand(counts, state.last_draw, _tsumo_context(state, counts))


# JSON-like comment
# {
#   "責務": { "ron_score": "ロン和了した家の点数を求める" },
#   "処理": ["局の結果がロンで、その家がロンした家に含まれるか確かめる", "捨てられた牌で、その家の手牌から点数を計算する"],
#   "引数": { "state": "ロンの結果が出た局の状態", "seat": "和了した家の座席" },
#   "戻り値": { "score": "点数の結果。ロンの和了でなければ None" }
# }
def ron_score(state: RoundState, seat: int) -> Score | None:
    if state.result is None or state.result[0] != "ron" or seat not in state.result[1]:
        return None
    discarder = state.result[2]
    kind = state.discards[discarder][-1]
    return ron_points(_counts(state.hands[seat]), seat, kind, state.wall, state.riichi[seat])


# JSON-like comment
# {
#   "責務": { "_tsumo_context": "手番の家の、ツモ和了の状況（立直、ドラ、親、風）を作る" },
#   "引数": { "state": "局の状態", "counts": "手番の家の手牌の枚数（長さ34）" },
#   "戻り値": { "ctx": "ツモ和了の状況" }
# }
def _tsumo_context(state: RoundState, counts: list[int]):
    riichi = state.riichi[state.turn]
    dora = count_dora(counts, state.wall, riichi)
    return tsumo_context(state.turn, riichi=riichi, dora=dora)


# JSON-like comment
# {
#   "責務": { "_counts": "手牌を、牌の種類ごとの枚数の列に変換する" },
#   "引数": { "hand": "牌の種類の列" },
#   "戻り値": { "counts": "牌の種類ごとの枚数（長さ34）" }
# }
def _counts(hand: tuple[int, ...]) -> list[int]:
    # 種類ごとに枚数を数える
    counts = [0] * KIND_COUNT
    for kind in hand:
        counts[kind] += 1
    return counts
