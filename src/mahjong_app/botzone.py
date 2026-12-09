"""Botzone の麻雀（Chinese Standard Mahjong）の入出力の形式で動く bot。

Botzone は、判定サーバーが要求（request）を1行ずつ送り、bot が応答（response）を1行返す。
要求の履歴（過去の要求と応答）は毎回すべて渡される。この版は、打牌（PLAY）に加えて、
ポン・チー・槓・和了（HU）も返す。和了は番種計算（8翻以上）で判定し、絶張・槓の標記を付ける。
設計: docs/features/ai-connectors.md（Botzone の仕様: https://wiki.botzone.org.cn/index.php?title=Chinese-Standard-Mahjong/en）
"""

import json

from mahjong.shanten import discard_shanten, shanten
from mahjong_app.fan_calculator import FanError, calculate_fan
from mahjong_app.fan_tiles import (
    PACK_TYPE_CHOW,
    PACK_TYPE_KONG,
    PACK_TYPE_PUNG,
    WIN_FLAG_DISCARD,
    WIN_FLAG_SELF_DRAWN,
    WIN_FLAG_4TH_TILE,
    WIN_FLAG_ABOUT_KONG,
    WIN_FLAG_WALL_LAST,
    make_pack,
)

# 牌の種類の数（34種）
KIND_COUNT = 34
# Botzone の牌の名前の接頭語と、種類の範囲（W は萬、B は筒、T は索）
SUIT_PREFIX = {"W": 0, "B": 9, "T": 18}
# 字牌: F1〜F4 は東・南・西・北（種類 27〜30）、J1 は中（赤）・J2 は發（緑）・J3 は白（種類 33・32・31）
WIND_KINDS = {"F1": 27, "F2": 28, "F3": 29, "F4": 30}
DRAGON_KINDS = {"J1": 33, "J2": 32, "J3": 31}
# 花牌（手牌の対象外）の接頭語
FLOWER_PREFIX = "H"
# 手牌の初期の枚数
INITIAL_HAND_SIZE = 13
# 応答の既定（何もしない）
PASS = "PASS"
# 和了に必要な翻数（花牌を除く。審判の 8 + 花牌数 の 8 に当たる）
MIN_FAN = 8
# 山（牌墙）は座席ごとに 34 枚（136 枚を4等分。審判の既定）。残り枚数は、槓の条件の確認に使う
WALL_PER_SEAT = 34


# JSON-like comment
# {
#   "責務": { "tile_kind_of": "Botzone の牌の名前（W1、B5、F1、J3 など）を、牌の種類（0〜33）に変える" },
#   "引数": { "name": "Botzone の牌の名前" },
#   "戻り値": { "kind": "牌の種類（0〜33）" },
#   "エラー": { "ValueError": "花牌（H）や、不正な名前" }
# }
# JSON-like comment
# {
#   "責務": { "_fan_tile_of": "牌の種類（0〜33）を、番種計算の牌の値（0x11 など）に変える" },
#   "引数": { "kind": "牌の種類（0〜33）" },
#   "戻り値": { "tile": "番種計算の牌の値" },
#   "補足": [ "万は0x1x、索（Botzoneの T）は0x2x、筒（Botzoneの B）は0x3x、字牌は東南西北=0x41〜0x44、中発白=0x45〜0x47" ]
# }
def _fan_tile_of(kind: int) -> int:
    if kind < 9:
        return 0x11 + kind
    if kind < 18:
        return 0x31 + (kind - 9)
    if kind < 27:
        return 0x21 + (kind - 18)
    if kind < 31:
        return 0x41 + (kind - 27)
    # 中（33）、發（32）、白（31）
    return {33: 0x45, 32: 0x46, 31: 0x47}[kind]


def tile_kind_of(name: str) -> int:
    if name in WIND_KINDS:
        return WIND_KINDS[name]
    if name in DRAGON_KINDS:
        return DRAGON_KINDS[name]
    prefix, number = name[:1], name[1:]
    if prefix in SUIT_PREFIX and number.isdigit() and 1 <= int(number) <= 9:
        return SUIT_PREFIX[prefix] + int(number) - 1
    raise ValueError(f"Botzone の牌の名前が不正です（花牌を含む）: {name!r}")


# JSON-like comment
# {
#   "責務": { "tile_name_of": "牌の種類から、Botzone の牌の名前を作る" },
#   "引数": { "kind": "牌の種類（0〜33）" },
#   "戻り値": { "name": "Botzone の牌の名前" }
# }
def tile_name_of(kind: int) -> str:
    if kind >= 27:
        for name, value in {**WIND_KINDS, **DRAGON_KINDS}.items():
            if value == kind:
                return name
        raise ValueError(f"字牌の種類が不正です: {kind}")
    prefix = {0: "W", 1: "B", 2: "T"}[kind // 9]
    return f"{prefix}{kind % 9 + 1}"


# JSON-like comment
# {
#   "責務": { "parse_input": "Botzone の入力（単純な形式または JSON の形式）を、要求の列と応答の列に分ける" },
#   "処理": [
#     "先頭が { なら JSON として、requests と responses を読む",
#     "そうでなければ、先頭の行の数（現在の要求の番号）を読み、過去の要求と応答を1行ずつ読む",
#     "最後の要求を、要求の列の末尾に加える"
#   ],
#   "引数": { "text": "判定サーバーからの入力全体" },
#   "戻り値": { "requests": "要求の文字列の列（最後が今の要求）", "responses": "過去の応答の文字列の列" },
#   "エラー": { "ValueError": "入力の形式が不正" }
# }
def parse_input(text: str) -> tuple[list[str], list[str]]:
    stripped = text.lstrip()
    if stripped.startswith("{"):
        data = json.loads(stripped)
        requests = [str(line).strip() for line in data["requests"]]
        responses = [str(line).strip() for line in data.get("responses", [])]
        if len(responses) != len(requests) - 1:
            raise ValueError("要求の数と応答の数が合わない")
        return requests, responses
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise ValueError("入力が空です")
    turn = int(lines[0])
    if turn < 1 or len(lines) != 2 * (turn - 1) + 2:
        raise ValueError("単純な入力の行数が、現在の番号と合わない")
    requests = lines[1::2]
    responses = lines[2::2]
    return requests, responses


# JSON-like comment
# {
#   "責務": { "decide_response": "今の要求への応答を作る（過去の要求と応答から手牌・副露・見えた枚数を組み直し、和了・槓・打牌・鳴きを選ぶ）" },
#   "処理": [
#     "過去の要求を順に処理し、初期の手牌（1）、ツモ（2）、他家の打牌・鳴き・槓を手牌、副露、見えた枚数に反映する",
#     "過去の応答が PLAY・PENG・CHI・GANG・BUGANG なら、その打牌と消費牌を手牌から除き、槓の後の自摸を嶺上牌として記録する",
#     "今の要求が 2（ツモ）なら、和了（HU）か、向聴数が悪くならない暗槓・補槓（GANG・BUGANG）か、向聴数が最小の打牌（PLAY）を選ぶ",
#     "今の要求が他家の PLAY なら、和了（HU、番種計算で判定）か、上家（左隣）の打牌にチー、他の家の打牌にポンや明槓をし、向聴数が良くなるときだけ鳴く",
#     "今の要求が他家の補槓（BUGANG）なら、抢槓（HU）を判定する。それ以外は PASS を返す"
#   ],
#   "引数": { "requests": "要求の列（最後が今の要求）", "responses": "過去の応答の列" },
#   "戻り値": { "response": "応答の1行（PLAY X、PENG X、CHI 中の牌 X、GANG、BUGANG X、HU、または PASS）" },
#   "エラー": { "ValueError": "要求の形式が不正、または手牌が矛盾する" },
#   "補足": ["左隣は座席番号が1つ前の家（MJAI と同じ向き）と仮定する。Botzone の wiki は、チーは左隣の打牌だけと定めている"]
# }
def decide_response(requests: list[str], responses: list[str]) -> str:
    state = _Table()
    for index, request in enumerate(requests):
        is_current = index == len(requests) - 1
        response = None if is_current else responses[index]
        answer = state.apply(request, response, is_current)
        if is_current:
            return answer
    return PASS


# JSON-like comment
# {
#   "責務": { "_Table": "Botzone の1局の手牌と副露を、要求の順に組み立てる" },
#   "フィールド": {
#     "me": "自分の座席（最初の要求で決まる）",
#     "counts": "門前の牌の種類ごとの枚数（長さ34）",
#     "fixed": "副露の数",
#     "shown": "卓に見えている牌の種類ごとの枚数（長さ34）。審判の shownTile に当たり、絶張の判定に使う",
#     "last_discard": "直前の打牌の種類（他家の打牌、または自分の打牌）。明槓の牌を決める",
#     "after_own_kong": "自分が直前に槓をしたか。次の自摸が嶺上牌であることを表す"
#   }
# }
class _Table:
    def __init__(self):
        self.me = 0
        self.counts = [0] * KIND_COUNT
        self.fixed = 0
        # 自分の副露（種類、牌の種類）と、圏風、自分の花牌の数（和了の判定に使う）
        self.packs = []
        self.quan = 0
        self.flowers = 0
        # 各座席の山の残り枚数（審判は槓の前に、自分と次の座席の山が空でないことを求める）
        self.wall = [0, 0, 0, 0]
        # 卓に見えている各牌の枚数（審判の shownTile に当たる。打牌・副露を数え、自分の手牌は数えない）
        self.shown = [0] * KIND_COUNT
        # 直前の打牌（他家の明槓は、直前の打牌を副露にするため）。山から引いた後は None
        self.last_discard = None
        # 自分が直前に槓をした（次の自摸が嶺上牌になる）
        self.after_own_kong = False

    # JSON-like comment
    # {
    #   "責務": { "apply": "1つの要求を反映し、今の要求なら応答を返す" },
    #   "引数": {
    #     "request": "要求の1行",
    #     "response": "その要求への過去の応答（今の要求なら None）",
    #     "is_current": "今の要求なら真"
    #   },
    #   "戻り値": { "answer": "今の要求への応答（今の要求でなければ None）" }
    # }
    def apply(self, request: str, response, is_current: bool):
        parts = request.split()
        if not parts:
            raise ValueError("空の要求があります")
        code = parts[0]
        if code == "0":
            self.me = int(parts[1])
            self.quan = int(parts[2]) if len(parts) > 2 else 0
            return PASS if is_current else None
        if code == "1":
            # 初期の手牌: 花牌の数の4つの後の13枚
            cards = parts[5:5 + INITIAL_HAND_SIZE]
            if len(cards) != INITIAL_HAND_SIZE:
                raise ValueError("初期の手牌の枚数が合わない")
            # 初期の花牌の数は、先頭の4つのうち自分の座席の位置にある
            self.flowers = int(parts[1 + self.me])
            # 初配牌は13枚と、引いた花牌の分だけ山から取られる
            self.wall = [WALL_PER_SEAT - INITIAL_HAND_SIZE - int(parts[1 + seat]) for seat in range(4)]
            for name in cards:
                self.counts[tile_kind_of(name)] += 1
            return PASS if is_current else None
        if code == "2":
            self.counts[tile_kind_of(parts[1])] += 1
            self.wall[self.me] -= 1
            # 自分の槓の後の自摸は嶺上牌（嶺上開花の標記）。この自摸で、直前の槓の記録は消費する
            about_kong = self.after_own_kong
            self.after_own_kong = False
            self.last_discard = None
            if not is_current:
                self._apply_own_response(response, None)
                return None
            if sum(self.counts) + 3 * self.fixed > INITIAL_HAND_SIZE + 1:
                raise ValueError("手牌の枚数が多すぎる")
            # 自摸の和了なら、打牌せず和了する
            if self._is_win(tile_kind_of(parts[1]), self_drawn=True, actor=self.me, about_kong=about_kong):
                return "HU"
            # 槓をした方が向聴数が悪くならないなら、槓をする
            kong = self._own_kong_response(tile_kind_of(parts[1]))
            if kong is not None:
                self.after_own_kong = True
                return kong
            after = discard_shanten(self.counts, self.fixed)
            kind = min(after, key=lambda k: (after[k], k))
            return f"PLAY {tile_name_of(kind)}"
        if code == "3" and len(parts) >= 3 and parts[2] == "DRAW":
            # 他家の引き牌（山から1枚減る）。直前の打牌は、もう明槓の対象にならない
            self.wall[int(parts[1])] -= 1
            self.last_discard = None
            return PASS if is_current else None
        if code == "3" and len(parts) >= 3 and parts[2] in ("GANG", "BUGANG"):
            # 槓の通知。補槓は、ポンの3枚に1枚加わって見えている枚数が4になる（審判と同じ順）
            if parts[2] == "BUGANG":
                kind = tile_kind_of(parts[3])
                self.shown[kind] += 1
                if is_current and int(parts[1]) != self.me \
                        and self._is_win(kind, self_drawn=False, actor=int(parts[1]), about_kong=True):
                    return "HU"
            elif self.last_discard is not None:
                # 明槓は、直前の他家の打牌（3枚と合わせて4枚）。暗槓は牌名が無く、見えない
                self.shown[self.last_discard] += 3
                self.last_discard = None
            return PASS if is_current else None
        if code == "3" and len(parts) >= 4 and parts[2] == "BUHUA":
            # 花牌の通知。自分の花牌なら数える
            self.wall[int(parts[1])] -= 1
            if int(parts[1]) == self.me:
                self.flowers += 1
            return PASS if is_current else None
        if code == "3" and len(parts) >= 4 and parts[2] == "PLAY" and int(parts[1]) != self.me:
            claimed = tile_kind_of(parts[3])
            # 審判は、打牌を見えた枚数に数えるのは全員が鳴かなかった後。ロンの判定は、数える前の枚数で行う
            before = self.shown[claimed]
            if is_current and self._is_win(claimed, self_drawn=False, actor=int(parts[1]), visible=before):
                return "HU"
            self.shown[claimed] += 1
            self.last_discard = claimed
            if is_current:
                return self._claim_or_pass(int(parts[1]), claimed)
            self._apply_own_response(response, claimed)
            return None
        if code == "3" and len(parts) >= 4 and parts[2] == "PENG":
            # 審判の通知の牌は、鳴いた後の新しい打牌。鳴かれた打牌（直前の打牌）は、手牌の2枚と合わせて3枚になる
            called = self.last_discard
            if called is not None:
                self.shown[called] += 2
            self.shown[tile_kind_of(parts[3])] += 1
            self.last_discard = tile_kind_of(parts[3])
            return self._pass_or_none(is_current, response, None)
        if code == "3" and len(parts) >= 5 and parts[2] == "CHI":
            # 通知の CHI c X は、順子（中の牌 c）の3枚と、X が鳴いた後の新しい打牌。鳴かれた打牌は既に1枚数えてある
            called = self.last_discard
            if called is not None:
                for kind in _sequence_of(tile_kind_of(parts[3])):
                    if kind != called:
                        self.shown[kind] += 1
            self.shown[tile_kind_of(parts[4])] += 1
            self.last_discard = tile_kind_of(parts[4])
            return self._pass_or_none(is_current, response, None)
        if not is_current:
            self._apply_own_response(response, None)
            return None
        return PASS

    def _pass_or_none(self, is_current: bool, response, claimed):
        # JSON-like comment
        # {
        #   "責務": { "_pass_or_none": "他家の通知に対する応答を決める（今の要求なら PASS、過去なら自分の応答を反映する）" },
#   "処理": [ "今の要求なら PASS を返す", "過去の要求なら、自分の応答を手牌と副露に反映して None を返す" ],
        #   "引数": {
        #     "is_current": "今の要求なら真",
        #     "response": "その要求への過去の応答（今の要求なら None）",
        #     "claimed": "鳴いた対象の打牌の種類（使わない場合は None）"
        #   },
        #   "戻り値": { "answer": "今の要求なら PASS、過去なら None" }
        # }
        if is_current:
            return PASS
        self._apply_own_response(response, claimed)
        return None

    # JSON-like comment
    # {
    #   "責務": { "_apply_own_response": "過去の自分の応答（PLAY・PENG・CHI・GANG・BUGANG）を手牌と副露に反映し、打牌は見えた枚数に数え、槓の後の自摸を嶺上牌として記録する" },
    #   "引数": {
    #     "response": "自分の過去の応答（PASS なら何もしない）",
    #     "claimed": "鳴いた対象の打牌の種類（PENG・CHI のときだけ。PLAY のときは None）"
    #   },
    #   "副作用": {
    #     "counts・fixed・packs": "手牌から打牌と消費牌を除き、鳴いたときは副露の数を増やす",
    #     "shown・last_discard": "自分の打牌を見えた枚数に数え、直前の打牌にする",
    #     "after_own_kong": "自分の槓の応答なら真にする"
    #   },
    #   "補足": [
    #     "PENG d は、直前の他家の打牌（claimed）を2枚使い、d を捨てる",
    #     "CHI m d は、順子（中の牌 m）のうち claimed 以外の2枚を使い、d を捨てる"
    #   ]
    # }
    def _apply_own_response(self, response, claimed) -> None:
        if response is None or response == PASS:
            return
        parts = response.split()
        if parts[0] == "PLAY":
            self.counts[tile_kind_of(parts[1])] -= 1
            # 自分の打牌は、審判の通知に含まれないため、ここで見えた枚数に数える
            self.shown[tile_kind_of(parts[1])] += 1
            self.last_discard = tile_kind_of(parts[1])
        elif parts[0] == "PENG":
            self.counts[claimed] -= 2
            self.counts[tile_kind_of(parts[1])] -= 1
            self.fixed += 1
            self.packs.append((PACK_TYPE_PUNG, claimed))
        elif parts[0] == "CHI":
            for kind in _sequence_of(tile_kind_of(parts[1])):
                if kind != claimed:
                    self.counts[kind] -= 1
            self.counts[tile_kind_of(parts[2])] -= 1
            self.fixed += 1
            self.packs.append((PACK_TYPE_CHOW, tile_kind_of(parts[1])))
        elif parts[0] == "GANG" and claimed is not None:
            # 明槓: 他家の打牌（claimed）を含めて、手牌の3枚と合わせて面子にする
            self.counts[claimed] -= 3
            self.fixed += 1
            self.packs.append((PACK_TYPE_KONG, claimed))
        elif parts[0] == "GANG":
            # 暗槓: 手牌の4枚を面子にする（引いた牌を含む）
            kind = tile_kind_of(parts[1])
            self.counts[kind] -= 4
            self.fixed += 1
            self.packs.append((PACK_TYPE_KONG, kind))
        elif parts[0] == "BUGANG":
            # 補槓: 既存のポンに手牌の1枚を加える
            kind = tile_kind_of(parts[1])
            self.counts[kind] -= 1
            self.packs = [(PACK_TYPE_KONG, k) if (t, k) == (PACK_TYPE_PUNG, kind) else (t, k) for t, k in self.packs]
        if parts[0] in ("GANG", "BUGANG"):
            # 自分が槓をした後の自摸は嶺上牌
            self.after_own_kong = True

    def _own_kong_response(self, drawn: int):
        # JSON-like comment
        # {
        #   "責務": { "_own_kong_response": "引いた牌で、暗槓または補槓をするかを決め、応答を返す" },
        #   "引数": { "drawn": "引いた牌の種類" },
        #   "戻り値": { "response": "GANG 牌 か BUGANG 牌。槓しないなら None" },
        #   "処理": [
        #     "自分と次の座席の山が空なら槓しない（審判は WA にする）",
        #     "引いた牌を除いた手牌の向聴数を基準にする",
        #     "暗槓・補槓の後の手牌の向聴数が、基準より悪くならないときだけ槓する"
        #   ],
        #   "補足": [ "槓の後の嶺上牌は、後で『2 牌』の要求として届く" ]
        # }
        if self.wall[self.me] <= 0 or self.wall[(self.me + 1) % 4] <= 0:
            return None
        base_counts = list(self.counts)
        base_counts[drawn] -= 1
        base = shanten(base_counts, self.fixed)
        for kind in range(KIND_COUNT):
            if self.counts[kind] == 4:
                after = list(self.counts)
                after[kind] -= 4
                if shanten(after, self.fixed + 1) <= base:
                    return f"GANG {tile_name_of(kind)}"
        for ptype, kind in self.packs:
            if ptype == PACK_TYPE_PUNG and self.counts[kind] >= 1:
                after = list(self.counts)
                after[kind] -= 1
                if shanten(after, self.fixed) <= base:
                    return f"BUGANG {tile_name_of(kind)}"
        return None

    def _is_win(self, kind: int, self_drawn: bool, actor: int, about_kong: bool = False, visible: int | None = None) -> bool:
        # JSON-like comment
        # {
        #   "責務": { "_is_win": "今の手牌と副露で、和了（翻数が8翻以上、花牌を除く）になるかを、公式の番種計算で判定する" },
#   "処理": [
#     "自摸なら、和了牌を手牌から除き、手牌と副露が14枚（13枚と和了牌）になるかを確かめる",
#     "起点の次の家の山が空なら、海底・妙手の標記を付ける",
#     "見えた枚数が3なら絶張、槓に関係する和了なら槓の標記を付ける",
#     "番種計算で翻数を求め、花牌を除いて8翻以上なら真を返す"
#   ],
        #   "引数": {
        #     "kind": "和了牌の種類（自摸は引いた牌、ロンは打牌）",
        #     "self_drawn": "自摸なら真、ロンなら偽",
        #     "actor": "和了の起点の家（自摸は自分、ロンは打牌した家、抢槓は槓をした家）",
        #     "about_kong": "槓に関係する和了（嶺上開花・抢槓）なら真",
        #     "visible": "和了牌の、卓に見えている枚数（省略時は shown）。ロンは打牌を数える前の枚数を渡す"
        #   },
        #   "戻り値": { "win": "和了できるなら真" },
        #   "補足": [
        #     "自摸の時は、門前（counts）に和了牌が含まれている。ロンの時は含まれていない",
        #     "見えた枚数が3なら絶張（4枚目の標記）。審判の shownTile と同じ値で判定する"
        #   ]
        # }
        standing = [k for k in range(KIND_COUNT) for _ in range(self.counts[k])]
        if self_drawn:
            if kind not in standing:
                return False
            standing.remove(kind)
        if len(standing) + 3 * len(self.packs) != INITIAL_HAND_SIZE:
            return False
        fixed = [make_pack(1, ptype, _fan_tile_of(k)) for ptype, k in self.packs]
        flag = WIN_FLAG_SELF_DRAWN if self_drawn else WIN_FLAG_DISCARD
        # 審判と同じく、起点の次の家の山が空なら、海底（ロン）または妙手（自摸）の標記を付ける
        if self.wall[(actor + 1) % 4] <= 0:
            flag |= WIN_FLAG_WALL_LAST
        # 審判と同じく、見えた枚数が3なら絶張、槓に関係する和了なら槓の標記を付ける
        if (self.shown[kind] if visible is None else visible) == 3:
            flag |= WIN_FLAG_4TH_TILE
        if about_kong:
            flag |= WIN_FLAG_ABOUT_KONG
        try:
            result = calculate_fan(
                fixed,
                [_fan_tile_of(k) for k in standing],
                _fan_tile_of(kind),
                win_flag=flag,
                flower_count=self.flowers,
                prevalent_wind=self.quan,
                seat_wind=self.me,
            )
        except FanError:
            return False
        # 審判の判定は、花牌を含む翻数が 8 + 花牌の数 以上であること（花牌を除くと8翻以上）
        return result.points - self.flowers >= MIN_FAN

    # JSON-like comment
    # {
    #   "責務": { "_can_claim_kong": "他家の打牌で明槓できる手牌か（同じ牌が3枚あり、山が足りるか）を判定する" },
    #   "引数": {
    #     "player": "打牌した家の番号",
    #     "kind": "打牌の種類"
    #   },
    #   "戻り値": { "ok": "明槓できるなら真" },
    #   "処理": [
    #     "手牌に同じ種類の牌が3枚（副露を除く）あるかを確かめる",
    #     "審判は、槓の後に自分の山と、次の座席の山が空だと WA にするため、それらの山が空でないことを求める",
    #     "打牌した家の次の座席の山も、審判が確かめるため、空でないことを求める"
    #   ],
    #   "補足": ["審判の GANG は応答を『GANG』の1語で求める（牌名は付けない）"]
    # }
    def _can_claim_kong(self, player: int, kind: int) -> bool:
        if self.counts[kind] < 3:
            return False
        return self.wall[self.me] > 0 and self.wall[(self.me + 1) % 4] > 0 and self.wall[(player + 1) % 4] > 0

    # JSON-like comment
    # {
    #   "責務": { "_claim_or_pass": "他家の打牌に、明槓・ポン・チーをするか決め、するなら鳴きの応答を返す" },
    #   "処理": [
    #     "明槓は、_can_claim_kong が真で、槓の後の向聴数が今の向聴数より悪くならないとき",
    #     "ポンは同じ牌が2枚あるとき、チーは上家の打牌で順子が作れるとき",
    #     "鳴いた後の、打牌の後の最小の向聴数を求め、今の向聴数より小さくなるものを選ぶ",
    #     "鳴いた後に捨てる牌は、向聴数が最小の打牌"
    #   ],
    #   "引数": { "player": "打牌した家の番号", "kind": "打牌の種類" },
    #   "戻り値": { "answer": "GANG（明槓）、PENG 捨てる牌、CHI 中の牌 捨てる牌、または PASS" }
    # }
    def _claim_or_pass(self, player: int, kind: int) -> str:
        left = (self.me - 1) % 4
        current = shanten(self.counts, self.fixed)
        # 明槓: 手牌に同じ牌が3枚あり、槓の後の向聴数が悪くならないなら、槓の要求（GANG のみ）を返す
        if self._can_claim_kong(player, kind):
            counts = list(self.counts)
            counts[kind] -= 3
            if shanten(counts, self.fixed + 1) <= current:
                return "GANG"
        best = None
        if self.counts[kind] >= 2:
            counts = list(self.counts)
            counts[kind] -= 2
            after = discard_shanten(counts, self.fixed + 1)
            discard = min(after, key=lambda k: (after[k], k))
            if after[discard] < current:
                best = (after[discard], f"PENG {tile_name_of(discard)}")
        if player == left:
            for start in (kind - 2, kind - 1, kind):
                if start < 0 or start // 9 != kind // 9 or start % 9 > 6:
                    continue
                others = [k for k in (start, start + 1, start + 2) if k != kind]
                if not all(self.counts[k] > 0 for k in others):
                    continue
                counts = list(self.counts)
                for k in others:
                    counts[k] -= 1
                after = discard_shanten(counts, self.fixed + 1)
                discard = min(after, key=lambda k: (after[k], k))
                if after[discard] < current and (best is None or after[discard] < best[0]):
                    middle = start + 1
                    best = (after[discard], f"CHI {tile_name_of(middle)} {tile_name_of(discard)}")
        if best is None:
            return PASS
        return best[1]


# JSON-like comment
# {
#   "責務": { "_sequence_of": "中の牌から、順子（同じ色の3枚）の牌の種類を求める" },
#   "引数": { "middle": "順子の中の牌の種類" },
#   "戻り値": { "kinds": "順子の3つの種類" }
# }
def _sequence_of(middle: int) -> tuple[int, int, int]:
    return (middle - 1, middle, middle + 1)


# JSON-like comment
# {
#   "責務": { "run_botzone": "Botzone の入力の全体を受け取り、今の要求への応答の1行を返す" },
#   "引数": { "text": "判定サーバーからの入力全体" },
#   "戻り値": { "line": "応答の1行" }
# }
def run_botzone(text: str) -> str:
    requests, responses = parse_input(text)
    return decide_response(requests, responses)
