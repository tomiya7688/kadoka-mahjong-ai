"""MJAI のイベントを読み、自分の手牌を追って、打牌・ツモ和了・ロン和了を返す麻雀 AI（bot）。

鳴き（ポン・チー・カン）と立直は行わない。自分の手番のツモ和了とロン和了は、役がある場合に行う。
設計: docs/features/ai-serving-api.md、docs/features/ai-connectors.md
"""

from dataclasses import replace

from mahjong.hand import apply_call, apply_own_kan, call_options, own_kan_options, waits, win_form, win_score
from mahjong.open_hand import MELD_ANKAN, MELD_CHI, MELD_KAN, MELD_PON
from mahjong.dora import dora_of
from mahjong.ron import is_furiten
from mahjong.scoring import Context
from mahjong.shanten import discard_shanten, shanten
from mahjong_app.table_view import TableView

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
#   "責務": { "pick_discard": "卓の状態から、捨てた後の向聴数が最も小さい打牌の種類を選ぶ（既定の打牌の方針）" },
#   "処理": ["捨てた後の向聴数を、牌の種類ごとに求める", "向聴数が最小の種類を選ぶ（同じなら種類の小さい方）"],
#   "引数": { "view": "1家の視点の卓の状態（TableView）" },
#   "戻り値": { "kind": "打牌する牌の種類" }
# }
def pick_discard(view: TableView) -> int:
    after = discard_shanten(list(view.counts), view.fixed_melds)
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
#     "melds": "自分の副露の列（型と番号の組。型は MELD_CHI・MELD_PON）",
#     "forbidden": "鳴いた直後に捨てられない牌の種類（喰い替えの禁止）",
#     "riichi": "自分が立直をしていれば真（立直の後は、摸切りだけにする）",
#     "own_discards": "自分が捨てた牌の種類の列（フリテンの判定に使う）",
#     "last_draw": "直前に自分がツモった牌の種類（摸切りの判定に使う）",
#     "finished": "end_game を受け取ったら真",
#     "policy": "打牌を選ぶ関数（手牌の枚数と副露の数を受け取り、打牌の種類を返す）"
#   },
#   "補足": [
#     "立直は、門前で、捨て牌の後に聴牌になれるときに宣言する（点数と残りの山の枚数は確かめない）",
#     "鳴きはポン・チーと、大明槓（他家の打牌を槓する）は行わない。チーは上家（左隣）からだけ",
#     "自分の暗槓・加槓は、向聴数が悪くならないときだけする"
#   ],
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
        self.melds: list[tuple[str, int]] = []
        self.forbidden: set[int] = set()
        self.riichi = False
        self.dora_kinds: list[int] = []
        self.all_discards: list[list[int]] = [[], [], [], []]
        self.table_riichi = [False, False, False, False]
        self.round_wind_index = 0
        self.meld_reds = 0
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
        if kind == "dahai" and event.get("actor") is not None:
            # 全家の打牌を卓の状態に記録する（打牌の方針が使う）
            self.all_discards[event["actor"]].append(parse_tile(event["pai"])[0])
        if kind == "start_game":
            self.seat = event["id"]
        elif kind == "start_kyoku":
            self.oya = event["oya"]
            self.round_wind = WIND_NAMES.index(event["bakaze"])
            self.dora_kinds = [parse_tile(event["dora_marker"])[0]]
            self.all_discards = [[], [], [], []]
            self.table_riichi = [False, False, False, False]
            self._reset_hand(event["tehais"][self.seat])
        elif kind == "dora":
            self.dora_kinds.append(parse_tile(event["dora_marker"])[0])
        elif kind == "tsumo" and event.get("actor") == self.seat:
            self._add(event["pai"])
            self.last_draw = parse_tile(event["pai"])[0]
            if self._tsumo_win():
                return {"type": "hora", "actor": self.seat, "target": self.seat, "pai": event["pai"]}
            if self.riichi:
                return self._discard(self.last_draw)
            if self._can_riichi():
                return {"type": "reach", "actor": self.seat}
            own = self._own_kan()
            if own is not None:
                return own
            return self._discard()
        elif kind == "reach_accepted" and event.get("actor") is not None:
            self.table_riichi[event["actor"]] = True
        elif kind == "reach" and event.get("actor") == self.seat:
            # 立直の宣言（サーバーの通知）。このあとの打牌は、聴牌を保つ牌にする
            self.riichi = True
            return self._discard(self._tenpai_discard())
        elif kind in ("dahai", "kakan") and event.get("actor") not in (self.seat, None):
            # 他家の打牌（または加槓）でロンできるなら和了する（加槓へのロンは槍槓）
            if self._ron_win(event):
                return {"type": "hora", "actor": self.seat, "target": event["actor"], "pai": event["pai"]}
            call = None if self.riichi or kind == "kakan" else self._choose_call(event)
            if call is not None:
                return call
        elif kind in ("chi", "pon") and event.get("actor") == self.seat:
            # 自分の鳴き（サーバーが返した自分の鳴きの通知）。手牌を更新してから打牌する
            self._call(kind, event)
            return self._discard()
        elif kind in ("ankan", "kakan", "daiminkan") and event.get("actor") == self.seat:
            # 自分の槓の通知。このあと、サーバーが嶺上牌（ツモ）を送るので、打牌はそのときに返す
            self._call(kind, event)
            return {"type": "none"}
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
        self.melds = []
        self.forbidden = set()
        self.riichi = False
        self.meld_reds = 0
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
    #   "責務": { "_call": "自分の鳴き・槓のイベントで、手牌から消費牌を取り除き、副露を更新する" },
    #   "引数": { "kind": "イベントの型（chi・pon・daiminkan・ankan・kakan）", "event": "そのイベント（辞書）" },
    #   "副作用": [
    #     "手牌から消費牌（加槓は加えた牌）を取り除く",
    #     "副露の列を更新する（加槓は、ポンの副露を槓に変える）",
    #     "チーとポンは、鳴いた牌と同じ種類を forbidden に入れる（喰い替え）"
    #   ],
    #   "エラー": { "ValueError": "手牌にない消費牌" }
    # }
    def _call(self, kind: str, event: dict) -> None:
        self.last_draw = None
        # 副露にある赤い5を数える（ドラに数えるため）。消費牌と、鳴いた牌（加槓は加えた牌）
        # 加槓の消費牌は、ポンの時に数えた牌なので、もう一度は数えない（追加牌の赤い5だけを加える）
        if kind != "kakan":
            self.meld_reds += sum(parse_tile(name)[1] for name in event.get("consumed", []))
        if "pai" in event:
            self.meld_reds += parse_tile(event["pai"])[1]
        if kind == "kakan":
            called_kind, _ = parse_tile(event["pai"])
            self._remove(event["pai"])
            self.melds = [(MELD_KAN, called_kind) if meld == (MELD_PON, called_kind) else meld
                          for meld in self.melds]
            return
        for name in event.get("consumed", []):
            self._remove(name)
        if kind == "ankan":
            self.melds.append((MELD_ANKAN, parse_tile(event["consumed"][0])[0]))
            return
        called_kind, _ = parse_tile(event["pai"])
        if kind == "daiminkan":
            self.melds.append((MELD_KAN, called_kind))
            return
        if kind == "pon":
            self.melds.append((MELD_PON, called_kind))
            self.forbidden = {called_kind}
        else:
            seq = [parse_tile(name)[0] for name in event["consumed"]] + [called_kind]
            start = min(seq)
            self.melds.append((MELD_CHI, start))
            # 喰い替え: 鳴いた牌は捨てられない。端で鳴いたときは、順子を完成させる反対側の牌も捨てられない
            self.forbidden = {called_kind}
            if called_kind == start and start % 9 <= 5:
                self.forbidden.add(start + 3)
            if called_kind == start + 2 and start % 9 >= 1:
                self.forbidden.add(start - 1)

    # JSON-like comment
    # {
    #   "責務": { "_can_riichi": "副露のない門前で、役のある聴牌になる打牌があれば、立直を宣言できるかを判定する" },
    #   "処理": ["立直をしていないこと、副露（槓を含む）がないこと", "聴牌になる打牌ごとに、待ちの牌で役のある和了になるかを確かめる"],
    #   "戻り値": { "can": "立直を宣言できるなら真" }
    # }
    def _can_riichi(self) -> bool:
        # 槓をした後は立直しない（暗槓を含む立直は、点数の判定の対象外として避ける）
        if self.riichi or self.melds:
            return False
        ctx = replace(self._context(tsumo=False), riichi=True)
        for discard, value in discard_shanten(self.counts, len(self.melds)).items():
            if value != 0:
                continue
            after = list(self.counts)
            after[discard] -= 1
            # 聴牌の待ちのどれかで、役のある和了になれば、立直できる（役なしの立直はしない）
            for wait in waits(after, self.melds):
                if win_score(after[:wait] + [after[wait] + 1] + after[wait + 1:], self.melds, wait, ctx) is not None:
                    return True
        return False

    # JSON-like comment
    # {
    #   "責務": { "_tenpai_discard": "立直の後の打牌を、聴牌を保つ牌の中から選ぶ（摸切りを優先する）" },
    #   "処理": ["捨てた後に聴牌になる種類を列挙する", "直前のツモの牌があればそれを選ぶ", "なければ種類の小さい方"],
    #   "戻り値": { "kind": "打牌する牌の種類" },
    #   "エラー": { "ValueError": "聴牌を保つ打牌がない（立直の後に、和了形でないなど）" }
    # }
    def _tenpai_discard(self) -> int:
        after = discard_shanten(self.counts, len(self.melds))
        candidates = [kind for kind, value in after.items() if value == 0]
        if not candidates:
            raise ValueError("聴牌を保つ打牌がありません")
        if self.last_draw in candidates:
            return self.last_draw
        return min(candidates)

    # JSON-like comment
    # {
    #   "責務": { "_own_kan": "自分の手番で、向聴数が悪くならない暗槓・加槓があれば、その通知を返す" },
    #   "処理": [
    #     "立直中は槓をしない",
    #     "槓の後の向聴数を、今の向聴数と比べる",
    #     "悪くならない槓のうち最初のものを返す（暗槓は consumed に4枚、加槓は pai と consumed に）"
    #   ],
    #   "戻り値": { "action": "槓の通知の辞書。槓をしないなら None" }
    # }
    def _own_kan(self):
        if self.riichi:
            return None
        current = min(discard_shanten(self.counts, len(self.melds)).values())
        for option in own_kan_options(self.counts, self.melds):
            new_counts, new_melds = apply_own_kan(self.counts, self.melds, option)
            after = min(discard_shanten(new_counts, len(new_melds)).values())
            if after > current:
                continue
            kind_type, kind = option
            if kind_type == MELD_ANKAN:
                return {"type": "ankan", "actor": self.seat, "consumed": self._names(kind, 4)}
            pai = self._names(kind, 1)[0]
            return {"type": "kakan", "actor": self.seat, "pai": pai, "consumed": self._names(kind, 3, skip_red=pai)}
        return None

    # JSON-like comment
    # {
    #   "責務": { "_names": "手牌の同じ種類の牌の名前を、赤い5を優先して count 枚作る" },
    #   "引数": {
    #     "kind": "牌の種類",
    #     "count": "必要な枚数",
    #     "skip_red": "既に別の用途に使う赤い牌の名前（あれば、その分の赤を除く）"
    #   },
    #   "戻り値": { "names": "MJAI の牌の名前の列" }
    # }
    def _names(self, kind: int, count: int, skip_red: str | None = None) -> list[str]:
        reds_left = self.reds[kind]
        if skip_red is not None and parse_tile(skip_red)[1]:
            reds_left -= 1
        names = []
        for _ in range(count):
            red = reds_left > 0
            reds_left -= 1 if red else 0
            names.append(tile_name(kind, red))
        return names

    # JSON-like comment
    # {
    #   "責務": { "_choose_call": "他家の打牌を、ポン・チー・大明槓のどれにするかを決める" },
    #   "処理": [
    #     "鳴ける形（ポン・チー・大明槓）を列挙する。チーは上家の打牌だけに限る",
    #     "大明槓は、嶺上牌を引く前の形で向聴数が悪くならないときだけ。ポン・チーは向聴数が良くなるときだけ",
    #     "鳴いた後の手で、打牌の後の最小の向聴数を求める",
    #     "今の向聴数より小さくなる鳴きのうち、最小のものを選ぶ",
    #     "選んだ鳴きの通知（消費牌つき）を返す。手牌はサーバーの通知を受けてから変える"
    #   ],
    #   "引数": { "event": "他家の打牌のイベント（辞書）" },
    #   "戻り値": { "reply": "鳴きの通知の辞書。鳴かないなら None" }
    # }
    def _choose_call(self, event: dict):
        kind, _ = parse_tile(event["pai"])
        discarder = event["actor"]
        left = (self.seat - 1) % SEAT_COUNT
        current = shanten(self.counts, len(self.melds))
        best = None
        for option in call_options(self.counts, kind):
            option_type, _ = option
            if option_type == MELD_CHI and discarder != left:
                continue
            new_counts, new_melds = apply_call(self.counts, self.melds, option, kind)
            if option_type == MELD_KAN:
                # 大明槓は、嶺上牌を引く前の形（10枚の型）で比べる。悪くならなければ鳴く
                after = shanten(new_counts, len(new_melds))
                ok = after <= current
            else:
                after = min(discard_shanten(new_counts, len(new_melds)).values())
                ok = after < current
            if ok and (best is None or after < best[0]):
                best = (after, option)
        if best is None:
            return None
        _, (option_type, value) = best
        consumed = self._consumed_for_call(option_type, value, kind)
        type_name = {MELD_PON: "pon", MELD_CHI: "chi", MELD_KAN: "daiminkan"}[option_type]
        return {"type": type_name, "actor": self.seat, "target": discarder,
                "pai": event["pai"], "consumed": consumed}

    # JSON-like comment
    # {
    #   "責務": { "_consumed_for_call": "鳴きに使う自分の手牌の牌の名前を、赤い5を優先して作る" },
    #   "引数": {
    #     "option_type": "鳴きの型（MELD_PON または MELD_CHI）",
    #     "value": "チーなら順子の最小の種類、ポンなら牌の種類",
    #     "kind": "鳴く対象の牌の種類"
    #   },
    #   "戻り値": { "names": "消費する自分の手牌の牌の名前の列" }
    # }
    def _consumed_for_call(self, option_type: str, value: int, kind: int) -> list[str]:
        if option_type == MELD_PON:
            return self._names(kind, 2)
        if option_type == MELD_KAN:
            return self._names(kind, 3)
        names = []
        for k in (value, value + 1, value + 2):
            if k != kind:
                names += self._names(k, 1)
        return names

    # JSON-like comment
    # {
    #   "責務": { "_table_view": "今の卓の状態を、打牌の方針に渡す形（TableView）にする" },
    #   "戻り値": { "view": "1家の視点の卓の状態" }
    # }
    def _table_view(self) -> TableView:
        seat_wind = (self.seat - self.oya) % SEAT_COUNT
        return TableView(seat=self.seat, counts=tuple(self.counts), fixed_melds=len(self.melds),
                         dora_kinds=tuple(self.dora_kinds),
                         discards=tuple(tuple(d) for d in self.all_discards),
                         riichi=tuple(self.table_riichi), round_wind=self.round_wind, seat_wind=seat_wind)

    # JSON-like comment
    # {
    #   "責務": { "_context": "和了の状況（親・自風・場風）から、点数計算の文脈を作る" },
    #   "引数": { "tsumo": "ツモ和了なら真" },
    #   "戻り値": { "context": "点数計算の文脈（立直・ドラなしの既定）" }
    # }
    def _context(self, tsumo: bool) -> Context:
        seat_wind = (self.seat - self.oya) % SEAT_COUNT
        return Context(tsumo=tsumo, dealer=self.seat == self.oya, round_wind=self.round_wind,
                       seat_wind=seat_wind, dora=self._dora_total())

    # JSON-like comment
    # {
    #   "責務": { "_dora_total": "自分の手牌と副露にある、ドラと赤ドラの枚数を数える" },
    #   "処理": [
    #     "表示牌の次の牌をドラとして、手牌と副露の枚数を数える",
    #     "手牌にある赤い5を、1枚ずつ数える",
    #     "副露にある赤い5を、鳴きの通知から数えておいたものを足す"
    #   ],
    #   "戻り値": { "dora": "ドラの枚数（表ドラと赤ドラ）" },
    #   "補足": ["裏ドラは数えない。MJAI の開始・通知に裏ドラの表示牌がなく、自分が和了するときまで分からないため"]
    # }
    def _dora_total(self) -> int:
        full = list(self.counts)
        for kind_type, kind in self.melds:
            if kind_type == MELD_CHI:
                for k in (kind, kind + 1, kind + 2):
                    full[k] += 1
            elif kind_type == MELD_PON:
                full[kind] += 3
            else:
                # 大明槓・加槓・暗槓は4枚
                full[kind] += 4
        total = sum(full[dora_of(indicator)] for indicator in self.dora_kinds)
        return total + sum(self.reds) + self.meld_reds

    # JSON-like comment
    # {
    #   "責務": { "_tsumo_win": "直前のツモで、和了形かつ役があるかを判定する" },
    #   "戻り値": { "win": "和了できるなら真" }
    # }
    def _tsumo_win(self) -> bool:
        if self.last_draw is None or not win_form(self.counts, self.melds):
            return False
        return win_score(self.counts, self.melds, self.last_draw, self._context(tsumo=True)) is not None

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
        if not win_form(counts14, self.melds):
            return False
        if is_furiten(self.counts, self.own_discards, self.melds):
            return False
        return win_score(counts14, self.melds, kind, self._context(tsumo=False)) is not None

    # JSON-like comment
    # {
    #   "責務": { "_discard": "手番の打牌を選び、手牌から取り除いて、打牌の行動を作る" },
    #   "処理": ["forced がなければ policy で打牌の種類を選ぶ（喰い替えは禁止する）", "その種類の牌を1枚、手牌から取り除く", "手牌に赤い5が残っていれば、通常の牌から先に捨てる"],
    #   "引数": { "forced": "打牌の種類を呼び出し元が決めるとき、その種類（省略可）" },
    #   "戻り値": { "action": "MJAI の打牌（tsumogiri は、直前のツモと同じ種類なら真）" },
    #   "副作用": "手牌から打牌を取り除き、自分の捨て牌に加え、喰い替えの禁止を解く",
    #   "エラー": { "ValueError": "policy が手牌にない種類を返した" }
    # }
    def _discard(self, forced: int | None = None) -> dict:
        if forced is not None:
            # 立直の後の摸切り、または聴牌を保つ打牌（呼び出し元が選んだ種類）
            kind = forced
        else:
            kind = self.policy(self._table_view())
        if not isinstance(kind, int) or not 0 <= kind < KIND_COUNT or self.counts[kind] == 0:
            raise ValueError(f"手牌にない打牌です: {kind!r}")
        if forced is None and kind in self.forbidden:
            # 喰い替えの禁止に当たるなら、禁止されていない牌から向聴数の最小を選ぶ（既定の方針）
            allowed = [k for k in range(KIND_COUNT) if self.counts[k] and k not in self.forbidden]
            if allowed:
                after = discard_shanten(self.counts, len(self.melds))
                kind = min(allowed, key=lambda k: (after[k], k))
        red = self.reds[kind] > 0 and self.counts[kind] == self.reds[kind]
        self._remove(tile_name(kind, red))
        tsumogiri = kind == self.last_draw
        self.last_draw = None
        self.forbidden = set()
        self.own_discards.append(kind)
        return {"type": "dahai", "actor": self.seat, "pai": tile_name(kind, red), "tsumogiri": tsumogiri}


KNOWN_EVENTS = frozenset({
    "start_game", "start_kyoku", "tsumo", "dahai", "chi", "pon", "daiminkan", "kakan", "ankan", "dora",
    "reach", "reach_accepted", "hora", "ryukyoku", "end_kyoku", "end_game",
})
