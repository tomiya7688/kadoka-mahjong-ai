import pytest

from mahjong import rule_presets
from mahjong_app import league_play
from mahjong_app.league import AiEntry, MatchSpec, Registry

SEAT_NAMES = ("ai0", "ai1", "ai2", "ai3")


# JSON-like comment
# {
#   "責務": { "_registry": "テスト用に、4つの AI を登録した台帳を作る" },
#   "処理": ["名前ごとに、mahjongsoul_dan のプリセットで AiEntry を登録する"],
#   "引数": {},
#   "戻り値": { "registry": "4つの AI を登録した台帳" }
# }
def _registry():
    registry = Registry()
    for name in SEAT_NAMES:
        registry.add(AiEntry(name=name, version=1, spec=f"{name}.py:decide", rules="mahjongsoul_dan"))
    return registry


# JSON-like comment
# {
#   "責務": { "test_play_passes_to_rule_set_to_run_hanchan": "対戦のルールの名前が to_rule_set で変換された RuleSet として run_hanchan に渡ることを確かめる" },
#   "処理": [
#     "load_policy と check_group は、テストの台帳に合わせて差し替えず、run_hanchan だけを偽物にする",
#     "偽の run_hanchan は、受け取った rules を記録し、固定の点数を返す",
#     "記録した rules が rule_presets.to_rule_set の結果と一致することを確かめる"
#   ],
#   "引数": { "monkeypatch": "pytest の monkeypatch" },
#   "補足": ["AI の読み込みは偽物にして、方針の close を呼ばない形にする"]
# }
def test_play_passes_to_rule_set_to_run_hanchan(monkeypatch):
    received = {}

    class _FakePolicy:
        def __call__(self, view):
            return {}

    def fake_load_policy(spec):
        return _FakePolicy()

    def fake_run_hanchan(seed, policies, rules):
        received["rules"] = rules
        return type("Result", (), {"points": (25000, 25000, 25000, 25000)})()

    monkeypatch.setattr(league_play, "load_policy", fake_load_policy)
    monkeypatch.setattr(league_play, "run_hanchan", fake_run_hanchan)

    play = league_play.make_play(_registry())
    points = play(MatchSpec(index=0, seed=1, seats=SEAT_NAMES, rules="mahjongsoul_dan"))

    assert points == (25000, 25000, 25000, 25000)
    assert received["rules"] == rule_presets.to_rule_set("mahjongsoul_dan")


# JSON-like comment
# {
#   "責務": { "test_unknown_rule_name_raises_value_error": "知らないルールの名前は、エンジン側へ渡る前に ValueError になることを確かめる" },
#   "処理": [
#     "load_policy と run_hanchan を偽物にし、run_hanchan が呼ばれないことを確かめる",
#     "知らない名前の対戦で play を呼び、ValueError が出ることを確かめる"
#   ],
#   "引数": { "monkeypatch": "pytest の monkeypatch" },
#   "エラー": { "ValueError": "テストの期待する例外" }
# }
def test_unknown_rule_name_raises_value_error(monkeypatch):
    called = {"run_hanchan": False}

    class _FakePolicy:
        def __call__(self, view):
            return {}

    def fake_run_hanchan(seed, policies, rules):
        called["run_hanchan"] = True
        return type("Result", (), {"points": (0, 0, 0, 0)})()

    monkeypatch.setattr(league_play, "load_policy", lambda spec: _FakePolicy())
    monkeypatch.setattr(league_play, "run_hanchan", fake_run_hanchan)

    play = league_play.make_play(_registry())
    with pytest.raises(ValueError):
        play(MatchSpec(index=0, seed=1, seats=SEAT_NAMES, rules="no_such_preset"))
    assert called["run_hanchan"] is False
