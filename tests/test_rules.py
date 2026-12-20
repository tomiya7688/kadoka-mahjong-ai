"""ルールの設定（赤い5、喰いタン）とプリセットのテスト。

設計: docs/features/rule-presets.md
"""

import pytest

from mahjong.fast import FastRound
from mahjong.open_hand import MELD_CHI, MELD_PON, score_open_hand
from mahjong.reference import play_turn, start_round
from mahjong.rules import DEFAULT_RULES, PRESETS, RuleSet, preset, rules_from_dict
from mahjong.scoring import Context
from mahjong.tiles import kind_of_name
from mahjong.wall import RED_TILE_BASE, build_wall, is_red_tile

# 差分検証に使う局のシードの数（プリセットごと）。時間を抑えるため少なめにする
DIFF_SEED_COUNT = 40


def counts_of(names):
    # JSON-like comment
    # {
    #   "責務": { "counts_of": "牌の名前の列から、種類ごとの枚数の列を作る" },
    #   "引数": { "names": "牌の名前の列（例: 2m、5z）" },
    #   "戻り値": { "counts": "枚数の列（長さ34）" }
    # }
    counts = [0] * 34
    for name in names:
        counts[kind_of_name(name)] += 1
    return counts


def test_default_is_ranked_preset():
    # 既定は雀魂の段位戦（赤い5あり、喰いタンあり）
    assert DEFAULT_RULES == preset("jantama_ranked") == RuleSet(red_fives=True, open_tanyao=True)


def test_presets_are_the_named_ones():
    # mahjongsoul_dan は学習リーグの既定名（rule_presets と同じ名前）で、jantama_ranked と同値
    assert set(PRESETS) == {"jantama_ranked", "mahjongsoul_dan", "standard_riichi", "open_no_red"}
    assert preset("mahjongsoul_dan") == preset("jantama_ranked")


def test_unknown_preset_name_is_rejected():
    with pytest.raises(ValueError):
        preset("no_such_rule")


def test_rules_from_dict_uses_default_base_and_overrides():
    # 項目が無ければ既定、あれば真偽の値で上書きする
    assert rules_from_dict({}) == DEFAULT_RULES
    assert rules_from_dict({"open_tanyao": False}) == RuleSet(red_fives=True, open_tanyao=False)


def test_rules_from_dict_preset_then_override():
    # プリセットを基にして、項目だけ上書きできる
    assert rules_from_dict({"preset": "standard_riichi", "red_fives": True}) == RuleSet(
        red_fives=True, open_tanyao=False)


@pytest.mark.parametrize("data", [
    {"red": True},                      # 知らない項目
    {"red_fives": 1},                   # 真偽でない値
    {"open_tanyao": "yes"},             # 真偽でない値
    {"preset": "no_such_rule"},         # 知らないプリセット
])
def test_invalid_rules_are_rejected(data):
    with pytest.raises(ValueError):
        rules_from_dict(data)


def red_count(wall) -> int:
    # JSON-like comment
    # {
    #   "責務": { "red_count": "牌山の中の赤い5の枚数を数える" },
    #   "引数": { "wall": "牌山（牌の番号の列）" },
    #   "戻り値": { "count": "赤い5の枚数" }
    # }
    return sum(1 for tile in wall if RED_TILE_BASE <= tile < RED_TILE_BASE + 3)


def test_red_fives_setting_controls_red_tiles_in_wall():
    # 赤い5ありなら3枚、なしなら0枚。どちらも136枚
    with_red = build_wall(7, red_fives=True)
    without_red = build_wall(7, red_fives=False)
    assert red_count(with_red) == 3
    assert red_count(without_red) == 0
    assert len(with_red) == len(without_red) == 136
    assert not any(is_red_tile(tile) for tile in without_red)


def test_start_round_takes_red_setting_from_rules():
    # 局の開始時の設定が、配牌済みの局の状態（赤い5の集合と設定）に反映される
    state = start_round(3, rules=PRESETS["standard_riichi"])
    assert state.rules == PRESETS["standard_riichi"]
    assert all(len(reds) == 0 for reds in state.reds)


def test_open_tanyao_setting_changes_open_hand_yaku():
    # 2mのポンと2p3p4pのチー、門前は234m 456m 66s（ロンで6s）。断么九のみの手
    concealed = counts_of(["2m", "3m", "4m", "4m", "5m", "6m", "6s", "6s"])
    melds = [(MELD_PON, kind_of_name("2m")), (MELD_CHI, kind_of_name("2p"))]
    win = kind_of_name("6s")
    # 喰いタンを認めるなら和了になる
    assert score_open_hand(concealed, melds, win, Context(open_tanyao=True)) is not None
    # 喰いタンを認めないなら、役がなく和了にならない
    assert score_open_hand(concealed, melds, win, Context(open_tanyao=False)) is None


def run_reference(seed: int, rules: RuleSet):
    # JSON-like comment
    # {
    #   "責務": { "run_reference": "参照経路で、指定の設定の1局を最後まで進め、手番ごとの結果と最終手牌を返す" },
    #   "引数": { "seed": "局のシード", "rules": "ルールの設定" },
    #   "戻り値": { "events": "(event, 捨てた牌の種類) の列", "hands": "最終の家ごとの手牌" }
    # }
    state = start_round(seed, rules=rules)
    events = []
    while True:
        state, event = play_turn(state)
        if event in ("discard", "call"):
            last = (state.turn - 1) % 4
            events.append((event, state.discards[last][-1]))
        else:
            events.append((event, -1))
            return events, state.hands


def run_fast(seed: int, rules: RuleSet):
    # JSON-like comment
    # {
    #   "責務": { "run_fast": "対戦経路で、指定の設定の1局を最後まで進め、手番ごとの結果と最終手牌を返す" },
    #   "引数": { "seed": "局のシード", "rules": "ルールの設定" },
    #   "戻り値": { "events": "(event, 捨てた牌の種類) の列", "hands": "最終の家ごとの手牌" }
    # }
    round_ = FastRound(seed, rules)
    events = []
    while True:
        event = round_.play_turn()
        if event in ("discard", "call"):
            last = (round_.turn - 1) % 4
            events.append((event, round_.discards[last][-1]))
        else:
            events.append((event, -1))
            return events, round_.hands()


@pytest.mark.parametrize("name", sorted(PRESETS))
def test_both_paths_agree_for_every_preset(name: str):
    # どのプリセットでも、参照経路と対戦経路が同じ局の進行と最終手牌になる（差分検証）
    rules = PRESETS[name]
    for seed in range(DIFF_SEED_COUNT):
        assert run_fast(seed, rules) == run_reference(seed, rules), (name, seed)
