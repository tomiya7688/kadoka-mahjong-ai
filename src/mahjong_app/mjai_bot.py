"""MJAI のイベントを読み、自分の手牌を追って、打牌・ツモ和了・ロン和了を返す麻雀 AI（bot）。

鳴き（ポン・チー・カン）と立直は行わない。自分の手番のツモ和了とロン和了は、役がある場合に行う。
設計: docs/features/ai-serving-api.md、docs/features/ai-connectors.md
"""

from mahjong.hand import win_form, win_score
from mahjong.ron import is_furiten
from mahjong.scoring import Context
from mahjong.shanten import discard_shanten

# 牌の種類の数（34種）
KIND_COUNT = 34
# 字牌の名前（東・南・西・北・白・發・中の順。種類は27〜33）
HONOR_NAMES = ("E", "S", "W", "N", "P", "F", "C")
# 赤い5の印（例: 5mr）
RED_SUFFIX = "r"
# 数牌の色の名前（萬・筒・索の順）
PLAIN_SUFFIXES = ("m", "p", "s")
# 家の数
SEAT_COUNT = 4
# 風の名前（場風・自風の番号は 0〜3）
WIND_NAMES = ("E", "S", "W", "N")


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
#   "責務": { "pick_discard": "手牌から、捨てた後の向聴数が最も小さい打牌の種類を選ぶ（既定の打牌の方針）" },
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
#   "責務": { "MjaiBot": "MJAI のイベントを順に受け取り、自分の手番の応答（打牌・和了）を返す（手牌を追跡する）" },
#   "フィールド": {
#     "seat": "自分の座席（start_game の id）",
#     "oya": "親の座席（start_kyoku の oya）",
#     "round_wind": "場風（0 東、1 南、2 西、3 北）",
#     "counts": "自分の手牌の種類ごとの枚数（長さ34）",
#     "reds": "自分の手牌にある赤い5の種類ごとの枚数（長さ34）",
#     "own_discards": "自分が捨てた牌の種類の列（フリテンの判定に使う）",
#     "last_draw": "直前に自分がツモった牌の種類（摸切りの判定に使う）",
#     "finished": "end_game を受け取ったら真",
#     "policy": "打牌を選ぶ関数（手牌の枚数と副露の数を受け取り、打牌の種類を返す）"
#   },
#   "補足": ["鳴きをしないので、自分の副露は作らない（副露の数は 0 のまま）"],
#   "副作用": "自分の手牌を更新する。接続（セッション）ごとに1つ作る"
# }
class MjaiBot:
    def __init__(self, policy=pick_discard):
        self.seat = None
        self.oya = 0
        self.round_wind = 0
        self.counts = [0] * KIND_COUNT
        self.reds = [0] * KIND_COUNT
        self.own_discards: list[int] = []
        self.last_draw = None
        self.finished = False
        self.policy = policy

    # JSON-like comment
    # {
    #   "責務": { "handle": "1つの MJAI のイベントを処理し、そのイベントへの応答（行動または none）を返す" },
    #   "処理": [
    #     "start_game で座席を、start_kyoku で手牌・親・場風を覚える",
    #     "自分のツモでは、和了できれば和了し、そうでなければ打牌を返す",
    #     "他家の打牌で、自分がロンできれば和了を返す",
    #     "それ以外は none を返す"
    #   ],
    #   "引数": { "event": "MJAI のイベント（辞書）" },
    #   "戻り値": { "reply": "行動の辞書（打牌・和了）または {\"type\": \"none\"}" },
    #   "エラー": { "ValueError": "未知のイベント、牌の名前が不正、手牌の矛盾" }
    # }
    def handle(self, event: dict) -> dict:
        kind = event.get("type")
        if kind == "start_game":
            self.seat = event["id"]
        elif kind == "start_kyoku":
            self.oya = event["oya"]
            self.round_wind = WIND_NAMES.index(event["bakaze"])
            self._reset_hand(event["tehais"][self.seat])
        elif kind == "tsumo" and event.get("actor") == self.seat:
            self._add(event["pai"])
            self.last_draw = parse_tile(event["pai"])[0]
            if self._tsumo_win():
                return {"type": "hora", "actor": self.seat, "target": self.seat, "pai": event["pai"]}
            return self._discard()
        elif kind == "dahai" and event.get("actor") != self.seat and event.get("actor") is not None:
            if self._ron_win(event):
                return {"type": "hora", "actor": self.seat, "target": event["actor"], "pai": event["pai"]}
        elif kind in ("chi", "pon", "daiminkan", "ankan", "kakan") and event.get("actor") == self.seat:
            # 自分が鳴く（鳴きは行わないが、受け取ったら手牌を正しく保つ）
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
    #   "副作用": "counts・reds・own_discards・last_draw を作り直す",
    #   "エラー": { "ValueError": "牌の名前が不正" }
    # }
    def _reset_hand(self, tiles: list[str]) -> None:
        self.counts = [0] * KIND_COUNT
        self.reds = [0] * KIND_COUNT
        self.own_discards = []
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
    #   "責務": { "_call": "自分の鳴き・槓のイベントで、手牌から消費牌を取り除く" },
    #   "引数": { "kind": "イベントの型", "event": "そのイベント（辞書）" },
    #   "副作用": "手牌から消費牌を取り除く（加槓は加えた牌を取り除く）",
    #   "補足": ["自分は鳴かないので、この経路は他の経路（MJAI の再生など）のための安全策"]
    # }
    def _call(self, kind: str, event: dict) -> None:
        self.last_draw = None
        if kind == "kakan":
            self._remove(event["pai"])
            return
        for name in event.get("consumed", []):
            self._remove(name)

    # JSON-like comment
    # {
    #   "責務": { "_context": "和了の状況（親・自風・場風）から、点数計算の文脈を作る" },
    #   "引数": { "tsumo": "ツモ和了なら真" },
    #   "戻り値": { "context": "点数計算の文脈（立直・ドラなしの既定）" }
    # }
    def _context(self, tsumo: bool) -> Context:
        seat_wind = (self.seat - self.oya) % SEAT_COUNT
        return Context(tsumo=tsumo, dealer=self.seat == self.oya, round_wind=self.round_wind,
                       seat_wind=seat_wind)

    # JSON-like comment
    # {
    #   "責務": { "_tsumo_win": "直前のツモで、和了形かつ役があるかを判定する" },
    #   "戻り値": { "win": "和了できるなら真" }
    # }
    def _tsumo_win(self) -> bool:
        if self.last_draw is None or not win_form(self.counts, []):
            return False
        return win_score(self.counts, [], self.last_draw, self._context(tsumo=True)) is not None

    # JSON-like comment
    # {
    #   "責務": { "_ron_win": "他家の打牌で、自分がロンして和了できるかを判定する（フリテンは和了できない）" },
    #   "引数": { "event": "他家の打牌のイベント（辞書）" },
    #   "戻り値": { "win": "ロンできるなら真" }
    # }
    def _ron_win(self, event: dict) -> bool:
        kind, _ = parse_tile(event["pai"])
        counts14 = list(self.counts)
        counts14[kind] += 1
        if not win_form(counts14, []):
            return False
        if is_furiten(self.counts, self.own_discards, ()):
            return False
        return win_score(counts14, [], kind, self._context(tsumo=False)) is not None

    # JSON-like comment
    # {
    #   "責務": { "_discard": "手番の打牌を選び、手牌から取り除いて、打牌の行動を作る" },
    #   "処理": ["policy で打牌の種類を選ぶ", "その種類の牌を1枚、手牌から取り除く", "手牌に赤い5が残っていれば、通常の牌から先に捨てる"],
    #   "戻り値": { "action": "MJAI の打牌（tsumogiri は、直前のツモと同じ種類なら真）" },
    #   "副作用": "手牌から打牌を取り除き、自分の捨て牌に加える",
    #   "エラー": { "ValueError": "policy が手牌にない種類を返した" }
    # }
    def _discard(self) -> dict:
        kind = self.policy(self.counts, 0)
        if not isinstance(kind, int) or not 0 <= kind < KIND_COUNT or self.counts[kind] == 0:
            raise ValueError(f"手牌にない打牌です: {kind!r}")
        red = self.reds[kind] > 0 and self.counts[kind] == self.reds[kind]
        self._remove(tile_name(kind, red))
        tsumogiri = kind == self.last_draw
        self.last_draw = None
        self.own_discards.append(kind)
        return {"type": "dahai", "actor": self.seat, "pai": tile_name(kind, red), "tsumogiri": tsumogiri}


KNOWN_EVENTS = frozenset({
    "start_game", "start_kyoku", "tsumo", "dahai", "chi", "pon", "daiminkan", "kakan", "ankan", "dora",
    "reach", "reach_accepted", "hora", "ryukyoku", "end_kyoku", "end_game",
})
