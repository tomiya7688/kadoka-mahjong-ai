"""Botzone の麻雀（Chinese Standard Mahjong）の入出力の形式で動く bot。

Botzone は、判定サーバーが要求（request）を1行ずつ送り、bot が応答（response）を1行返す。
要求の履歴（過去の要求と応答）は毎回すべて渡される。この版は、ポン・チー・槓・和了をせず、
打牌（PLAY）だけを返す。役（8翻）の計算はしないので、和了（HU）は宣言しない。
設計: docs/features/ai-connectors.md（Botzone の仕様: https://wiki.botzone.org.cn/index.php?title=Chinese-Standard-Mahjong/en）
"""

import json

from mahjong.shanten import discard_shanten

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
#   "責務": { "decide_response": "今の要求への応答を作る（過去の要求と応答から手牌を組み直し、打牌を選ぶ）" },
#   "処理": [
#     "過去の要求を順に処理し、初期の手牌（1）と、ツモ（2）を手牌に加える",
#     "過去の応答が PLAY なら、その牌を手牌から除く",
#     "今の要求が 2（ツモ）なら、手牌から打牌を選んで PLAY を返す",
#     "それ以外は PASS を返す（鳴きと和了はしない）"
#   ],
#   "引数": { "requests": "要求の列（最後が今の要求）", "responses": "過去の応答の列" },
#   "戻り値": { "response": "応答の1行（PLAY X または PASS）" },
#   "エラー": { "ValueError": "要求の形式が不正、または手牌が矛盾する" }
# }
def decide_response(requests: list[str], responses: list[str]) -> str:
    counts = [0] * KIND_COUNT
    for index, request in enumerate(requests):
        parts = request.split()
        if not parts:
            raise ValueError("空の要求があります")
        code = parts[0]
        is_current = index == len(requests) - 1
        if code == "1":
            # 初期の手牌: 花牌の数の4つの後の13枚
            cards = parts[5:5 + INITIAL_HAND_SIZE]
            if len(cards) != INITIAL_HAND_SIZE:
                raise ValueError("初期の手牌の枚数が合わない")
            for name in cards:
                counts[tile_kind_of(name)] += 1
        elif code == "2":
            kind = tile_kind_of(parts[1])
            counts[kind] += 1
            if is_current:
                if sum(counts) > INITIAL_HAND_SIZE + 1:
                    raise ValueError("手牌の枚数が多すぎる")
                # 打牌: 向聴数が最も小さくなる牌を選ぶ（既定の方針）
                after = discard_shanten(counts, 0)
                kind = min(after, key=lambda k: (after[k], k))
                return f"PLAY {tile_name_of(kind)}"
        if not is_current and index < len(responses) and responses[index].startswith("PLAY "):
            # 過去の打牌を手牌から除く
            counts[tile_kind_of(responses[index].split()[1])] -= 1
    return PASS


# JSON-like comment
# {
#   "責務": { "run_botzone": "Botzone の入力の全体を受け取り、今の要求への応答の1行を返す" },
#   "引数": { "text": "判定サーバーからの入力全体" },
#   "戻り値": { "line": "応答の1行" }
# }
def run_botzone(text: str) -> str:
    requests, responses = parse_input(text)
    return decide_response(requests, responses)
