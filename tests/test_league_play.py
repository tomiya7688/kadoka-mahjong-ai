import time

import pytest

from mahjong_app import league_play
from mahjong_app.league import AiEntry, MatchSpec, Registry

SEAT_NAMES = ("ai0", "ai1", "ai2", "ai3")


# JSON-like comment
# {
#   "責務": { "_registry": "テスト用に、4つの AI を登録した台帳を作る" },
#   "処理": ["名前ごとに、既定のプリセットで AiEntry を登録する"],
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
#   "責務": { "_RecordingPolicy": "close() が呼ばれたことを記録する偽の方針を作る" },
#   "処理": [
#     "呼ばれた回数を close_calls に数える",
#     "呼び出された方針の関数としては、何もしない"
#   ],
#   "フィールド": { "close_calls": "close() が呼ばれた回数" }
# }
class _RecordingPolicy:
    def __init__(self):
        self.close_calls = 0

    def __call__(self, view):
        return {}

    def close(self):
        self.close_calls += 1


# JSON-like comment
# {
#   "責務": { "_install_fakes": "load_policy と run_hanchan を偽物に差し替え、読み込んだ偽の方針の一覧を返す" },
#   "処理": [
#     "load_policy は、座席ごとに _RecordingPolicy を作って記録する",
#     "run_hanchan は、与えられた run_hanchan_impl を呼ぶ"
#   ],
#   "引数": {
#     "monkeypatch": "pytest の monkeypatch",
#     "run_hanchan_impl": "差し替えの run_hanchan の振る舞い（seed, policies, rules を受け取る）"
#   },
#   "戻り値": { "loaded": "load_policy が作った偽の方針の一覧（座席の順）" }
# }
def _install_fakes(monkeypatch, run_hanchan_impl):
    loaded = []

    def fake_load_policy(spec):
        policy = _RecordingPolicy()
        loaded.append(policy)
        return policy

    class _Result:
        points = (25000, 25000, 25000, 25000)

    def fake_run_hanchan(seed, policies, rules):
        return run_hanchan_impl(seed, policies, rules) or _Result()

    monkeypatch.setattr(league_play, "load_policy", fake_load_policy)
    monkeypatch.setattr(league_play, "run_hanchan", fake_run_hanchan)
    return loaded


# JSON-like comment
# {
#   "責務": { "test_close_called_once_per_seat_on_success": "正常に終わったとき、全ての座席の方針の close() が1回ずつ呼ばれることを確かめる" },
#   "処理": [
#     "偽の load_policy と run_hanchan で対戦を1つ回す",
#     "読み込まれた4つの偽の方針それぞれの close() の回数が1であることを確かめる"
#   ],
#   "引数": { "monkeypatch": "pytest の monkeypatch" },
#   "戻り値": {}
# }
def test_close_called_once_per_seat_on_success(monkeypatch):
    """正常に終わったとき、全ての座席の方針の close() がそれぞれ1回ずつ呼ばれる。"""
    loaded = _install_fakes(monkeypatch, lambda seed, policies, rules: None)
    play = league_play.make_play(_registry())

    points = play(MatchSpec(index=0, seed=1, seats=SEAT_NAMES, rules="mahjongsoul_dan"))

    assert points == (25000, 25000, 25000, 25000)
    assert len(loaded) == 4
    assert [policy.close_calls for policy in loaded] == [1, 1, 1, 1]


# JSON-like comment
# {
#   "責務": { "test_close_called_once_per_seat_when_hanchan_raises": "半荘が例外を出したとき、例外は外に出て、全ての座席の方針の close() が1回ずつ呼ばれることを確かめる" },
#   "処理": [
#     "run_hanchan が RuntimeError を出す偽の対戦を回す",
#     "RuntimeError がそのまま外に出ることを確かめる",
#     "読み込まれた4つの偽の方針それぞれの close() の回数が1であることを確かめる"
#   ],
#   "引数": { "monkeypatch": "pytest の monkeypatch" },
#   "戻り値": {}
# }
def test_close_called_once_per_seat_when_hanchan_raises(monkeypatch):
    """半荘が例外を出したとき、例外は外に出て、それでも全ての座席の方針の close() がそれぞれ1回ずつ呼ばれる。"""

    def failing_hanchan(seed, policies, rules):
        raise RuntimeError("半荘の失敗（テスト用）")

    loaded = _install_fakes(monkeypatch, failing_hanchan)
    play = league_play.make_play(_registry())

    with pytest.raises(RuntimeError, match="半荘の失敗"):
        play(MatchSpec(index=0, seed=1, seats=SEAT_NAMES, rules="mahjongsoul_dan"))

    assert len(loaded) == 4
    assert [policy.close_calls for policy in loaded] == [1, 1, 1, 1]


# JSON-like comment
# {
#   "責務": { "_DeadlinePolicy": "set_deadline を受け取り、期限後の判断で例外を出す偽の方針" },
#   "フィールド": { "deadline": "渡された期限", "close_calls": "close の回数" }
# }
class _DeadlinePolicy:
    def __init__(self):
        self.deadline = "unset"
        self.close_calls = 0

    def set_deadline(self, deadline):
        self.deadline = deadline

    def __call__(self, view):
        if self.deadline is not None and time.monotonic() >= self.deadline:
            raise RuntimeError("対戦の制限時間を超えた")
        return {}

    def close(self):
        self.close_calls += 1


def test_match_deadline_stops_decision_and_closes(monkeypatch):
    """対戦の期限を過ぎた判断は例外になり、方針は閉じられる。"""
    loaded = []

    def fake_load_policy(spec):
        policy = _DeadlinePolicy()
        loaded.append(policy)
        return policy

    def slow_hanchan(seed, policies, rules):
        time.sleep(0.1)
        policies[0](None)

    monkeypatch.setattr(league_play, "load_policy", fake_load_policy)
    monkeypatch.setattr(league_play, "run_hanchan", slow_hanchan)
    play = league_play.make_play(_registry(), timeout=0.01)
    with pytest.raises(RuntimeError, match="制限時間"):
        play(MatchSpec(index=0, seed=1, seats=SEAT_NAMES, rules="mahjongsoul_dan"))
    assert [policy.close_calls for policy in loaded] == [1, 1, 1, 1]


def test_no_timeout_passes_no_deadline(monkeypatch):
    """timeout が None なら、期限は None（無制限）で渡される。"""
    loaded = []

    def fake_load_policy(spec):
        policy = _DeadlinePolicy()
        loaded.append(policy)
        return policy

    monkeypatch.setattr(league_play, "load_policy", fake_load_policy)
    monkeypatch.setattr(league_play, "run_hanchan", lambda seed, policies, rules: type("R", (), {"points": (0, 0, 0, 0)})())
    league_play.make_play(_registry())(MatchSpec(index=0, seed=1, seats=SEAT_NAMES, rules="mahjongsoul_dan"))
    assert [policy.deadline for policy in loaded] == [None] * 4
