"""対戦経路: 可変な状態と整数の枚数配列で、局を速く進める。

参照経路（mahjong.reference）と同じ規則を実装する。結果が一致することは差分検証のテストで確かめる。
"""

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
from mahjong.open_hand import MELD_KAN
from mahjong.policy import choose_discard
from mahjong.ron import ron_check, ron_points
from mahjong.rules import DEFAULT_RULES, RuleSet
from mahjong.scoring import Score, first_draw_flags, tsumo_context
from mahjong.tiles import KIND_COUNT, WIND_KINDS
from mahjong.wall import DEAD_WALL_SIZE, build_wall, is_red_tile, tile_kind

# 配牌の枚数（1家あたり）
HAND_SIZE = 13
# 家の数
SEAT_COUNT = 4


# JSON-like comment
# {
#   "責務": { "FastRound": "1局の状態を可変に保持し、打牌やツモを直接書き換えて進める" },
#   "フィールド": {
#     "wall": "牌山（牌の種類の列）",
#     "counts": "家ごとの門前の牌の種類別の枚数（長さ34のリストを4つ）",
#     "discards": "家ごとの捨て牌（捨てた順）",
#     "taken": "家ごとの捨て牌が鳴かれたかどうか（捨て牌と同じ順）。鳴かれた捨て牌は公開枚数に数えない",
#     "turn": "現在の手番の家（0〜3）",
#     "draw_pos": "次に引く牌の位置",
#     "last_draw": "直前のツモ牌の種類。打牌の後と配牌直後は None",
#     "riichi": "家ごとの立直の状態",
#     "result": "局の結果。参照経路の RoundState.result と同じ形",
#     "passed": "家ごとの見逃しの状態（フリテン）",
#     "melds": "家ごとの副露の列。(型, 番号) の組の列",
#     "kans": "局全体の槓の数",
#     "rinshan_pos": "次に引く嶺上牌の位置"
#   },
#   "処理": ["行動ごとに新しいオブジェクトを作らず、既存の配列を書き換える"],
#   "補足": ["状態は対局の外へ公開しない。外へは参照経路と同じ形の値に変換して渡す"]
# }
class FastRound:
    __slots__ = (
        "wall", "counts", "discards", "taken", "turn", "draw_pos", "last_draw", "riichi", "ippatsu", "double_riichi", "calls",
        "nagashi", "result",
        "passed", "melds", "kans", "rinshan_pos", "reds", "discard_red", "rules", "dealer", "round_wind",
    )

    # JSON-like comment
    # {
    #   "責務": { "__init__": "シードから配牌済みの局を作る" },
    #   "処理": ["牌山を作る", "各家に13枚ずつ、枚数配列として配る", "手番を親（0番）にする"],
    #   "引数": { "seed": "牌山を作るシード", "rules": "この局のルールの設定（既定は雀魂の段位戦）" }
    # }
    def __init__(self, seed: int, rules: RuleSet = DEFAULT_RULES, dealer: int = 0, round_wind: int = 0) -> None:
        # 牌山を作り（赤い5の設定に従う）、先頭から13枚ずつ枚数配列に入れる
        self.rules = rules
        self.wall = build_wall(seed, rules.red_fives)
        self.counts = [[0] * KIND_COUNT for _ in range(SEAT_COUNT)]
        self.reds: list[frozenset] = [frozenset() for _ in range(SEAT_COUNT)]
        for seat in range(SEAT_COUNT):
            for tile in self.wall[seat * HAND_SIZE:(seat + 1) * HAND_SIZE]:
                self.counts[seat][tile_kind(tile)] += 1
                if is_red_tile(tile):
                    self.reds[seat] = self.reds[seat] | {tile_kind(tile)}
        self.discard_red: list[list[bool]] = [[] for _ in range(SEAT_COUNT)]
        self.discards = [[] for _ in range(SEAT_COUNT)]
        # 家ごとの捨て牌が鳴かれたかどうか（捨て牌と同じ順）。履歴（discards）は消さない
        self.taken: list[list[bool]] = [[] for _ in range(SEAT_COUNT)]
        self.dealer = dealer
        self.round_wind = round_wind
        self.turn = dealer
        self.draw_pos = HAND_SIZE * SEAT_COUNT
        self.last_draw: int | None = None
        self.riichi = [False] * SEAT_COUNT
        self.ippatsu = [False] * SEAT_COUNT
        self.double_riichi = [False] * SEAT_COUNT
        self.calls = 0
        self.nagashi = [True] * SEAT_COUNT
        self.result: tuple | None = None
        self.passed = [False] * SEAT_COUNT
        self.melds: list[tuple] = [() for _ in range(SEAT_COUNT)]
        self.kans = 0
        self.rinshan_pos = len(self.wall) - DEAD_WALL_SIZE

    # JSON-like comment
    # {
    #   "責務": { "play_turn": "現在の手番の家が、ツモして和了するか、槓をするか、打牌する。打牌には他家の和了と副露の判定を含む" },
    #   "処理": [
    #     "山が尽きていれば流局とする",
    #     "引いた牌を枚数配列に加える",
    #     "和了形で役があれば tsumo とする",
    #     "declare_kyuushu なら、九種九牌の条件を確かめ、満たせば流局とする",
    #     "加槓・暗槓を行い、嶺上牌を引いて和了を確かめる（上限まで繰り返す）",
    #     "副露していれば単純な規則、そうでなければ打牌の方針に従って捨てる",
    #     "捨て牌に対して _resolve で他家の和了と副露を調べる"
    #   ],
    #   "引数": { "declare_kyuushu": "九種九牌を宣言するなら真（条件を満たさないのに真なら例外）" },
    #   "戻り値": { "event": "tsumo、ron、ryukyoku、discard、call のいずれか" }
    # }
    def play_turn(self, declare_kyuushu: bool = False) -> str:
        # 王牌を除いた山が尽きていれば流局
        live_end = len(self.wall) - DEAD_WALL_SIZE
        if self.draw_pos >= live_end:
            seats = nagashi_seats(self.discards, self.nagashi)
            self.result = ("nagashi", seats) if seats else ("ryukyoku",)
            return "ryukyoku"
        # 引いた牌を、現在の手番の枚数配列に加える
        tile = self.wall[self.draw_pos]
        self.draw_pos += 1
        turn = self.turn
        self._take(turn, tile)
        if self._tsumo_if_win(turn, self.last_draw):
            return "tsumo"
        # 九種九牌の宣言は、第一ツモの直後で条件を満たすときだけ流局とする（満たさなければ例外）
        if declare_kyuushu:
            if not can_declare_kyuushu(self.counts[turn], self.discards, turn, self.calls, self.melds):
                raise RuntimeError("九種九牌が選ばれたが、宣言できる条件を満たしていない")
            self.result = ("ryukyoku",)
            return "ryukyoku"
        # 加槓・暗槓を、できる限り行う
        while self.kans < MAX_KANS:
            options = own_kan_options(self.counts[turn], self.melds[turn])
            if not options:
                break
            # 加槓なら、他家が搶槓（ロン）できるかを先に調べる
            if options[0][0] == MELD_KAN and self._added_kan_robbed(turn, options[0][1]):
                return "ron"
            self._own_kan(turn, options[0])
            if self._four_kan_abort():
                self.result = ("ryukyoku",)
                return "ryukyoku"
            rinshan = self._rinshan_draw(turn)
            if self._tsumo_if_win(turn, rinshan):
                return "tsumo"
        hand = self.counts[turn]
        melds = self.melds[turn]
        # 打牌: 副露していれば単純な規則、そうでなければ打牌の方針に従う
        if melds:
            kind, declare = choose_open_discard(hand), False
        else:
            kind, declare = choose_discard(hand, self.last_draw, self.riichi[turn])
        first_discard = not self.discards[turn]
        self._discard_tile(turn, kind)
        if not is_terminal_or_honor(kind):
            self.nagashi[turn] = False
        if declare:
            self.riichi[turn] = True
            self.ippatsu[turn] = self.rules.ippatsu
            self.double_riichi[turn] = first_discard and self.calls == 0 and self.rules.double_riichi
        else:
            self.ippatsu[turn] = False
        if not self.riichi[turn]:
            self.passed[turn] = False
        self.turn = (turn + 1) % SEAT_COUNT
        self.last_draw = None
        return self._resolve(turn, kind)

    # JSON-like comment
    # {
    #   "責務": { "_resolve": "捨て牌に対して、ロン・副露を順に調べ、局の進行を決める" },
    #   "処理": [
    #     "他家のロンを調べる。3家なら流局、1家か2家ならロン和了とする",
    #     "誰もロンしなければ、大明槓・ポン（どの家でも）かチー（次の家だけ）を調べる",
    #     "大明槓なら嶺上牌を引いて和了を確かめる。四槓散了なら流局とする",
    #     "副露がなければ、四家立直・四風連打の途中流局を調べ、成立すれば流局とする",
    #     "副露があれば、その家の枚数と副露を更新し、続けてその家が打牌する。同じ判定を繰り返す"
    #   ],
    #   "引数": { "discarder": "捨てた家", "kind": "捨てた牌の種類" },
    #   "戻り値": { "event": "ron、ryukyoku、tsumo、call、discard のいずれか" }
    # }
    def _resolve(self, discarder: int, kind: int) -> str:
        called = False
        while True:
            seats, blocked = ron_check(
                self.counts, self.discards, self.riichi, self.passed, self.wall,
                discarder, kind, self.melds, self.kans,
                tuple(len(reds) for reds in self.reds), self.discard_red[discarder][-1],
                open_tanyao=self.rules.open_tanyao,
                ippatsu=self.ippatsu, double_riichi=self.double_riichi,
                dealer=self.dealer, round_wind=self.round_wind,
            )
            for seat in blocked:
                self.passed[seat] = True
            if len(seats) == SEAT_COUNT - 1:
                self.result = ("ryukyoku",)
                return "ryukyoku"
            if seats:
                self.result = ("ron", tuple(seats), discarder)
                return "ron"
            choice = choose_call(
                self.counts, self.melds, self.riichi, discarder, kind,
                kan_allowed=self.kans < MAX_KANS,
            )
            if choice is None:
                # ロンも副露も出ずに打牌が通った時点で、四家立直・四風連打の途中流局を判定する
                if self._four_riichi_abort() or self._four_wind_abort():
                    self.result = ("ryukyoku",)
                    return "ryukyoku"
                return "call" if called else "discard"
            caller, option = choice
            concealed, melds = apply_call(self.counts[caller], self.melds[caller], option, kind)
            self.counts[caller] = concealed
            self.melds[caller] = melds
            # 鳴いた牌が赤い5なら、鳴いた家の副露に赤い5が加わる
            if self.discard_red[discarder][-1]:
                self.reds[caller] = self.reds[caller] | {kind}
            self.turn = caller
            called = True
            # 鳴きが入ると、一発は全ての家で消え、鳴きの回数が増える
            self.calls += 1
            self.ippatsu = [False] * SEAT_COUNT
            # 捨て牌が鳴かれたので、その家は流し満貫の条件を失い、捨て牌を鳴かれたと記録する
            self.nagashi[discarder] = False
            self.taken[discarder][-1] = True
            # 大明槓なら、嶺上牌を引いて和了を確かめる
            if option[0] == MELD_KAN:
                self.kans += 1
                if self._four_kan_abort():
                    self.result = ("ryukyoku",)
                    return "ryukyoku"
                rinshan = self._rinshan_draw(caller)
                if self._tsumo_if_win(caller, rinshan):
                    return "tsumo"
            # 鳴いた家が続けて打牌する（ツモはしない）
            kind = choose_open_discard(self.counts[caller])
            self._discard_tile(caller, kind)
            self.passed[caller] = False
            self.turn = (caller + 1) % SEAT_COUNT
            self.last_draw = None
            discarder = caller

    # JSON-like comment
    # {
    #   "責務": { "_added_kan_robbed": "加槓の牌で、他家がロンできるか（搶槓）を調べる" },
    #   "処理": [
    #     "加槓の牌を他家の手牌に加えて、和了の形と役を調べる（フリテンは見逃し扱い）",
    #     "3家がロンできるなら流局、1〜2家なら、その家へのロンの結果にする（加槓は行わない）",
    #     "搶槓の結果は4番目の要素に牌の種類を持つ（採点で、捨て牌の代わりに使う）"
    #   ],
    #   "引数": { "turn": "加槓をする家", "kind": "加槓の牌の種類" },
    #   "戻り値": { "robbed": "搶槓で局が終わるなら真" }
    # }
    def _added_kan_robbed(self, turn: int, kind: int) -> bool:
        seats, blocked = ron_check(
            self.counts, self.discards, self.riichi, self.passed, self.wall, turn, kind,
            self.melds, self.kans, tuple(len(reds) for reds in self.reds), False,
            open_tanyao=self.rules.open_tanyao, ippatsu=self.ippatsu, double_riichi=self.double_riichi,
            dealer=self.dealer, round_wind=self.round_wind,
        )
        for seat in blocked:
            self.passed[seat] = True
        if len(seats) == SEAT_COUNT - 1:
            self.result = ("ryukyoku",)
            return True
        if seats:
            self.result = ("ron", tuple(seats), turn, kind)
            return True
        return False

    # JSON-like comment
    # {
    #   "責務": { "_tsumo_if_win": "指定の家が指定の牌で和了する形と役を持つなら、ツモ和了の結果にする" },
    #   "引数": { "seat": "手番の家", "tile": "和了牌（直前に引いた牌）" },
    #   "戻り値": { "won": "ツモ和了なら真" }
    # }
    def _tsumo_if_win(self, seat: int, tile: int) -> bool:
        hand = self.counts[seat]
        melds = self.melds[seat]
        if win_form(hand, melds) and win_score(hand, melds, tile, self._context_for(seat, hand)) is not None:
            self.result = ("tsumo", seat)
            return True
        return False

    # JSON-like comment
    # {
    #   "責務": { "_own_kan": "自分の手番の加槓・暗槓を行い、手牌と副露と槓の数を変える" },
    #   "引数": { "seat": "槓をする家", "option": "(型, 番号) の組" }
    # }
    def _own_kan(self, seat: int, option) -> None:
        concealed, melds = apply_own_kan(self.counts[seat], self.melds[seat], option)
        self.counts[seat] = concealed
        self.melds[seat] = melds
        self.kans += 1
        # 槓は鳴きと同じく、一発を消し、鳴きの回数を増やす
        self.calls += 1
        self.ippatsu = [False] * SEAT_COUNT

    # JSON-like comment
    # {
    #   "責務": { "_rinshan_draw": "槓の後に、指定の家が嶺上牌を1枚引く" },
    #   "引数": { "seat": "引く家" },
    #   "戻り値": { "tile": "引いた嶺上牌の種類" }
    # }
    def _rinshan_draw(self, seat: int) -> int:
        tile = self.wall[self.rinshan_pos]
        self.rinshan_pos += 1
        self._take(seat, tile)
        return self.last_draw

    # JSON-like comment
    # {
    #   "責務": { "_take": "指定の家が山の牌を1枚受け取り、手牌と赤い5の状態と直前のツモ牌を更新する" },
    #   "引数": { "seat": "受け取る家", "tile": "山の牌の番号（赤い5を含む）" }
    # }
    def _take(self, seat: int, tile: int) -> None:
        kind = tile_kind(tile)
        self.counts[seat][kind] += 1
        if is_red_tile(tile):
            self.reds[seat] = self.reds[seat] | {kind}
        self.last_draw = kind

    # JSON-like comment
    # {
    #   "責務": { "_discard_tile": "手番の家が1枚捨て、捨て牌と赤い5の状態と鳴かれていない印を更新する" },
    #   "引数": { "seat": "捨てる家", "kind": "捨てる牌の種類" }
    # }
    def _discard_tile(self, seat: int, kind: int) -> None:
        reds_after, red_discarded = red_after_discard(self.reds[seat], self.counts[seat][kind], kind)
        self.counts[seat][kind] -= 1
        self.reds[seat] = reds_after
        self.discards[seat].append(kind)
        self.discard_red[seat].append(red_discarded)
        # 捨て牌は、まだ鳴かれていない状態で記録する（鳴かれたら _resolve で真にする）
        self.taken[seat].append(False)

    # JSON-like comment
    # {
    #   "責務": { "_four_kan_abort": "四槓散了（4つ目の槓で、槓が2人以上の家にまたがる）かを判定する" },
    #   "戻り値": { "abort": "四槓散了なら真" }
    # }
    def _four_kan_abort(self) -> bool:
        if self.kans != MAX_KANS:
            return False
        owners = [seat for seat in range(SEAT_COUNT) if kan_count(self.melds[seat]) > 0]
        return len(owners) > 1

    # JSON-like comment
    # {
    #   "責務": { "_four_riichi_abort": "4家全員が立直している（4人目の立直の打牌が通った）かを判定する" },
    #   "戻り値": { "abort": "4家全員が立直していれば真" },
    #   "補足": ["ロンが出た場合は呼ばれない（ロンなら流局にしない）"]
    # }
    def _four_riichi_abort(self) -> bool:
        return all(self.riichi)

    # JSON-like comment
    # {
    #   "責務": { "_four_wind_abort": "第一巡で4家の第一打が同じ風牌で、鳴きが1度も無いかを判定する" },
    #   "処理": [
    #     "鳴きや加槓・暗槓が1度でもあれば成立しない（第一巡の途中の鳴きを含む）",
    #     "4家がそれぞれ1回ずつ打牌し終えていなければ判定しない",
    #     "4家の第一打が同じ風牌なら成立する"
    #   ],
    #   "戻り値": { "abort": "四風連打なら真" }
    # }
    def _four_wind_abort(self) -> bool:
        if self.calls != 0:
            return False
        if any(len(seat_discards) != 1 for seat_discards in self.discards):
            return False
        first = self.discards[0][0]
        return first in WIND_KINDS and all(seat_discards[0] == first for seat_discards in self.discards)

    # JSON-like comment
    # {
    #   "責務": { "tsumo_score": "直前のツモで和了した場合の点数を求める" },
    #   "戻り値": { "score": "点数の結果。和了でなければ None" }
    # }
    def tsumo_score(self) -> Score | None:
        if self.last_draw is None:
            return None
        hand = self.counts[self.turn]
        return win_score(hand, self.melds[self.turn], self.last_draw, self._context(hand))

    # JSON-like comment
    # {
    #   "責務": { "ron_score": "ロン和了した家の点数を求める" },
    #   "引数": { "seat": "和了した家の座席" },
    #   "戻り値": { "score": "点数の結果。ロンの和了でなければ None" }
    # }
    def ron_score(self, seat: int) -> Score | None:
        if self.result is None or self.result[0] != "ron" or seat not in self.result[1]:
            return None
        discarder = self.result[2]
        # 搶槓なら、和了の牌は加槓の牌（4番目の要素）で、赤い5は数えない
        if len(self.result) > 3:
            kind, win_red = self.result[3], False
        else:
            kind, win_red = self.discards[discarder][-1], self.discard_red[discarder][-1]
        return ron_points(
            self.counts[seat], seat, kind, self.wall, self.riichi[seat], self.melds[seat], self.kans,
            len(self.reds[seat]), win_red, open_tanyao=self.rules.open_tanyao,
            ippatsu=self.ippatsu[seat], double_riichi=self.double_riichi[seat],
            dealer=self.dealer, round_wind=self.round_wind,
        )

    # JSON-like comment
    # {
    #   "責務": { "_context": "手番の家の、ツモ和了の状況（立直、ドラ、親、風）を作る" },
    #   "引数": { "hand": "手番の家の門前の枚数（長さ34）" },
    #   "戻り値": { "ctx": "ツモ和了の状況" }
    # }
    def _context(self, hand: list[int]):
        return self._context_for(self.turn, hand)

    # JSON-like comment
    # {
    #   "責務": { "_context_for": "指定の家の、和了の状況（立直、ドラ、親、風）を作る" },
    #   "引数": { "seat": "和了する家", "hand": "その家の門前の枚数（長さ34）" },
    #   "戻り値": { "ctx": "和了の状況" }
    # }
    def _context_for(self, seat: int, hand: list[int]):
        riichi = self.riichi[seat]
        dora = count_dora(full_counts(hand, self.melds[seat]), self.wall, riichi, self.kans)
        dora += len(self.reds[seat])
        tenhou, chiihou = first_draw_flags(seat, self.discards, self.calls, self.dealer)
        return tsumo_context(seat, riichi=riichi, dora=dora, open_tanyao=self.rules.open_tanyao,
                             ippatsu=self.ippatsu[seat], double_riichi=self.double_riichi[seat],
                             tenhou=tenhou, chiihou=chiihou, dealer=self.dealer, round_wind=self.round_wind)

    # JSON-like comment
    # {
    #   "責務": { "hands": "家ごとの門前の牌を、参照経路と同じ昇順の種類列に変換する" },
    #   "戻り値": { "hands": "家ごとの門前の牌（牌の種類の昇順タプル）" }
    # }
    def hands(self) -> tuple[tuple[int, ...], ...]:
        # 枚数配列を、種類の昇順の列へ展開する
        result = []
        for seat in range(SEAT_COUNT):
            tiles: list[int] = []
            for kind, count in enumerate(self.counts[seat]):
                tiles.extend([kind] * count)
            result.append(tuple(tiles))
        return tuple(result)
