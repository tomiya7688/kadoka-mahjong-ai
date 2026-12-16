"""AIに渡す、1家の視点の状態（StateView）。

公開情報だけを入れる（他家の手牌の牌の種類は入れない）。
向聴数・有効牌・フリテンなどの計算結果も入れる（[AIの差し込み口](../../docs/features/ai-interface.md)）。
行動は、自分の手番ではエンジンの合法手（打牌・立直・ツモ和了・加槓・暗槓）、他家の捨て牌へは窓の行動（ロン・副露・見送り）。
"""

from dataclasses import dataclass, field

from mahjong.dora import indicator_kinds
from mahjong.hand import MAX_KANS, MAX_MELDS, call_options, meld_tile_kinds
from mahjong.open_hand import MELD_CHI, MELD_KAN
from mahjong.reference import SEAT_COUNT, RoundState, _counts
from mahjong.ron import ron_check
from mahjong.shanten import discard_shanten, shanten, ukeire as ukeire_kinds, waits
from mahjong.tiles import KIND_COUNT
from mahjong.wall import DEAD_WALL_SIZE

# 同じ牌の枚数の上限（1種類は4枚）
COPIES_PER_KIND = 4
# 手牌の枚数（打牌の前の13枚の型。副露1つにつき3枚ずつ減る）の余り
HAND_MOD_BEFORE_DRAW = 1
HAND_MOD_AFTER_DRAW = 2


@dataclass(frozen=True)
class StateView:
    # JSON-like comment
    # {
    #   "責務": { "StateView": "1家の視点の状態（公開情報と、向聴数・有効牌などの計算結果）を保持する" },
    #   "フィールド": {
    #     "seat": "自分の座席（0〜3）",
    #     "turn": "今の手番の座席",
    #     "dealer": "自分が親なら真",
    #     "round_wind": "場風（0 東、1 南、2 西、3 北）",
    #     "seat_wind": "自風（0 東、1 南、2 西、3 北）",
    #     "own_hand": "自分の門前の牌の枚数（長さ34）",
    #     "own_melds": "自分の副露の列（型と牌の種類の組）",
    #     "discards": "各家の捨て牌の種類の列（捨てた順）",
    #     "riichi": "各家の立直の状態",
    #     "dora_indicators": "公開されているドラ表示牌の種類",
    #     "visible": "見えている枚数（自分の手牌、全家の副露と捨て牌、ドラ表示牌）（長さ34）",
    #     "remaining": "残りの枚数（4 から見えている枚数を引いた値、0未満にはしない）（長さ34）",
    #     "wall_left": "山の残りの枚数（王牌を除く）",
    #     "shanten": "自分の手牌の向聴数（0が聴牌、−1が和了形）",
    #     "ukeire": "13枚の型のときの有効牌（種類と残り枚数の辞書の列）。14枚の型では空",
    #     "discard_shanten": "14枚の型のとき、打牌の種類から捨てた後の向聴数への辞書。13枚の型では空",
    #     "discard_ukeire": "14枚の型のとき、打牌の種類から、捨てた後の13枚の手の受け入れ枚数（残り枚数の合計）への辞書。13枚の型では空",
    #     "furiten": "自分がフリテンなら真（待ちの牌を自分が捨てている）",
    #     "legal": "合法な行動の辞書の列"
    #   },
    #   "補足": ["他家の手牌は含めない。局の状態に依らず、同じ局の同じ視点なら同じ値になる"]
    # }
    seat: int
    turn: int
    dealer: bool
    round_wind: int
    seat_wind: int
    own_hand: tuple
    own_melds: tuple
    discards: tuple
    riichi: tuple
    dora_indicators: tuple
    visible: tuple
    remaining: tuple
    wall_left: int
    shanten: int
    ukeire: tuple = field(default=())
    discard_shanten: dict = field(default_factory=dict)
    discard_ukeire: dict = field(default_factory=dict)
    furiten: bool = False
    legal: tuple = field(default=())

    # JSON-like comment
    # {
    #   "責務": { "to_dict": "状態ビューを、JSON にできる値だけの辞書にする" },
    #   "処理": ["タプルを列にし、整数のキーを文字列にする", "辞書の値をそのまま入れる"],
    #   "戻り値": { "data": "JSON にできる値だけの辞書" },
    #   "補足": ["AI を別の言語で書く場合に、この辞書を JSON として渡せる"]
    # }
    def to_dict(self) -> dict:
        return {
            "seat": self.seat,
            "turn": self.turn,
            "dealer": self.dealer,
            "round_wind": self.round_wind,
            "seat_wind": self.seat_wind,
            "own_hand": list(self.own_hand),
            "own_melds": [list(meld) for meld in self.own_melds],
            "discards": [list(discards) for discards in self.discards],
            "riichi": list(self.riichi),
            "dora_indicators": list(self.dora_indicators),
            "visible": list(self.visible),
            "remaining": list(self.remaining),
            "wall_left": self.wall_left,
            "shanten": self.shanten,
            "ukeire": [dict(item) for item in self.ukeire],
            "discard_shanten": {str(kind): value for kind, value in self.discard_shanten.items()},
            "discard_ukeire": {str(kind): value for kind, value in self.discard_ukeire.items()},
            "furiten": self.furiten,
            "legal": [dict(action) for action in self.legal],
        }


# JSON-like comment
# {
#   "責務": { "_visible_counts": "見えている牌の枚数（長さ34）を数える" },
#   "処理": [
#     "自分の手牌の枚数を入れる",
#     "全家の副露の牌を入れる（鳴いた牌は副露の形から求める）",
#     "全家の捨て牌と、公開のドラ表示牌を入れる（鳴かれた捨て牌は副露で数えるため、捨て牌には入れない）"
#   ],
#   "引数": { "state": "局の状態", "seat": "自分の座席", "dora": "公開されているドラ表示牌の種類" },
#   "戻り値": { "visible": "見えている枚数（長さ34）" }
# }
def _visible_counts(state: RoundState, seat: int, dora: list[int]) -> list[int]:
    visible = list(_counts(state.hands[seat]))
    for owner in range(SEAT_COUNT):
        for kind in meld_tile_kinds(state.melds[owner]):
            visible[kind] += 1
    # 鳴かれた捨て牌は副露の牌として数えたので、捨て牌からは数えない（taken が真のもの）
    for owner in range(SEAT_COUNT):
        taken = state.taken[owner]
        for index, kind in enumerate(state.discards[owner]):
            if index < len(taken) and taken[index]:
                continue
            visible[kind] += 1
    for kind in dora:
        visible[kind] += 1
    return visible


# JSON-like comment
# {
#   "責務": { "_legal_actions": "1家が、今の局の状態でできる行動（自分の手番の行動、または捨て牌へのロン・副露・見送り）を並べる" },
#   "処理": [
#     "局が終わっていれば、行動はない",
#     "自分の手番なら、エンジンの合法手（interface.legal_actions）を並べる（打牌・立直・ツモ和了・加槓・暗槓）",
#     "自分の手番でなければ、ロン和了（ロンできるなら）と見送りを並べる（window_actions）"
#   ],
#   "引数": {
#     "state": "局の状態",
#     "seat": "行動する家の座席",
#     "discarder": "捨て牌に対するロンの窓なら、捨てた家の座席（None なら自分の手番）"
#   },
#   "戻り値": { "actions": "行動の辞書の列" },
#   "補足": ["interface は state_view を import するため、循環を避けるために関数の中で import する"]
# }
def _legal_actions(state: RoundState, seat: int, discarder: int | None) -> tuple:
    if state.result is not None:
        return ()
    if discarder is None:
        if state.turn != seat:
            return ()
        # 循環 import を避けるため、interface は関数の中で読む
        from mahjong.interface import legal_actions

        return tuple(legal_actions(state, seat))
    return window_actions(state, seat, discarder)


# JSON-like comment
# {
#   "責務": { "window_actions": "他家の捨て牌に対して、この家ができる行動（ロン、副露、見送り）を並べる" },
#   "処理": [
#     "捨てた家自身には行動がない",
#     "ロンできるなら、ロンを並べる（立直中・副露が多い家の制限は ron_check に従う）",
#     "立直中でなく、副露が上限未満なら、ポン・大明槓・チー（次の家だけ）を並べる",
#     "最後に見送りを並べる"
#   ],
#   "引数": {
#     "state": "局の状態（捨て牌を含む）",
#     "seat": "行動する家",
#     "discarder": "捨てた家"
#   },
#   "戻り値": { "actions": "行動の辞書の列（ロン、副露、見送りの順）" },
#   "補足": ["状態ビューの窓と、インターフェースの窓は、この関数を共有する"]
# }
def window_actions(state: RoundState, seat: int, discarder: int) -> tuple:
    if seat == discarder:
        return ()
    kind = state.discards[discarder][-1]
    counts_all = [_counts(hand) for hand in state.hands]
    red_counts = tuple(len(reds) for reds in state.reds)
    seats, _ = ron_check(
        counts_all, state.discards, state.riichi, state.passed, state.wall, discarder, kind,
        state.melds, state.kans, red_counts, state.discard_red[discarder][-1],
        open_tanyao=state.rules.open_tanyao, ippatsu=state.ippatsu, double_riichi=state.double_riichi,
        dealer=state.dealer, round_wind=state.round_wind,
    )
    actions: list[dict] = []
    if seat in seats:
        actions.append({"type": "ron"})
    if not state.riichi[seat] and len(state.melds[seat]) < MAX_MELDS:
        for meld, option_kind in call_options(counts_all[seat], kind):
            if meld == MELD_KAN and state.kans >= MAX_KANS:
                continue
            if meld == MELD_CHI and seat != (discarder + 1) % SEAT_COUNT:
                continue
            actions.append({"type": "call", "meld": meld, "kind": option_kind})
    actions.append({"type": "pass"})
    return tuple(actions)


# JSON-like comment
# {
#   "責務": { "_discard_ukeire": "14枚の型で、打牌ごとに、捨てた後の13枚の手の受け入れ枚数（残り枚数の合計）を求める" },
#   "処理": [
#     "打牌の候補は discard_map の種類（既存の打牌と同じ対象）とする",
#     "候補ごとに、手牌から1枚減らした枚数の列を作る（元の手牌は変えない）",
#     "その手の有効牌（ukeire）を求め、各種類の残り枚数を合計する。有効牌が無ければ 0"
#   ],
#   "引数": {
#     "own_hand": "自分の手牌の枚数（長さ34、14枚の型）",
#     "fixed": "副露の数",
#     "remaining": "残りの枚数（長さ34）",
#     "discard_map": "打牌の種類から捨てた後の向聴数への辞書（打牌の候補）"
#   },
#   "戻り値": { "discard_ukeire": "打牌の種類から、受け入れ枚数の合計への辞書" }
# }
def _discard_ukeire(own_hand: tuple, fixed: int, remaining: tuple, discard_map: dict) -> dict:
    result: dict = {}
    for kind in discard_map:
        after = list(own_hand)
        after[kind] -= 1
        total = 0
        for accepted in ukeire_kinds(after, fixed):
            total += remaining[accepted]
        result[kind] = total
    return result


# JSON-like comment
# {
#   "責務": { "build_view": "局の状態から、1家の視点の状態ビューを作る" },
#   "処理": [
#     "公開情報（捨て牌、副露、立直、ドラ表示牌、山の残り）を集める",
#     "見えている枚数と残りの枚数を数える",
#     "手牌の枚数で、13枚の型なら有効牌とフリテン、14枚の型なら打牌ごとの向聴数を求める",
#     "合法な行動を並べる"
#   ],
#   "引数": {
#     "state": "局の状態",
#     "seat": "見る家の座席（0〜3）",
#     "discarder": "捨て牌に対するロンの窓にするなら、捨てた家の座席（既定の None は自分の手番）",
#     "ukeire": "True なら、14枚の型で打牌ごとの受け入れ枚数（discard_ukeire）も求める。既定の False では重い計算を省き、discard_ukeire は空"
#   },
#   "戻り値": { "view": "1家の視点の状態ビュー" },
#   "補足": ["副露がある手は、副露の数を向聴数の計算に渡す"]
# }
def build_view(state: RoundState, seat: int, discarder: int | None = None, *, ukeire: bool = False) -> StateView:
    indicators, _ = indicator_kinds(state.wall, state.kans)
    own_hand = tuple(_counts(state.hands[seat]))
    melds = state.melds[seat]
    fixed = len(melds)
    visible = _visible_counts(state, seat, indicators)
    remaining = tuple(max(0, COPIES_PER_KIND - visible[kind]) for kind in range(KIND_COUNT))
    live_end = len(state.wall) - DEAD_WALL_SIZE
    count = sum(own_hand)

    # 13枚の型（ツモの前）なら、有効牌とフリテンを求める
    ukeire_items: tuple = ()
    furiten = False
    discard_map: dict = {}
    discard_ukeire_map: dict = {}
    if count % 3 == HAND_MOD_BEFORE_DRAW:
        kinds = ukeire_kinds(own_hand, fixed)
        ukeire_items = tuple({"kind": kind, "remaining": remaining[kind]} for kind in kinds if remaining[kind] > 0)
        wait_kinds = set(waits(own_hand, fixed))
        furiten = any(kind in wait_kinds for kind in state.discards[seat])
    # 14枚の型（ツモの後）なら、打牌ごとの向聴数を求める
    elif count % 3 == HAND_MOD_AFTER_DRAW:
        discard_map = discard_shanten(own_hand, fixed)
        # 受け入れは重いので、指定された時だけ求める
        if ukeire:
            discard_ukeire_map = _discard_ukeire(own_hand, fixed, remaining, discard_map)

    return StateView(
        seat=seat,
        turn=state.turn,
        dealer=seat == state.dealer,
        round_wind=state.round_wind,
        seat_wind=(seat - state.dealer) % SEAT_COUNT,
        own_hand=own_hand,
        own_melds=tuple((kind_type, kind) for kind_type, kind in melds),
        discards=tuple(tuple(discards) for discards in state.discards),
        riichi=tuple(state.riichi),
        dora_indicators=tuple(indicators),
        visible=tuple(visible),
        remaining=remaining,
        wall_left=max(0, live_end - state.draw_pos),
        shanten=shanten(own_hand, fixed),
        ukeire=ukeire_items,
        discard_shanten=discard_map,
        discard_ukeire=discard_ukeire_map,
        furiten=furiten,
        legal=_legal_actions(state, seat, discarder),
    )
