"""mahjong_app.train_loop の candidate_count 引数のテスト。対局は偽の league_runner で代用する。"""

import pytest

from mahjong_app.league import MatchRecord, MatchSpec
from mahjong_app.train_loop import (
    CANDIDATE_COUNT,
    train_generations,
    train_generations_with_adoption,
)

START = {"a": 0.5, "b": 0.3, "c": 0.2}


# JSON-like comment
# {
#   "責務": { "_fake_record": "候補名だけの4席の対局記録を作る（順位は指定どおり）" },
#   "引数": {
#     "name": "候補名（4席すべてに座らせる）",
#     "index": "対局の番号",
#     "ranks": "4席の順位"
#   },
#   "戻り値": { "record": "MatchRecord（status は ok）" }
# }
def _fake_record(name: str, index: int, ranks: tuple[int, ...]) -> MatchRecord:
    spec = MatchSpec(index=index, seed=index, seats=(name, name, name, name), rules="test")
    return MatchRecord(match=spec, status="ok", ranks=ranks)


# JSON-like comment
# {
#   "責務": { "_fake_runner_factory": "呼ばれるたびに候補の件数を記録し、重み a が大きい候補を上位にする偽の league_runner を作る" },
#   "処理": [
#     "呼ばれた回数と各回の候補の件数を calls に積む",
#     "重み a が 0.5 以上の候補は1位、そうでない候補は4位の記録を1件ずつ返す"
#   ],
#   "戻り値": { "runner": "league_runner の代わりの関数", "calls": "各回の候補の件数の list" }
# }
def _fake_runner_factory():
    calls: list[int] = []

    def runner(candidates):
        calls.append(len(candidates))
        records = []
        for index, (name, weights) in enumerate(candidates):
            ranks = (1, 2, 3, 4) if weights["a"] >= 0.5 else (4, 3, 2, 1)
            records.append(_fake_record(name, index, ranks))
        return records

    return runner, calls


# JSON-like comment
# {
#   "責務": { "test_default_candidate_count_is_eight": "既定の引数では候補が 8 件になることを確かめる" },
#   "処理": [
#     "CANDIDATE_COUNT が 8 であることを確かめる",
#     "candidate_count を指定せず train_generations を1世代実行し、候補の件数が 8 であることを確かめる",
#     "train_generations_with_adoption も既定で 8 件になることを確かめる"
#   ]
# }
def test_default_candidate_count_is_eight():
    assert CANDIDATE_COUNT == 8
    runner, calls = _fake_runner_factory()
    train_generations(START, generations=1, league_runner=runner, seed=1)
    assert calls == [8]

    runner2, calls2 = _fake_runner_factory()
    train_generations_with_adoption(START, generations=1, league_runner=runner2, seed=1)
    # 採否では対局がもう1回（before と after の対戦）あるため、候補の対局は1回目の呼び出し
    assert calls2[0] == 8


# JSON-like comment
# {
#   "責務": { "test_explicit_candidate_count_is_used": "candidate_count=3 を指定すると候補が 3 件になることを確かめる" },
#   "処理": [
#     "train_generations を candidate_count=3 で2世代実行し、各回の候補の件数が 3 であることを確かめる",
#     "train_generations_with_adoption を candidate_count=3 で実行し、候補の対局の件数が 3 であることを確かめる"
#   ]
# }
def test_explicit_candidate_count_is_used():
    runner, calls = _fake_runner_factory()
    history = train_generations(START, generations=2, league_runner=runner, seed=1, candidate_count=3)
    assert len(history) == 2
    assert calls == [3, 3]

    runner2, calls2 = _fake_runner_factory()
    _, records = train_generations_with_adoption(
        START, generations=1, league_runner=runner2, seed=1, candidate_count=3
    )
    assert len(records) == 1
    assert calls2[0] == 3


# JSON-like comment
# {
#   "責務": { "test_invalid_candidate_count_raises_value_error": "candidate_count が整数でない・bool・1 未満の場合に ValueError になることを確かめる" },
#   "処理": [
#     "0、負数、1 未満の値は ValueError",
#     "bool（True・False）は ValueError",
#     "小数、文字列、None は ValueError",
#     "両方の関数で同じ検査が効くことを確かめる"
#   ]
# }
@pytest.mark.parametrize("bad", [0, -1, True, False, 2.0, "3", None])
def test_invalid_candidate_count_raises_value_error(bad):
    runner, calls = _fake_runner_factory()
    with pytest.raises(ValueError):
        train_generations(START, generations=1, league_runner=runner, seed=0, candidate_count=bad)
    with pytest.raises(ValueError):
        train_generations_with_adoption(
            START, generations=1, league_runner=runner, seed=0, candidate_count=bad
        )
    # 検査で止まるので、対局は1回も呼ばれない
    assert calls == []


# JSON-like comment
# {
#   "責務": { "test_existing_behavior_unchanged": "candidate_count を省略した場合と 8 を明示した場合の結果が同じになることを確かめる" },
#   "処理": [
#     "同じ seed で、省略した場合と candidate_count=8 を指定した場合の履歴を比べる",
#     "同じ条件で、採否の記録も一致することを確かめる"
#   ]
# }
def test_existing_behavior_unchanged():
    runner_a, _ = _fake_runner_factory()
    runner_b, _ = _fake_runner_factory()
    assert train_generations(START, 2, runner_a, seed=5) == train_generations(
        START, 2, runner_b, seed=5, candidate_count=8
    )

    runner_c, _ = _fake_runner_factory()
    runner_d, _ = _fake_runner_factory()
    assert train_generations_with_adoption(START, 2, runner_c, seed=5) == (
        train_generations_with_adoption(START, 2, runner_d, seed=5, candidate_count=8)
    )
