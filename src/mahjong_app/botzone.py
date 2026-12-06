"""Botzone の麻雀（Chinese Standard Mahjong）の入出力の形式で動く bot。

Botzone は、判定サーバーが要求（request）を1行ずつ送り、bot が応答（response）を1行返す。
要求の履歴（過去の要求と応答）は毎回すべて渡される。この版は、ポン・チー・槓・和了をせず、
打牌（PLAY）だけを返す。役（8翻）の計算はしないので、和了（HU）は宣言しない。
設計: docs/features/ai-connectors.md（Botzone の仕様: https://wiki.botzone.org.cn/index.php?title=Chinese-Standard-Mahjong/en）
"""

import json

from mahjong.shanten import discard_shanten, shanten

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


# JSON-like comment
# {
#   "責務": { "tile_kind_of": "Botzone の牌の名前（W1、B5、F1、J3 など）を、牌の種類（0〜33）に変える" },
#   "引数": { "name": "Botzone の牌の名前" },
#   "戻り値": { "kind": "牌の種類（0〜33）" },
#   "エラー": { "ValueError": "花牌（H）や、不正な名前" }
# }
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
#   "責務": { "decide_response": "今の要求への応答を作る（過去の要求と応答から手牌と副露を組み直し、打牌・鳴きを選ぶ）" },
#   "処理": [
#     "過去の要求を順に処理し、初期の手牌（1）、ツモ（2）、他家の打牌・鳴きを手牌と副露に反映する",
#     "過去の応答が PLAY・PENG・CHI なら、その打牌と消費牌を手牌から除く（鳴きは副露の数を増やす）",
#     "今の要求が 2（ツモ）なら、向聴数が最小の打牌を選んで PLAY を返す",
#     "今の要求が他家の PLAY なら、上家（左隣）の打牌にチー、他の家の打牌にポンをし、向聴数が良くなるときだけ鳴く",
#     "それ以外は PASS を返す（槓と和了はしない）"
#   ],
#   "引数": { "requests": "要求の列（最後が今の要求）", "responses": "過去の応答の列" },
#   "戻り値": { "response": "応答の1行（PLAY X、PENG X、CHI 中の牌 X、または PASS）" },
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
#     "last_discard": "直前の他家の打牌の種類（鳴きの判断に使う）"
#   }
# }
class _Table:
    def __init__(self):
        self.me = 0
        self.counts = [0] * KIND_COUNT
        self.fixed = 0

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
            return PASS if is_current else None
        if code == "1":
            # 初期の手牌: 花牌の数の4つの後の13枚
            cards = parts[5:5 + INITIAL_HAND_SIZE]
            if len(cards) != INITIAL_HAND_SIZE:
                raise ValueError("初期の手牌の枚数が合わない")
            for name in cards:
                self.counts[tile_kind_of(name)] += 1
            return PASS if is_current else None
        if code == "2":
            self.counts[tile_kind_of(parts[1])] += 1
            if not is_current:
                self._apply_own_response(response, None)
                return None
            if sum(self.counts) + 3 * self.fixed > INITIAL_HAND_SIZE + 1:
                raise ValueError("手牌の枚数が多すぎる")
            after = discard_shanten(self.counts, self.fixed)
            kind = min(after, key=lambda k: (after[k], k))
            return f"PLAY {tile_name_of(kind)}"
        if code == "3" and len(parts) >= 4 and parts[2] == "PLAY" and int(parts[1]) != self.me:
            claimed = tile_kind_of(parts[3])
            if is_current:
                return self._claim_or_pass(int(parts[1]), claimed)
            self._apply_own_response(response, claimed)
            return None
        if not is_current:
            self._apply_own_response(response, None)
            return None
        return PASS

    # JSON-like comment
    # {
    #   "責務": { "_apply_own_response": "過去の自分の応答（PLAY・PENG・CHI）を手牌と副露に反映する" },
    #   "引数": {
    #     "response": "自分の過去の応答（PASS なら何もしない）",
    #     "claimed": "鳴いた対象の打牌の種類（PENG・CHI のときだけ。PLAY のときは None）"
    #   },
    #   "副作用": "手牌から打牌と消費牌を除き、鳴いたときは副露の数を増やす",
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
        elif parts[0] == "PENG":
            self.counts[claimed] -= 2
            self.counts[tile_kind_of(parts[1])] -= 1
            self.fixed += 1
        elif parts[0] == "CHI":
            for kind in _sequence_of(tile_kind_of(parts[1])):
                if kind != claimed:
                    self.counts[kind] -= 1
            self.counts[tile_kind_of(parts[2])] -= 1
            self.fixed += 1

    # JSON-like comment
    # {
    #   "責務": { "_claim_or_pass": "他家の打牌に、ポン・チーをするか決め、するなら鳴きと打牌の応答を返す" },
    #   "処理": [
    #     "ポンは同じ牌が2枚あるとき、チーは上家の打牌で順子が作れるとき",
    #     "鳴いた後の、打牌の後の最小の向聴数を求め、今の向聴数より小さくなるものを選ぶ",
    #     "鳴いた後に捨てる牌は、向聴数が最小の打牌"
    #   ],
    #   "引数": { "player": "打牌した家の番号", "kind": "打牌の種類" },
    #   "戻り値": { "answer": "PENG 捨てる牌、CHI 中の牌 捨てる牌、または PASS" }
    # }
    def _claim_or_pass(self, player: int, kind: int) -> str:
        left = (self.me - 1) % 4
        current = shanten(self.counts, self.fixed)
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
