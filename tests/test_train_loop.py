"""mahjong_app.train_loop（世代ループ）のテスト。対局は偽の league_runner で代用する。"""

import math

import pytest

from mahjong_app.league import MatchRecord, MatchSpec
from mahjong_app.train_loop import CANDIDATE_COUNT, train_generations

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
#   "責務": { "_fake_runner_factory": "候補ごとに、重み a が大きいほど良い順位の記録を返す偽の league_runner を作る" },
#   "処理": [
#     "呼ばれた回数と各回の候補の件数を calls に積む",
#     "重み a が 0.5 以上の候補は1位、そうでない候補は4位の記録を1件ずつ返す"
#   ],
#   "戻り値": { "runner": "league_runner の代わりの関数", "calls": "呼ばれた回数と候補の件数の記録（list）" }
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
#   "責務": { "test_generations_and_weights_are_finite": "正常系: 世代数の重みが返り、各重みが有限で合計1になる" },
#   "処理": [
#     "generations=3 で実行し、長さ 3 の列になることを確かめる",
#     "各世代の重みが有限で、部品名が開始の重みと一致し、合計が 1 に近いことを確かめる"
#   ]
# }
def test_generations_and_weights_are_finite():
    runner, _ = _fake_runner_factory()
    history = train_generations(START, generations=3, league_runner=runner, seed=7)
    assert len(history) == 3
    for weights in history:
        assert set(weights) == set(START)
        assert all(math.isfinite(value) for value in weights.values())
        assert math.isclose(sum(weights.values()), 1.0, rel_tol=1e-9)


# JSON-like comment
# {
#   "責務": { "test_runner_called_once_per_generation": "偽の league_runner が世代ごとに1回ずつ呼ばれ、候補が毎回その件数で渡されることを確かめる" },
#   "処理": ["generations=4 で、呼び出し回数が 4、各回の候補の件数が CANDIDATE_COUNT であることを確かめる"]
# }
def test_runner_called_once_per_generation():
    runner, calls = _fake_runner_factory()
    train_generations(START, generations=4, league_runner=runner, seed=1)
    assert calls == [CANDIDATE_COUNT] * 4


# JSON-like comment
# {
#   "責務": { "test_same_seed_is_reproducible": "同じ seed と同じ入力なら、結果が同じになることを確かめる" },
#   "処理": ["同じ条件で2回実行し、結果の列が等しいことを確かめる"]
# }
def test_same_seed_is_reproducible():
    first, _ = _fake_runner_factory()
    second, _ = _fake_runner_factory()
    assert train_generations(START, 2, first, seed=5) == train_generations(
        START, 2, second, seed=5
    )


# JSON-like comment
# {
#   "責務": { "test_invalid_inputs_raise_value_error": "不正な入力（世代数・開始の重み・league_runner の戻り値の形）が ValueError になることを確かめる" },
#   "処理": [
#     "generations=0 と generations=True（bool）は ValueError",
#     "start_weights が空の辞書は ValueError",
#     "league_runner が文字列を返す場合は ValueError",
#     "league_runner が MatchRecord でない要素を返す場合は ValueError",
#     "league_runner が呼べない場合は ValueError"
#   ]
# }
def test_invalid_inputs_raise_value_error():
    runner, _ = _fake_runner_factory()
    with pytest.raises(ValueError):
        train_generations(START, generations=0, league_runner=runner, seed=0)
    with pytest.raises(ValueError):
        train_generations(START, generations=True, league_runner=runner, seed=0)
    with pytest.raises(ValueError):
        train_generations({}, generations=1, league_runner=runner, seed=0)
    with pytest.raises(ValueError):
        train_generations(START, generations=1, league_runner=lambda c: "abc", seed=0)
    with pytest.raises(ValueError):
        train_generations(START, generations=1, league_runner=lambda c: [object()], seed=0)
    with pytest.raises(ValueError):
        train_generations(START, generations=1, league_runner=None, seed=0)
