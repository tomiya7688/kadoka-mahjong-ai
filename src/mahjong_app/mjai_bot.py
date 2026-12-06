"""MJAI のイベントを読み、自分の手牌を追って、打牌を返す最小の麻雀 AI（bot）。

鳴きと立直は行わない（自分の打牌だけを返す）。他のイベントには `none` を返す。
設計: docs/features/ai-serving-api.md
"""

from mahjong.shanten import discard_shanten

# 牌の種類の数（34種）
KIND_COUNT = 34
# 字牌の名前（東・南・西・北・白・發・中の順。種類は27〜33）
HONOR_NAMES = ("E", "S", "W", "N", "P", "F", "C")
# 赤い5の印（例: 5mr）
RED_SUFFIX = "r"
# 赤い5の印を付けない、通常の牌の名前の部分
PLAIN_SUFFIXES = ("m", "p", "s")


# JSON-like comment
# {
#   "責務": { "parse_tile": "MJAI の牌の名前を、種類（0〜33）と赤い5かどうかに分ける" },
#   "引数": { "name": "MJAI の牌の名前（例: 1m、5pr、E）" },
#   "戻り値": { "kind": "牌の種類（0〜33）", "red": "赤い5なら真" },
#   "エラー": { "ValueError": "牌の名前が不正、または伏せた牌（?）" }
# }
def parse_tile(name: str) -> tuple[int, bool]:
    if name in HONOR_NAMES:
        return 27 + HONOR_NAMES.index(name), False
    red = name.endswith(RED_SUFFIX)
    core = name[:-1] if red else name
    if len(core) == 2 and core[0] in "123456789" and core[1] in PLAIN_SUFFIXES:
        suit = PLAIN_SUFFIXES.index(core[1])
        kind = suit * 9 + int(core[0]) - 1
        if red and core[0] != "5":
            raise ValueError(f"赤い牌は5だけ: {name}")
        return kind, red
    raise ValueError(f"牌の名前が不正です: {name!r}")


# JSON-like comment
# {
#   "責務": { "tile_name": "牌の種類（と赤い5かどうか）から、MJAI の牌の名前を作る" },
#   "引数": { "kind": "牌の種類（0〜33）", "red": "赤い5なら真" },
#   "戻り値": { "name": "MJAI の牌の名前" }
# }
def tile_name(kind: int, red: bool = False) -> str:
    if kind >= 27:
        return HONOR_NAMES[kind - 27]
    suit, number = divmod(kind, 9)
    return f"{number + 1}{PLAIN_SUFFIXES[suit]}" + (RED_SUFFIX if red else "")


# JSON-like comment
# {
#   "責務": { "pick_discard": "手牌から、捨てた後の向聴数が最も小さい打牌の種類を選ぶ" },
#   "処理": ["捨てた後の向聴数を、牌の種類ごとに求める", "向聴数が最小の種類を選ぶ（同じなら種類の小さい方）"],
#   "引数": {
#     "counts": "手牌の牌の種類ごとの枚数（長さ34、打牌の前の14枚）",
#     "fixed_melds": "副露の数"
#   },
#   "戻り値": { "kind": "打牌する牌の種類" }
# }
def pick_discard(counts: list[int], fixed_melds: int) -> int:
    after = discard_shanten(counts, fixed_melds)
    return min(after, key=lambda kind: (after[kind], kind))


# JSON-like comment
# {
#   "責務": { "MjaiBot": "MJAI のイベントを順に受け取り、自分の手番の打牌を返す（手牌を追跡する）" },
#   "フィールド": {
#     "seat": "自分の座席（start_game の id）",
#     "counts": "自分の手牌の種類ごとの枚数（長さ34）",
#     "reds": "自分の手牌にある赤い5の種類ごとの枚数（長さ34）",
#     "fixed_melds": "自分の副露の数",
#     "last_draw": "直前に自分がツモった牌の種類（打牌が摸切りかの判定に使う。鳴きの後は無し）",
#     "finished": "end_game を受け取ったら真",
#     "policy": "打牌を選ぶ関数（手牌の枚数と副露の数を受け取り、打牌の種類を返す）"
#   },
#   "副作用": "自分の手牌を更新する。接続（セッション）ごとに1つ作る"
# }
class MjaiBot:
    def __init__(self, policy=pick_discard):
        self.seat = None
        self.counts = [0] * KIND_COUNT
        self.reds = [0] * KIND_COUNT
        self.fixed_melds = 0
        self.last_draw = None
        self.finished = False
        self.policy = policy

    # JSON-like comment
    # {
    #   "責務": { "handle": "1つの MJAI のイベントを処理し、そのイベントへの応答（行動または none）を返す" },
    #   "処理": [
    #     "start_game で座席を、start_kyoku で手牌を覚える",
    #     "自分のツモと、自分の鳴き・暗槓・加槓の後は、打牌を選んで返す",
    #     "それ以外は none を返す"
    #   ],
    #   "引数": { "event": "MJAI のイベント（辞書）" },
    #   "戻り値": { "reply": "行動の辞書（打牌）または {\"type\": \"none\"}" },
    #   "エラー": { "ValueError": "未知のイベント、牌の名前が不正、手牌の矛盾" }
    # }
    def handle(self, event: dict) -> dict:
        kind = event.get("type")
        if kind == "start_game":
            self.seat = event["id"]
        elif kind == "start_kyoku":
            self._reset_hand(event["tehais"][self.seat])
        elif kind == "tsumo" and event.get("actor") == self.seat:
            self._add(event["pai"])
            self.last_draw = parse_tile(event["pai"])[0]
            return self._discard()
        elif kind in ("chi", "pon", "daiminkan", "ankan", "kakan") and event.get("actor") == self.seat:
            self._call(kind, event)
            return self._discard()
        elif kind == "end_game":
            self.finished = True
        elif kind not in KNOWN_EVENTS:
            raise ValueError(f"未知のイベントです: {kind!r}")
        return {"type": "none"}

    # JSON-like comment
    # {
    #   "責務": { "_reset_hand": "start_kyoku の手牌（自分の13枚）で、手牌の状態を作り直す" },
    #   "引数": { "tiles": "自分の手牌の MJAI の名前の列（伏せた牌は含まない）" },
    #   "副作用": "counts・reds・fixed_melds を作り直す",
    #   "エラー": { "ValueError": "牌の名前が不正" }
    # }
    def _reset_hand(self, tiles: list[str]) -> None:
        self.counts = [0] * KIND_COUNT
        self.reds = [0] * KIND_COUNT
        self.fixed_melds = 0
        self.last_draw = None
        for name in tiles:
            self._add(name)

    # JSON-like comment
    # {
    #   "責務": { "_add": "MJAI の牌の名前を、手牌に1枚加える" },
    #   "引数": { "name": "MJAI の牌の名前" },
    #   "副作用": "counts と reds を増やす"
    # }
    def _add(self, name: str) -> None:
        kind, red = parse_tile(name)
        self.counts[kind] += 1
        if red:
            self.reds[kind] += 1

    # JSON-like comment
    # {
    #   "責務": { "_remove": "MJAI の牌の名前を、手牌から1枚取り除く" },
    #   "引数": { "name": "MJAI の牌の名前" },
    #   "副作用": "counts と reds を減らす",
    #   "エラー": { "ValueError": "手牌にない牌" }
    # }
    def _remove(self, name: str) -> None:
        kind, red = parse_tile(name)
        if self.counts[kind] == 0 or (red and self.reds[kind] == 0):
            raise ValueError(f"手牌にない牌です: {name}")
        self.counts[kind] -= 1
        if red:
            self.reds[kind] -= 1

    # JSON-like comment
    # {
    #   "責務": { "_call": "自分の鳴き・槓のイベントで、手牌と副露の数を更新する" },
    #   "引数": { "kind": "イベントの型", "event": "そのイベント（辞書）" },
    #   "副作用": "手牌から消費牌を取り除き、副露の数を増やす（加槓は副露の数を変えない）"
    # }
    def _call(self, kind: str, event: dict) -> None:
        self.last_draw = None
        if kind == "kakan":
            self._remove(event["pai"])
            return
        for name in event.get("consumed", []):
            self._remove(name)
        self.fixed_melds += 1

    # JSON-like comment
    # {
    #   "責務": { "_discard": "手番の打牌を選び、手牌から取り除いて、打牌の行動を作る" },
    #   "処理": ["policy で打牌の種類を選ぶ", "その種類の牌を1枚、手牌から取り除く", "手牌に赤い5が残っていれば、通常の牌から先に捨てる"],
    #   "戻り値": { "action": "MJAI の打牌（tsumogiri は、直前のツモと同じ種類なら真）" },
    #   "副作用": "手牌から打牌を取り除く"
    # }
    def _discard(self) -> dict:
        kind = self.policy(self.counts, self.fixed_melds)
        red = self.reds[kind] > 0 and self.counts[kind] == self.reds[kind]
        self._remove(tile_name(kind, red))
        tsumogiri = kind == self.last_draw
        self.last_draw = None
        return {"type": "dahai", "actor": self.seat, "pai": tile_name(kind, red), "tsumogiri": tsumogiri}


KNOWN_EVENTS = frozenset({
    "start_kyoku", "tsumo", "dahai", "chi", "pon", "daiminkan", "kakan", "ankan", "dora", "reach",
    "reach_accepted", "hora", "ryukyoku", "end_kyoku", "end_game", "start_game",
})
