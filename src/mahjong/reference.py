"""参照経路: 不変な状態で局を進める。規則を読みやすく書き、検証の基準にする。

行動を適用するたびに新しい RoundState を返す。状態を書き換えない。
"""

from dataclasses import dataclass, replace
from typing import Callable

from mahjong.dora import count_dora
from mahjong.hand import (
    MAX_KANS,
    apply_call,
    apply_own_kan,
    choose_call,
    choose_open_discard,
    full_counts,
    kan_count,
    red_after_discard,
    own_kan_options,
    win_form,
    win_score,
)
from mahjong.kyuushu import can_declare_kyuushu
from mahjong.nagashi import is_terminal_or_honor, nagashi_seats
from mahjong.open_hand import MELD_CHI, MELD_KAN
from mahjong.policy import choose_discard
from mahjong.rules import DEFAULT_RULES, RuleSet
from mahjong.ron import ron_check, ron_points
from mahjong.scoring import first_draw_flags, tsumo_context
from mahjong.tiles import KIND_COUNT, WIND_KINDS
from mahjong.wall import DEAD_WALL_SIZE, build_wall, is_red_tile, tile_kind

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
#     "hands": "家ごとの門前の牌（牌の種類の昇順タプル。副露の牌は含まない）",
#     "discards": "家ごとの捨て牌（捨てた順）",
#     "turn": "現在の手番の家（0〜3）",
#     "draw_pos": "次に引く牌の位置",
#     "last_draw": "直前のツモ牌の種類。打牌の後と配牌直後は None",
#     "riichi": "家ごとの立直の状態",
#     "result": "局の結果。進行中は None。(\"tsumo\", 和了した家)、(\"ron\", ロンした家の列, 捨てた家)、(\"ryukyoku\",) のいずれか",
#     "passed": "家ごとの見逃しの状態（フリテン）",
#     "melds": "家ごとの副露の列。(型, 番号) の組の列",
#     "kans": "局全体の槓の数",
#     "rinshan_pos": "次に引く嶺上牌の位置（王牌の先頭から）",
#     "reds": "家ごとの、赤い5を持っている種類の集合（手牌と副露）",
#     "discard_red": "家ごとの捨て牌が赤い5かどうか（捨て牌と同じ順）",
#     "taken": "家ごとの捨て牌が鳴かれたかどうか（捨て牌と同じ順）。鳴かれた捨て牌は公開枚数に数えない（副露で数える）",
#     "rules": "この局のルールの設定（赤い5、喰いタン）。局の途中では変えない"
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
    melds: tuple[tuple[tuple[str, int], ...], ...] = ((),) * SEAT_COUNT
    kans: int = 0
    rinshan_pos: int = 0
    reds: tuple[frozenset, ...] = (frozenset(),) * SEAT_COUNT
    discard_red: tuple[tuple[bool, ...], ...] = ((),) * SEAT_COUNT
    # 家ごとの捨て牌が鳴かれたかどうか（捨て牌と同じ順）。履歴（discards）は消さない
    taken: tuple[tuple[bool, ...], ...] = ((),) * SEAT_COUNT
    rules: RuleSet = DEFAULT_RULES
    # 家ごとの一発（立直後、鳴きなしで最初の自摸・ロンまで）と、ダブル立直
    ippatsu: tuple[bool, ...] = (False,) * SEAT_COUNT
    double_riichi: tuple[bool, ...] = (False,) * SEAT_COUNT
    # 局の始めから今までの鳴きと加槓・暗槓の数（ダブル立直は、鳴きがないことが条件）
    calls: int = 0
    # 家ごとの流し満貫の条件（么九牌だけを捨て、1枚も鳴かれていない）
    nagashi: tuple[bool, ...] = (True,) * SEAT_COUNT
    # 親の座席と場風（0 は東、1 は南）。既定は従来どおり親 0・東場
    dealer: int = 0
    round_wind: int = 0


# JSON-like comment
# {
#   "責務": { "start_round": "シードから配牌済みの局の初期状態を作る" },
#   "処理": ["牌山を作る", "各家に13枚ずつ配る", "手番を親（0番）にする", "嶺上牌の位置を王牌の先頭にする"],
#   "引数": { "seed": "牌山を作るシード", "rules": "この局のルールの設定（既定は雀魂の段位戦）" },
#   "戻り値": { "state": "配牌直後の局の状態" },
#   "補足": ["親は最初のツモで14枚目を引く"]
# }
# 判断関数: (局の状態, 判断する家, 捨て牌の家か None（自分の手番）) から、行動の辞書を返す
Decide = Callable[[RoundState, int, int | None], dict]


def start_round(seed: int, rules: RuleSet = DEFAULT_RULES, dealer: int = 0, round_wind: int = 0) -> RoundState:
    # 親と場風の指定を検査する（座席は0〜3）
    if not 0 <= dealer < SEAT_COUNT:
        raise ValueError("親の座席は0〜3です")
    # 牌山を作り（赤い5の設定に従う）、先頭から13枚ずつ配る
    wall = build_wall(seed, rules.red_fives)
    hands = tuple(
        tuple(sorted(tile_kind(tile) for tile in wall[seat * HAND_SIZE:(seat + 1) * HAND_SIZE]))
        for seat in range(SEAT_COUNT)
    )
    reds = tuple(
        frozenset(tile_kind(tile) for tile in wall[seat * HAND_SIZE:(seat + 1) * HAND_SIZE] if is_red_tile(tile))
        for seat in range(SEAT_COUNT)
    )
    # 配った分だけ山の位置を進める
    return RoundState(
        wall=wall,
        hands=hands,
        discards=tuple(() for _ in range(SEAT_COUNT)),
        turn=dealer,
        draw_pos=HAND_SIZE * SEAT_COUNT,
        rinshan_pos=len(wall) - DEAD_WALL_SIZE,
        reds=reds,
        rules=rules,
        dealer=dealer,
        round_wind=round_wind,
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
    tile = state.wall[state.draw_pos]
    return _add_to_hand(replace(state, draw_pos=state.draw_pos + 1), tile), tile_kind(tile)


# JSON-like comment
# {
#   "責務": { "rinshan_draw": "槓の後に、現在の手番の家が嶺上牌を1枚引く" },
#   "処理": ["嶺上牌の位置の牌を手牌に加える", "嶺上牌の位置を進める"],
#   "引数": { "state": "槓の後の局の状態" },
#   "戻り値": { "state": "嶺上牌を引いた後の状態", "tile": "引いた嶺上牌の種類" }
# }
def rinshan_draw(state: RoundState) -> tuple[RoundState, int]:
    tile = state.wall[state.rinshan_pos]
    return _add_to_hand(replace(state, rinshan_pos=state.rinshan_pos + 1), tile), tile_kind(tile)


# JSON-like comment
# {
#   "責務": { "_add_to_hand": "現在の手番の家の手牌に1枚加え、直前のツモ牌とする" },
#   "引数": { "state": "局の状態", "tile": "加える牌の種類" },
#   "戻り値": { "state": "加えた後の状態" }
# }
def _add_to_hand(state: RoundState, tile: int) -> RoundState:
    kind = tile_kind(tile)
    hands = list(state.hands)
    hands[state.turn] = tuple(sorted(hands[state.turn] + (kind,)))
    reds = list(state.reds)
    if is_red_tile(tile):
        reds[state.turn] = reds[state.turn] | {kind}
    return replace(state, hands=tuple(hands), last_draw=kind, reds=tuple(reds))


# JSON-like comment
# {
#   "責務": { "discard": "現在の手番の家が、手牌から1枚捨てる（立直を宣言する場合を含む）" },
#   "処理": [
#     "手牌にその牌があるか確かめる",
#     "手牌から1枚取り除く",
#     "捨て牌に加える",
#     "立直を宣言するなら、その家の立直を真にする",
#     "同巡の見逃しは、立直中でなければ自分の打牌で解除する",
#     "手番を次の家に進める"
#   ],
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
    reds_after, red_discarded = red_after_discard(state.reds[state.turn], hand.count(kind), kind)
    hand.remove(kind)
    hands = list(state.hands)
    hands[state.turn] = tuple(hand)
    discards = list(state.discards)
    discards[state.turn] = discards[state.turn] + (kind,)
    reds = list(state.reds)
    reds[state.turn] = reds_after
    discard_red = list(state.discard_red)
    discard_red[state.turn] = discard_red[state.turn] + (red_discarded,)
    taken = list(state.taken)
    taken[state.turn] = taken[state.turn] + (False,)
    riichi = list(state.riichi)
    ippatsu = list(state.ippatsu)
    double_riichi = list(state.double_riichi)
    # 么九牌以外を捨てた家は、流し満貫の条件を失う
    nagashi = list(state.nagashi)
    if not is_terminal_or_honor(kind):
        nagashi[state.turn] = False
    # 立直の宣言では一発を付け、第一打で鳴きがなければダブル立直にする。それ以外の打牌は一発を消す
    first_discard = not state.discards[state.turn]
    if declare_riichi:
        riichi[state.turn] = True
        ippatsu[state.turn] = state.rules.ippatsu
        double_riichi[state.turn] = first_discard and state.calls == 0 and state.rules.double_riichi
    else:
        ippatsu[state.turn] = False
    passed = list(state.passed)
    if not riichi[state.turn]:
        passed[state.turn] = False
    return replace(
        state,
        hands=tuple(hands),
        discards=tuple(discards),
        turn=(state.turn + 1) % SEAT_COUNT,
        last_draw=None,
        riichi=tuple(riichi),
        ippatsu=tuple(ippatsu),
        double_riichi=tuple(double_riichi),
        nagashi=tuple(nagashi),
        passed=tuple(passed),
        reds=tuple(reds),
        discard_red=tuple(discard_red),
        taken=tuple(taken),
    )


# JSON-like comment
# {
#   "責務": { "play_turn": "現在の手番の家が、ツモして和了するか、槓をするか、打牌する。打牌には他家の和了と副露の判定を含む" },
#   "処理": [
#     "ツモする。山が尽きていれば流局とする",
#     "和了形で役があれば、ツモ和了とする",
#     "加槓・暗槓ができれば行い、嶺上牌を引いて和了を確かめる（上限まで繰り返す）",
#     "打牌は、副露していれば単純な規則、そうでなければ打牌の方針に従う",
#     "判断関数が選んだ九種九牌は、条件を満たすときだけ流局とする（宣言しない既定の動き）",
#     "捨て牌に対して _resolve で他家の和了と副露を調べる"
#   ],
#   "引数": { "state": "現在の局の状態" },
#   "戻り値": { "state": "手番の処理後の状態", "event": "tsumo、ron、ryukyoku、discard、call のいずれか" },
#   "補足": ["call は他家の捨て牌に副露があった場合で、最後に捨てた家が次の手番になる"]
# }
def play_turn(state: RoundState, decide: Decide | None = None) -> tuple[RoundState, str]:
    # ツモできなければ山が尽きており、流局とする
    drawn, tile = draw(state)
    if tile is None:
        # 流し満貫の家があれば、流局の結果にその家を入れる（支払いは精算で行う）
        seats = nagashi_seats(state.discards, state.nagashi)
        if seats:
            return replace(state, result=("nagashi", seats)), "ryukyoku"
        return replace(state, result=("ryukyoku",)), "ryukyoku"
    turn = drawn.turn
    # 判断関数が無ければ、和了できる自摸は必ず和了する（既定の動き）
    if decide is None:
        won = _tsumo_result(drawn, turn, tile)
        if won is not None:
            return won, "tsumo"
    # 判断関数には、同じ状態で一度だけ聞く（自摸の答えと、打牌の答えを同じ答えから得る）
    first_answer = None
    if decide is not None:
        first_answer = decide(drawn, turn, None)
        if first_answer["type"] == "tsumo":
            won = _tsumo_result(drawn, turn, tile)
            if won is None:
                raise RuntimeError("自摸和了が選ばれたが、和了の形になっていない")
            return won, "tsumo"
        # 九種九牌の宣言は、第一ツモの直後で条件を満たすときだけ流局とする（満たさなければ例外）
        if first_answer["type"] == "kyuushu":
            if not can_declare_kyuushu(_counts(drawn.hands[turn]), drawn.discards, turn, drawn.calls, drawn.melds):
                raise RuntimeError("九種九牌が選ばれたが、宣言できる条件を満たしていない")
            return replace(drawn, result=("ryukyoku",)), "ryukyoku"
    # 加槓・暗槓を、できる限り行う（嶺上牌を引いて、和了を確かめる）
    current = drawn
    while current.kans < MAX_KANS:
        options = own_kan_options(_counts(current.hands[turn]), current.melds[turn])
        if not options:
            break
        # 加槓なら、他家が搶槓（ロン）できるかを先に調べる
        if options[0][0] == MELD_KAN:
            current, robbed = _added_kan_robbed(current, turn, options[0][1])
            if robbed:
                return current, "ron"
        current = _own_kan(current, turn, options[0])
        if _four_kan_abort(current):
            return replace(current, result=("ryukyoku",)), "ryukyoku"
        current, rinshan = rinshan_draw(current)
        won = _tsumo_result(current, turn, rinshan)
        if won is not None:
            return won, "tsumo"
    counts = _counts(current.hands[turn])
    melds = current.melds[turn]
    if decide is not None:
        # 判断関数の打牌を使う（立直の宣言はこの経路では行わない）。槓で状態が変わった時だけ、聞き直す
        answer = first_answer if current is drawn else decide(current, turn, None)
        kind, declare = _chosen_discard(answer), False
    elif melds:
        # 副露した家は、単純な規則で捨てる（立直はできない）
        kind, declare = choose_open_discard(counts), False
    else:
        kind, declare = choose_discard(counts, current.last_draw, current.riichi[turn])
    return _resolve(discard(current, kind, declare), turn, kind, decide)


# JSON-like comment
# {
#   "責務": { "_others_in_order": "捨てた家の次から順に、他の3家の座席を返す（鳴きの優先順と同じ順）" },
#   "引数": { "discarder": "捨てた家の座席" },
#   "戻り値": { "seats": "他家の座席の列（長さ3）" }
# }
def _others_in_order(discarder: int) -> list[int]:
    return [(discarder + offset) % SEAT_COUNT for offset in range(1, SEAT_COUNT)]


# JSON-like comment
# {
#   "責務": { "_chosen_discard": "判断関数の答えから、打牌の種類を取り出す" },
#   "処理": ["打牌の辞書なら、その種類を返す", "それ以外は、合法でない答えとして例外にする"],
#   "引数": { "action": "判断関数が返した行動の辞書" },
#   "戻り値": { "kind": "打牌の種類" },
#   "エラー": { "RuntimeError": "打牌以外の行動が返された" }
# }
def _chosen_discard(action: dict) -> int:
    if action.get("type") != "discard":
        raise RuntimeError(f"打牌を選ぶ場面で、打牌以外が返された: {action}")
    return action["kind"]


# JSON-like comment
# {
#   "責務": { "_chosen_call": "他家の答えから、副露を選んだ家と副露を取り出す（ポン・大明槓をチーより先にする）" },
#   "処理": ["捨てた家の次の家から順に、副露の答えを集める", "見送りは飛ばす", "ポン・大明槓があればそれを、無ければチーを選ぶ（同じ順位は座席の順）", "副露が無ければ None"],
#   "引数": {
#     "answers": "座席から、判断関数の答え（行動の辞書）への対応",
#     "discarder": "捨てた家の座席"
#   },
#   "戻り値": { "choice": "(副露する家, (型, 番号)) の組、または None" }
# }
def _chosen_call(answers: dict, discarder: int):
    calls = []
    for seat in _others_in_order(discarder):
        action = answers[seat]
        if action["type"] == "call":
            calls.append((seat, (action["meld"], action["kind"])))
    if not calls:
        return None
    # ポン・大明槓はチーより先に選ぶ（同じ順位なら、座席の順で先の家）
    return min(calls, key=lambda call: 1 if call[1][0] == MELD_CHI else 0)


# JSON-like comment
# {
#   "責務": { "_resolve": "捨て牌に対して、ロン・副露を順に調べ、局の進行を決める" },
#   "処理": [
#     "他家のロンを調べる。3家ならそのまま流局、1家か2家ならロン和了とする",
#     "誰もロンしなければ、大明槓・ポン（どの家でも）かチー（次の家だけ）を調べる",
#     "大明槓なら嶺上牌を引いて和了を確かめる。四槓散了なら流局とする",
#     "副露した家は、続けて打牌する（ツモはしない）。その打牌にも同じ判定を繰り返す",
#     "副露がなければ、四家立直・四風連打の途中流局を調べ、成立すれば流局とする。そうでなければ次の家の手番として終える"
#   ],
#   "引数": {
#     "state": "捨てた後の局の状態",
#     "discarder": "捨てた家",
#     "kind": "捨てた牌の種類",
#     "decide": "判断関数（None なら既定の規則で選ぶ）。窓のロンと副露を、各家の答えで決める"
#   },
#   "戻り値": { "state": "判定後の状態", "event": "ron、ryukyoku、tsumo、call、discard のいずれか" }
# }
def _resolve(state: RoundState, discarder: int, kind: int, decide: Decide | None = None):
    called = False
    while True:
        counts_all = [_counts(hand) for hand in state.hands]
        red_counts = tuple(len(reds) for reds in state.reds)
        seats, blocked = ron_check(
            counts_all, state.discards, state.riichi, state.passed, state.wall,
            discarder, kind, state.melds, state.kans, red_counts, state.discard_red[discarder][-1],
            open_tanyao=state.rules.open_tanyao,
            ippatsu=state.ippatsu, double_riichi=state.double_riichi,
            dealer=state.dealer, round_wind=state.round_wind,
        )
        # フリテンで見逃した家は、同巡（立直中は局の終わり）までロンできない
        passed = list(state.passed)
        for seat in blocked:
            passed[seat] = True
        state = replace(state, passed=tuple(passed))
        answers: dict[int, dict] = {}
        if decide is not None:
            # 判断関数の答えを、他家ごとに一度だけ求める（ロンの候補と副露の候補）
            answers = {
                seat: decide(state, seat, discarder)
                for seat in _others_in_order(discarder)
            }
            ron_seats = [seat for seat in seats if answers[seat]["type"] == "ron"]
            # 候補のロンを見送った家は、同巡のフリテンとする
            passed = list(state.passed)
            for seat in seats:
                if seat not in ron_seats:
                    passed[seat] = True
            state = replace(state, passed=tuple(passed))
            seats = ron_seats
        if len(seats) == SEAT_COUNT - 1:
            return replace(state, result=("ryukyoku",)), "ryukyoku"
        if seats:
            return replace(state, result=("ron", tuple(seats), discarder)), "ron"
        if decide is None:
            choice = choose_call(
                counts_all, state.melds, state.riichi, discarder, kind,
                kan_allowed=state.kans < MAX_KANS,
            )
        else:
            choice = _chosen_call(answers, discarder)
        if choice is None:
            # ロンも副露も出ずに打牌が通った時点で、四家立直・四風連打の途中流局を判定する
            if _four_riichi_abort(state) or _four_wind_abort(state):
                return replace(state, result=("ryukyoku",)), "ryukyoku"
            return state, ("call" if called else "discard")
        caller, option = choice
        concealed, melds = apply_call(counts_all[caller], state.melds[caller], option, kind)
        hands = list(state.hands)
        hands[caller] = _hand_tuple(concealed)
        all_melds = list(state.melds)
        all_melds[caller] = melds
        # 鳴いた牌が赤い5なら、鳴いた家の副露に赤い5が加わる
        reds = list(state.reds)
        if state.discard_red[discarder][-1]:
            reds[caller] = reds[caller] | {kind}
        # 鳴かれた捨て牌は、公開枚数では副露として数えるため、捨て牌の記録で鳴かれたとマークする
        taken = [list(seat_taken) for seat_taken in state.taken]
        taken[discarder][-1] = True
        # 鳴きが入ると、一発は全ての家で消え、鳴きの回数が増える
        state = replace(state, hands=tuple(hands), melds=tuple(all_melds), turn=caller, reds=tuple(reds),
                        taken=tuple(tuple(seat_taken) for seat_taken in taken),
                        calls=state.calls + 1, ippatsu=(False,) * SEAT_COUNT,
                        nagashi=tuple(ok and seat != discarder for seat, ok in enumerate(state.nagashi)))
        called = True
        # 大明槓なら、嶺上牌を引いて和了を確かめる
        if option[0] == MELD_KAN:
            state = replace(state, kans=state.kans + 1)
            if _four_kan_abort(state):
                return replace(state, result=("ryukyoku",)), "ryukyoku"
            state, rinshan = rinshan_draw(state)
            won = _tsumo_result(state, caller, rinshan)
            if won is not None:
                return won, "tsumo"
        # 鳴いた家が、続けて打牌する（ツモはしない）
        if decide is None:
            kind = choose_open_discard(_counts(state.hands[caller]))
        else:
            kind = _chosen_discard(decide(state, caller, None))
        state = discard(state, kind)
        discarder = caller


# JSON-like comment
# {
#   "責務": { "_own_kan": "自分の手番の加槓・暗槓を行い、手牌と副露と槓の数を変える" },
#   "引数": { "state": "局の状態", "turn": "槓をする家", "option": "(型, 番号) の組" },
#   "戻り値": { "state": "槓の後の状態" }
# }
def _own_kan(state: RoundState, turn: int, option) -> RoundState:
    concealed, melds = apply_own_kan(_counts(state.hands[turn]), state.melds[turn], option)
    hands = list(state.hands)
    hands[turn] = _hand_tuple(concealed)
    all_melds = list(state.melds)
    all_melds[turn] = melds
    # 槓は鳴きと同じく、一発を消し、鳴きの回数を増やす
    return replace(state, hands=tuple(hands), melds=tuple(all_melds), kans=state.kans + 1,
                   calls=state.calls + 1, ippatsu=(False,) * SEAT_COUNT)


# JSON-like comment
# {
#   "責務": { "_added_kan_robbed": "加槓の牌で、他家がロンできるか（搶槓）を調べる" },
#   "処理": [
#     "加槓の牌を他家の手牌に加えて、和了の形と役を調べる（フリテンは見逃し扱い）",
#     "3家がロンできるなら流局、1〜2家なら、その家へのロンの結果にする（加槓は行わない）",
#     "搶槓の結果は4番目の要素に牌の種類を持つ（採点で、捨て牌の代わりに使う）"
#   ],
#   "引数": { "state": "加槓の前の局の状態", "turn": "加槓をする家", "kind": "加槓の牌の種類" },
#   "戻り値": { "state": "見逃しか、搶槓の結果を入れた局の状態", "robbed": "搶槓で局が終わるなら真" },
#   "補足": ["暗槓は搶槓にならない（国士無双の搶槓は対象外）"]
# }
def _added_kan_robbed(state: RoundState, turn: int, kind: int):
    counts_all = [_counts(hand) for hand in state.hands]
    red_counts = tuple(len(reds) for reds in state.reds)
    seats, blocked = ron_check(
        counts_all, state.discards, state.riichi, state.passed, state.wall, turn, kind,
        state.melds, state.kans, red_counts, False, open_tanyao=state.rules.open_tanyao,
        ippatsu=state.ippatsu, double_riichi=state.double_riichi,
        dealer=state.dealer, round_wind=state.round_wind,
    )
    passed = list(state.passed)
    for seat in blocked:
        passed[seat] = True
    state = replace(state, passed=tuple(passed))
    if len(seats) == SEAT_COUNT - 1:
        return replace(state, result=("ryukyoku",)), True
    if seats:
        return replace(state, result=("ron", tuple(seats), turn, kind)), True
    return state, False


# JSON-like comment
# {
#   "責務": { "_four_kan_abort": "四槓散了（4つ目の槓で、槓が2人以上の家にまたがる）かを判定する" },
#   "引数": { "state": "局の状態" },
#   "戻り値": { "abort": "四槓散了なら真" }
# }
def _four_kan_abort(state: RoundState) -> bool:
    if state.kans != MAX_KANS:
        return False
    owners = [seat for seat in range(SEAT_COUNT) if kan_count(state.melds[seat]) > 0]
    return len(owners) > 1


# JSON-like comment
# {
#   "責務": { "_four_riichi_abort": "4家全員が立直している（4人目の立直の打牌が通った）かを判定する" },
#   "引数": { "state": "打牌が通った後の局の状態" },
#   "戻り値": { "abort": "4家全員が立直していれば真" },
#   "補足": ["ロンが出た場合は呼ばれない（ロンなら流局にしない）"]
# }
def _four_riichi_abort(state: RoundState) -> bool:
    return all(state.riichi)


# JSON-like comment
# {
#   "責務": { "_four_wind_abort": "第一巡で4家の第一打が同じ風牌で、鳴きが1度も無いかを判定する" },
#   "処理": [
#     "鳴きや加槓・暗槓が1度でもあれば成立しない（第一巡の途中の鳴きを含む）",
#     "4家がそれぞれ1回ずつ打牌し終えていなければ判定しない",
#     "4家の第一打が同じ風牌なら成立する"
#   ],
#   "引数": { "state": "打牌が通った後の局の状態" },
#   "戻り値": { "abort": "四風連打なら真" }
# }
def _four_wind_abort(state: RoundState) -> bool:
    if state.calls != 0:
        return False
    if any(len(seat_discards) != 1 for seat_discards in state.discards):
        return False
    first = state.discards[0][0]
    return first in WIND_KINDS and all(seat_discards[0] == first for seat_discards in state.discards)


# JSON-like comment
# {
#   "責務": { "_tsumo_result": "現在の手番の家が、指定の牌で和了する形と役を持つなら、ツモ和了の状態を返す" },
#   "引数": { "state": "局の状態", "turn": "手番の家", "tile": "和了牌（直前に引いた牌）" },
#   "戻り値": { "state": "ツモ和了の状態。和了でなければ None" }
# }
def _tsumo_result(state: RoundState, turn: int, tile: int):
    counts = _counts(state.hands[turn])
    melds = state.melds[turn]
    if win_form(counts, melds) and win_score(counts, melds, tile, _tsumo_context(state, counts)) is not None:
        return replace(state, result=("tsumo", turn))
    return None


# JSON-like comment
# {
#   "責務": { "tsumo_score": "直前のツモで和了した場合の点数を求める" },
#   "処理": ["直前のツモ牌がなければ None を返す", "手番の家の手牌と副露、ツモ牌から点数を計算する"],
#   "引数": { "state": "ツモ和了の直後の局の状態" },
#   "戻り値": { "score": "点数の結果。和了でなければ None" }
# }
def tsumo_score(state: RoundState):
    if state.last_draw is None:
        return None
    counts = _counts(state.hands[state.turn])
    melds = state.melds[state.turn]
    return win_score(counts, melds, state.last_draw, _tsumo_context(state, counts))


# JSON-like comment
# {
#   "責務": { "ron_score": "ロン和了した家の点数を求める" },
#   "処理": ["局の結果がロンで、その家がロンした家に含まれるか確かめる", "捨てられた牌で、その家の手牌と副露から点数を計算する"],
#   "引数": { "state": "ロンの結果が出た局の状態", "seat": "和了した家の座席" },
#   "戻り値": { "score": "点数の結果。ロンの和了でなければ None" }
# }
def ron_score(state: RoundState, seat: int):
    if state.result is None or state.result[0] != "ron" or seat not in state.result[1]:
        return None
    discarder = state.result[2]
    # 搶槓なら、和了の牌は加槓の牌（4番目の要素）で、赤い5は数えない
    if len(state.result) > 3:
        kind, win_red = state.result[3], False
    else:
        kind, win_red = state.discards[discarder][-1], state.discard_red[discarder][-1]
    return ron_points(
        _counts(state.hands[seat]), seat, kind, state.wall, state.riichi[seat], state.melds[seat], state.kans,
        len(state.reds[seat]), win_red, open_tanyao=state.rules.open_tanyao,
        ippatsu=state.ippatsu[seat], double_riichi=state.double_riichi[seat],
        dealer=state.dealer, round_wind=state.round_wind,
    )


# JSON-like comment
# {
#   "責務": { "_tsumo_context": "手番の家の、ツモ和了の状況（立直、ドラ、親、風）を作る" },
#   "引数": { "state": "局の状態", "counts": "手番の家の門前の枚数（長さ34、和了牌を含む）" },
#   "戻り値": { "ctx": "ツモ和了の状況" }
# }
def _tsumo_context(state: RoundState, counts: list[int]):
    riichi = state.riichi[state.turn]
    tenhou, chiihou = first_draw_flags(state.turn, state.discards, state.calls, state.dealer)
    dora = count_dora(full_counts(counts, state.melds[state.turn]), state.wall, riichi, state.kans)
    dora += len(state.reds[state.turn])
    return tsumo_context(state.turn, riichi=riichi, dora=dora, open_tanyao=state.rules.open_tanyao,
                         ippatsu=state.ippatsu[state.turn], double_riichi=state.double_riichi[state.turn],
                         tenhou=tenhou, chiihou=chiihou, dealer=state.dealer, round_wind=state.round_wind)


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


# JSON-like comment
# {
#   "責務": { "_hand_tuple": "枚数の列を、牌の種類の昇順タプルに戻す" },
#   "引数": { "counts": "牌の種類ごとの枚数（長さ34）" },
#   "戻り値": { "hand": "牌の種類の昇順タプル" }
# }
def _hand_tuple(counts) -> tuple[int, ...]:
    tiles: list[int] = []
    for kind, count in enumerate(counts):
        tiles.extend([kind] * count)
    return tuple(tiles)
