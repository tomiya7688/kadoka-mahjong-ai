"""牌の種類を0〜33の整数で表す補助関数をまとめる。

0〜8は萬子（1m〜9m）、9〜17は筒子（1p〜9p）、18〜26は索子（1s〜9s）、27〜33は字牌（東南西北白發中）とする。
"""

# 牌の種類の総数（萬子・筒子・索子の数牌 27種と字牌 7種）
KIND_COUNT = 34

# JSON-like comment
# {
#   "責務": { "WIND_KINDS": "風牌（東・南・西・北）の牌の種類の番号を並べた組" },
#   "補足": ["字牌の番号は東27、南28、西29、北30。四風連打の判定に使う"]
# }
WIND_KINDS = (27, 28, 29, 30)

# 字牌の表示名（東・南・西・北・白・發・中）
_HONOR_NAMES = ["1z", "2z", "3z", "4z", "5z", "6z", "7z"]

# JSON-like comment
# {
#   "責務": { "kind_name": "牌の種類の番号を表示用の名前（例: 1m）に変換する" },
#   "引数": { "kind": "牌の種類の番号（0〜33）" },
#   "戻り値": { "name": "表示用の名前" },
#   "エラー": { "ValueError": "番号が0〜33の範囲にない" }
# }
def kind_name(kind: int) -> str:
    # 範囲外の番号は不正な入力として扱う
    if not 0 <= kind < KIND_COUNT:
        raise ValueError(f"牌の種類が範囲外です: {kind}")
    # 萬子・筒子・索子は数字と記号で表す
    if kind < 27:
        suit = "mps"[kind // 9]
        return f"{kind % 9 + 1}{suit}"
    # 字牌は1z〜7zで表す
    return _HONOR_NAMES[kind - 27]


# JSON-like comment
# {
#   "責務": { "kind_of_name": "表示用の名前（例: 1m）を牌の種類の番号に変換する" },
#   "引数": { "name": "表示用の名前" },
#   "戻り値": { "kind": "牌の種類の番号（0〜33）" },
#   "エラー": { "ValueError": "名前が牌の表示名として不正" }
# }
def kind_of_name(name: str) -> int:
    # 数牌以外は、字牌の名前だけを受け付ける
    if len(name) != 2:
        raise ValueError(f"牌の名前が不正です: {name}")
    # 字牌の名前は番号を先頭に、zを末尾に付ける（例: 1z）
    if name[1] == "z":
        if name in _HONOR_NAMES:
            return 27 + _HONOR_NAMES.index(name)
        raise ValueError(f"牌の名前が不正です: {name}")
    # 数牌は、数字の後に萬子・筒子・索子の記号を付ける（例: 1m）
    suit = "mps".find(name[1])
    if suit < 0 or name[0] not in "123456789":
        raise ValueError(f"牌の名前が不正です: {name}")
    return suit * 9 + int(name[0]) - 1
