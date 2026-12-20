"""ルールのプリセット（src/mahjong/rule_presets.py）のテスト。

プリセットの値が ADR-0025 の値と一致すること、既定の名前が存在すること、
不変のデータクラスであること、知らない名前を誤りにすることを確かめる。
"""

import dataclasses

import pytest

from mahjong.rule_presets import DEFAULT_PRESET, PRESETS, RulePreset, get_preset


def test_default_preset_exists_in_presets():
    # 既定の名前が辞書に無ければ、既定で対局を作れなくなる
    assert DEFAULT_PRESET in PRESETS
    assert get_preset(DEFAULT_PRESET) is PRESETS[DEFAULT_PRESET]


def test_default_preset_is_mahjongsoul_dan():
    # 既定は雀魂の段位戦（ADR-0025）
    assert DEFAULT_PRESET == "mahjongsoul_dan"


def test_mahjongsoul_dan_values():
    # 雀魂の段位戦の値（ADR-0025 の決定 2）
    p = get_preset("mahjongsoul_dan")
    assert p.name == "mahjongsoul_dan"
    assert p.label == "雀魂・四人麻雀・段位戦"
    assert p.start_points == 25000
    assert p.return_points == 25000
    assert p.required_points == 30000
    assert p.uma == (15, 5, -5, -15)
    assert p.red_dora == 3
    assert p.kuitan is True
    assert p.atozuke is True
    assert p.kuikae is False
    assert p.tobi is True
    assert p.abortive_draws is True
    assert p.double_ron is True


def test_tenhou_dan_values():
    # 天鳳の段位戦の値（喰い断は卓ごとに選ぶため None、赤ドラは計3枚）
    p = get_preset("tenhou_dan")
    assert p.name == "tenhou_dan"
    assert p.label == "天鳳・四人打ち・段位戦"
    assert p.start_points == 25000
    assert p.return_points == 30000
    assert p.required_points == 30000
    assert p.uma == (20, 10, -10, -20)
    assert p.red_dora == 3
    assert p.kuitan is None
    assert p.atozuke is True
    assert p.kuikae is False
    assert p.tobi is True
    assert p.abortive_draws is True
    assert p.double_ron is True


def test_uma_has_four_seats_and_sums_to_zero():
    # ウマは4家分あり、合計が0になる（順位ウマのみの前提）
    for name, p in PRESETS.items():
        assert len(p.uma) == 4, name
        assert sum(p.uma) == 0, name


def test_presets_keys_match_names():
    # 辞書の鍵とプリセットの name が一致する
    for key, p in PRESETS.items():
        assert p.name == key


def test_preset_is_frozen():
    # 生成後に値を変えられない
    p = get_preset(DEFAULT_PRESET)
    with pytest.raises(dataclasses.FrozenInstanceError):
        p.red_dora = 0  # type: ignore[misc]


def test_preset_is_rule_preset_instance():
    # 辞書の値はすべて RulePreset
    for p in PRESETS.values():
        assert isinstance(p, RulePreset)


def test_unknown_name_raises_value_error_in_japanese():
    # 知らない名前は ValueError（日本語の説明付き）
    with pytest.raises(ValueError, match="知らないルールのプリセット"):
        get_preset("no_such_preset")
