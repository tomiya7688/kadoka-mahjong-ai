"""学習リーグ用のルールのプリセットを、エンジン用のルールの設定へ変換する関数のテスト。

設計: docs/features/rule-presets.md（「エンジンへの変換」節）
"""

import pytest

from mahjong import rule_presets
from mahjong.rule_presets import PRESETS, to_rule_set
from mahjong.rules import RuleSet


# JSON-like comment
# {
#   "責務": { "test_known_names_return_rule_set": "既知の名前で RuleSet が返ることを確かめる" },
#   "処理": ["PRESETS の全ての鍵を to_rule_set へ渡し、戻り値が RuleSet であることを確かめる"],
#   "引数": {},
#   "戻り値": "なし（失敗時は assert により誤りにする）"
# }
def test_known_names_return_rule_set():
    # 全ての既知の名前で、エンジン用の設定が返ること
    assert set(PRESETS) >= {"mahjongsoul_dan", "tenhou_dan"}
    for name in PRESETS:
        assert isinstance(to_rule_set(name), RuleSet)


# JSON-like comment
# {
#   "責務": { "test_unknown_name_raises_value_error": "知らない名前で ValueError になることを確かめる" },
#   "処理": ["存在しない名前を to_rule_set へ渡し、ValueError が出ることを確かめる"],
#   "引数": {},
#   "戻り値": "なし（失敗時は assert により誤りにする）"
# }
def test_unknown_name_raises_value_error():
    # 黙って既定へ戻さず、誤りにすること
    with pytest.raises(ValueError):
        to_rule_set("no_such_preset")


# JSON-like comment
# {
#   "責務": { "test_same_name_gives_same_value": "同じ名前なら同じ値が返ることを確かめる" },
#   "処理": ["同じ名前で2回変換し、結果が等しいことを確かめる"],
#   "引数": {},
#   "戻り値": "なし（失敗時は assert により誤りにする）"
# }
def test_same_name_gives_same_value():
    # 変換は副作用がなく、同じ名前なら同じ値になること
    name = rule_presets.DEFAULT_PRESET
    assert to_rule_set(name) == to_rule_set(name)


# JSON-like comment
# {
#   "責務": { "test_mahjongsoul_dan_matches_engine_preset": "学習リーグの mahjongsoul_dan の変換結果が、エンジンの同名の設定と同じ値であることを確かめる" },
#   "処理": ["to_rule_set の結果を rules.PRESETS の同名の値と比べる"],
#   "引数": {},
#   "戻り値": "なし（失敗時は assert により誤りにする）"
# }
def test_mahjongsoul_dan_matches_engine_preset():
    # 既定の名前の変換結果が、エンジン側の段位戦の設定と一致すること
    from mahjong import rules

    assert to_rule_set("mahjongsoul_dan") == rules.PRESETS["mahjongsoul_dan"]
