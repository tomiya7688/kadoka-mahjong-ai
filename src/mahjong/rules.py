"""対局のルールの設定（赤い5、喰いタン）と、代表的なプリセット。

設定は不変の値（RuleSet）で、局の開始時に決める。既定は雀魂の段位戦（jantama_ranked）。
プリセットは名前で選ぶ。設定ファイルの値は、型と名前を検査してから使う（黙って既定に戻さない）。
設計: docs/features/rule-presets.md
"""

from dataclasses import dataclass

# 既定のプリセットの名前（雀魂の段位戦）
DEFAULT_PRESET = "jantama_ranked"
# 設定ファイルで使える項目の名前（プリセットの名前は別に扱う）
RULE_FIELDS = frozenset({"red_fives", "open_tanyao", "ippatsu", "double_riichi"})


@dataclass(frozen=True)
class RuleSet:
    # JSON-like comment
    # {
    #   "責務": { "RuleSet": "対局のルールの設定（赤い5、喰いタン）を、変更しない値として保持する" },
    #   "フィールド": {
    #     "red_fives": "赤い5を使うか。真なら萬子・筒子・索子の5を各1枚ずつ赤い牌にする",
    #     "open_tanyao": "喰いタン（鳴いた手の断么九）を役として認めるか",
    #     "ippatsu": "立直の一発を役として認めるか",
    #     "double_riichi": "ダブル立直（第一打の立直で鳴きがない）を認めるか"
    #   },
    #   "補足": ["局の途中では変えない。局の開始時に、牌山と役の判定へ渡す"]
    # }
    red_fives: bool = True
    open_tanyao: bool = True
    ippatsu: bool = True
    double_riichi: bool = True


# 代表的なプリセット。出典と状態は docs/features/rule-presets.md の表を正とする
PRESETS: dict[str, RuleSet] = {
    "jantama_ranked": RuleSet(red_fives=True, open_tanyao=True),
    # rule_presets.DEFAULT_PRESET と同じ名前。学習リーグが対局へ渡すエンジン側の設定（jantama_ranked と同値）
    "mahjongsoul_dan": RuleSet(red_fives=True, open_tanyao=True),
    "standard_riichi": RuleSet(red_fives=False, open_tanyao=False),
    "open_no_red": RuleSet(red_fives=False, open_tanyao=True),
}

# 既定の設定（雀魂の段位戦）
DEFAULT_RULES = PRESETS[DEFAULT_PRESET]


# JSON-like comment
# {
#   "責務": { "preset": "プリセットの名前から、その設定を得る" },
#   "引数": { "name": "プリセットの名前（例: jantama_ranked）" },
#   "戻り値": { "rules": "プリセットの設定" },
#   "エラー": { "ValueError": "知らないプリセットの名前" }
# }
def preset(name: str) -> RuleSet:
    if name not in PRESETS:
        raise ValueError(f"知らないルールのプリセット: {name!r}（使えるのは {sorted(PRESETS)}）")
    return PRESETS[name]


# JSON-like comment
# {
#   "責務": { "rules_from_dict": "項目の辞書から、検査したルールの設定を作る" },
#   "処理": [
#     "知らない項目があれば誤りにする",
#     "preset があれば、その名前のプリセットを基にする（無ければ既定）",
#     "red_fives と open_tanyao があれば、真偽の値で上書きする"
#   ],
#   "引数": { "data": "項目名から値への辞書（preset、red_fives、open_tanyao のいずれか）" },
#   "戻り値": { "rules": "検査済みの設定" },
#   "エラー": {
#     "ValueError": "知らない項目、知らないプリセット名、真偽でない値のいずれか"
#   }
# }
def rules_from_dict(data: dict) -> RuleSet:
    allowed = RULE_FIELDS | {"preset"}
    unknown = set(data) - allowed
    if unknown:
        raise ValueError(f"知らないルールの項目: {sorted(unknown)}")
    # 名前が無ければ既定のプリセットを基にする
    base = preset(data["preset"]) if "preset" in data else DEFAULT_RULES
    values = {}
    for field in RULE_FIELDS:
        if field not in data:
            continue
        if not isinstance(data[field], bool):
            raise ValueError(f"{field} は真か偽にする")
        values[field] = data[field]
    return RuleSet(red_fives=values.get("red_fives", base.red_fives),
                   open_tanyao=values.get("open_tanyao", base.open_tanyao),
                   ippatsu=values.get("ippatsu", base.ippatsu),
                   double_riichi=values.get("double_riichi", base.double_riichi))
