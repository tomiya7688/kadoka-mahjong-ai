"""対戦経路: 可変な状態と整数の枚数配列で、局を速く進める。

参照経路（mahjong.reference）と同じ規則を実装する。結果が一致することは差分検証のテストで確かめる。
"""

from mahjong.agari import is_agari
from mahjong.dora import count_dora
from mahjong.policy import choose_discard
from mahjong.reference import HAND_SIZE, SEAT_COUNT
from mahjong.ron import ron_check, ron_points
from mahjong.scoring import Score, score_hand, tsumo_context
from mahjong.tiles import KIND_COUNT
from mahjong.wall import DEAD_WALL_SIZE, build_wall


# JSON-like comment
# {
#   "責務": { "FastRound": "1局の状態を可変に保持し、打牌やツモを直接書き換えて進める" },
#   "フィールド": {
#     "wall": "牌山（牌の種類の列）",
#     "counts": "家ごとの牌の種類別の枚数（長さ34のリストを4つ）",
#     "discards": "家ごとの捨て牌（捨てた順）",
#     "turn": "現在の手番の家（0〜3）",
#     "draw_pos": "次に引く牌の位置",
#     "last_draw": "直前のツモ牌の種類。打牌の後と配牌直後は None",
#     "riichi": "家ごとの立直の状態",
#     "result": "局の結果。参照経路の RoundState.result と同じ形"
#   },
#   "処理": ["行動ごとに新しいオブジェクトを作らず、既存の配列を書き換える"],
#   "補足": ["状態は対局の外へ公開しない。外へは参照経路と同じ形の値に変換して渡す"]
# }
class FastRound:
    __slots__ = ("wall", "counts", "discards", "turn", "draw_pos", "last_draw", "riichi", "result", "passed")

    # JSON-like comment
    # {
    #   "責務": { "__init__": "シードから配牌済みの局を作る" },
    #   "処理": ["牌山を作る", "各家に13枚ずつ、枚数配列として配る", "手番を親（0番）にする"],
    #   "引数": { "seed": "牌山を作るシード" }
    # }
    def __init__(self, seed: int) -> None:
        # 牌山を作り、先頭から13枚ずつ枚数配列に入れる
        self.wall = build_wall(seed)
        self.counts = [[0] * KIND_COUNT for _ in range(SEAT_COUNT)]
        for seat in range(SEAT_COUNT):
            for kind in self.wall[seat * HAND_SIZE:(seat + 1) * HAND_SIZE]:
                self.counts[seat][kind] += 1
        self.discards = [[] for _ in range(SEAT_COUNT)]
        self.turn = 0
        self.draw_pos = HAND_SIZE * SEAT_COUNT
        self.last_draw: int | None = None
        self.riichi = [False] * SEAT_COUNT
        self.result: tuple | None = None
        # 見逃しの状態（フリテン）。同巡は自分の打牌で解除、立直中は局の終わりまで
        self.passed = [False] * SEAT_COUNT

    # JSON-like comment
    # {
    #   "責務": { "play_turn": "現在の手番の家が、ツモして和了するか、打牌する。打牌には他家のロンの判定を含む" },
    #   "処理": [
    #     "山が尽きていれば流局とする",
    #     "引いた牌を枚数配列に加える",
    #     "和了形で役があれば tsumo とする",
    #     "そうでなければ打牌の方針に従って捨てる",
    #     "他家のロンを調べ、3家なら流局、1家か2家ならロンとする",
    #     "誰もロンしなければ discard とする"
    #   ],
    #   "戻り値": { "event": "tsumo、ron、ryukyoku、discard のいずれか" }
    # }
    def play_turn(self) -> str:
        # 王牌を除いた山が尽きていれば流局
        live_end = len(self.wall) - DEAD_WALL_SIZE
        if self.draw_pos >= live_end:
            self.result = ("ryukyoku",)
            return "ryukyoku"
        # 引いた牌を、現在の手番の枚数配列に加える
        tile = self.wall[self.draw_pos]
        self.draw_pos += 1
        turn = self.turn
        hand = self.counts[turn]
        hand[tile] += 1
        self.last_draw = tile
        # 和了形で役があれば和了として終える（参照経路と同じ規則）
        if is_agari(hand) and score_hand(hand, tile, self._context(hand)) is not None:
            self.result = ("tsumo", turn)
            return "tsumo"
        # 打牌の方針に従って捨てる（参照経路と同じ規則）
        kind, declare = choose_discard(hand, tile, self.riichi[turn])
        hand[kind] -= 1
        self.discards[turn].append(kind)
        if declare:
            self.riichi[turn] = True
        if not self.riichi[turn]:
            self.passed[turn] = False
        self.turn = (turn + 1) % SEAT_COUNT
        self.last_draw = None
        # 他家のロンを調べる（捨てた家の次から順に）
        seats, blocked = ron_check(self.counts, self.discards, self.riichi, self.passed, self.wall, turn, kind)
        for seat in blocked:
            self.passed[seat] = True
        if len(seats) == SEAT_COUNT - 1:
            self.result = ("ryukyoku",)
            return "ryukyoku"
        if seats:
            self.result = ("ron", tuple(seats), turn)
            return "ron"
        return "discard"

    # JSON-like comment
    # {
    #   "責務": { "tsumo_score": "直前のツモで和了した場合の点数を求める" },
    #   "戻り値": { "score": "点数の結果。和了でなければ None" }
    # }
    def tsumo_score(self) -> Score | None:
        if self.last_draw is None:
            return None
        hand = self.counts[self.turn]
        return score_hand(hand, self.last_draw, self._context(hand))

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
        kind = self.discards[discarder][-1]
        return ron_points(self.counts[seat], seat, kind, self.wall, self.riichi[seat])

    # JSON-like comment
    # {
    #   "責務": { "_context": "手番の家の、ツモ和了の状況（立直、ドラ、親、風）を作る" },
    #   "引数": { "hand": "手番の家の手牌の枚数（長さ34）" },
    #   "戻り値": { "ctx": "ツモ和了の状況" }
    # }
    def _context(self, hand: list[int]):
        riichi = self.riichi[self.turn]
        dora = count_dora(hand, self.wall, riichi)
        return tsumo_context(self.turn, riichi=riichi, dora=dora)

    # JSON-like comment
    # {
    #   "責務": { "hands": "家ごとの手牌を、参照経路と同じ昇順の種類列に変換する" },
    #   "戻り値": { "hands": "家ごとの手牌（牌の種類の昇順タプル）" }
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
