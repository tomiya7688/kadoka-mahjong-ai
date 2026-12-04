"""対戦経路: 可変な状態と整数の枚数配列で、局を速く進める。

参照経路（mahjong.reference）と同じ規則を実装する。結果が一致することは差分検証のテストで確かめる。
"""

from mahjong.agari import is_agari
from mahjong.reference import DEAD_WALL_SIZE, HAND_SIZE, SEAT_COUNT
from mahjong.scoring import Score, score_hand, tsumo_context
from mahjong.tiles import KIND_COUNT
from mahjong.wall import build_wall


# JSON-like comment
# {
#   "責務": { "FastRound": "1局の状態を可変に保持し、打牌やツモを直接書き換えて進める" },
#   "フィールド": {
#     "wall": "牌山（牌の種類の列）",
#     "counts": "家ごとの牌の種類別の枚数（長さ34のリストを4つ）",
#     "discards": "家ごとの捨て牌（捨てた順）",
#     "turn": "現在の手番の家（0〜3）",
#     "draw_pos": "次に引く牌の位置"
#   },
#   "処理": ["行動ごとに新しいオブジェクトを作らず、既存の配列を書き換える"],
#   "補足": ["状態は対局の外へ公開しない。外へは参照経路と同じ形の値に変換して渡す"]
# }
class FastRound:
    __slots__ = ("wall", "counts", "discards", "turn", "draw_pos", "last_draw")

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

    # JSON-like comment
    # {
    #   "責務": { "play_turn": "現在の手番の家が、ツモして和了するか、ツモ切りする" },
    #   "処理": ["山が尽きていれば流局とする", "引いた牌を枚数配列に加える", "和了形なら tsumo を返す", "そうでなければ手牌で最も小さい種類を捨てる"],
    #   "戻り値": { "event": "tsumo（和了）、ryukyoku（流局）、discard（打牌）のいずれか" }
    # }
    def play_turn(self) -> str:
        # 王牌を除いた山が尽きていれば流局
        live_end = len(self.wall) - DEAD_WALL_SIZE
        if self.draw_pos >= live_end:
            return "ryukyoku"
        # 引いた牌を、現在の手番の枚数配列に加える
        tile = self.wall[self.draw_pos]
        self.draw_pos += 1
        hand = self.counts[self.turn]
        hand[tile] += 1
        self.last_draw = tile
        # 和了形で役があれば和了として終える（参照経路と同じ規則）
        if is_agari(hand) and score_hand(hand, tile, tsumo_context(self.turn)) is not None:
            return "tsumo"
        # 手牌で最も小さい種類を捨てる（参照経路と同じ規則）
        discard_kind = next(kind for kind, count in enumerate(hand) if count)
        hand[discard_kind] -= 1
        self.discards[self.turn].append(discard_kind)
        self.turn = (self.turn + 1) % SEAT_COUNT
        self.last_draw = None
        return "discard"

    # JSON-like comment
    # {
    #   "責務": { "tsumo_score": "直前のツモで和了した場合の点数を求める" },
    #   "引数": {},
    #   "戻り値": { "score": "点数の結果。和了でなければ None" }
    # }
    def tsumo_score(self) -> Score | None:
        if self.last_draw is None:
            return None
        return score_hand(self.counts[self.turn], self.last_draw, tsumo_context(self.turn))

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
