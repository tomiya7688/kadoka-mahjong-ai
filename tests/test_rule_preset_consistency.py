"""規則プリセットの整合を確かめるテスト。

rule_presets（値のプリセット）と rules（エンジン側の設定）の名前と値がずれていないかを見る。
本体コードは変えず、既存の値と一致しているかだけを確かめる。
"""

from mahjong import rule_presets, rules


# JSON-like comment
# {
#   "責務": { "test_default_preset_is_found": "既定のプリセットの名前で、プリセットを取得できることを確かめる" },
#   "処理": [
#     "rule_presets.DEFAULT_PRESET を get_preset へ渡す",
#     "取得した値の名前が既定の名前と一致することを確かめる"
#   ],
#   "引数": {},
#   "戻り値": "なし（失敗時は assert により誤りにする）"
# }
def test_default_preset_is_found():
    # 既定の名前で取得できること（知らない名前なら ValueError になる）
    preset = rule_presets.get_preset(rule_presets.DEFAULT_PRESET)
    assert preset.name == rule_presets.DEFAULT_PRESET


# JSON-like comment
# {
#   "責務": { "test_mahjongsoul_dan_alias_matches_jantama_ranked": "rules の別名 mahjongsoul_dan が jantama_ranked と同じ値であることを確かめる" },
#   "処理": ["rules.PRESETS の二つの鍵の値を比べる"],
#   "引数": {},
#   "戻り値": "なし（失敗時は assert により誤りにする）"
# }
def test_mahjongsoul_dan_alias_matches_jantama_ranked():
    # 別名は同じ設定であること（学習リーグが渡す値が段位戦と食い違わないため）
    assert rules.PRESETS["mahjongsoul_dan"] == rules.PRESETS["jantama_ranked"]


# JSON-like comment
# {
#   "責務": { "test_mahjongsoul_dan_values_match_adr": "rule_presets の mahjongsoul_dan の一位必要点数と途中流局の値が既存の値と一致することを確かめる" },
#   "処理": [
#     "一位の必要点数が 30000 であること",
#     "途中流局（九種九牌などを含む）を認めること"
#   ],
#   "引数": {},
#   "戻り値": "なし（失敗時は assert により誤りにする）"
# }
def test_mahjongsoul_dan_values_match_adr():
    # 雀魂の段位戦の値（ADR-0025 の出典と一致する）
    preset = rule_presets.PRESETS["mahjongsoul_dan"]
    assert preset.required_points == 30000
    assert preset.abortive_draws is True
