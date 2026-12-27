"""mahjong_app.train_loop の採用判定つき世代ループ（train_generations_with_adoption）のテスト。

対局は固定の league_runner で代用する。before と after の対戦（候補2件の1回の呼び出し）は、
事前に決めた平均順位の組を順に返す。候補1件以上の呼び出し（候補の一覧）は全候補 (1, 2, 3, 4) を返す。
"""

import math

import pytest

from mahjong_app.adoption import ADOPT, REJECT
from mahjong_app.league import MatchRecord, MatchSpec
from mahjong_app.train_loop import CANDIDATE_COUNT, train_generations_with_adoption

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
#   "責務": { "_scripted_runner_factory": "before と after の2件の対戦の呼び出しには事前の平均順位の組を順に返し、候補の一覧の呼び出しには全候補が (1, 2, 3, 4) の記録を返す偽の league_runner を作る" },
#   "処理": [
#     "候補2件の呼び出し（before と after の対戦）は、pair_ranks から (before の順位, after の順位) を順に1組取り出し、それぞれの名前の記録を返す（尽きたら AssertionError）",
#     "それ以外の呼び出しは、候補ごとに (1, 2, 3, 4) の順位の記録を返す",
#     "呼ばれた候補の list を calls に積む"
#   ],
#   "引数": { "pair_ranks": "before と after の対戦で返す順位の組（世代ごと、順に使う）" },
#   "戻り値": { "runner": "league_runner の代わりの関数", "calls": "呼ばれた候補の list の記録" }
# }
def _scripted_runner_factory(pair_ranks: list[tuple[int, int]]):
    calls: list[list[tuple[str, dict[str, float]]]] = []
    remaining = list(pair_ranks)

    def runner(candidates):
        calls.append([(name, dict(weights)) for name, weights in candidates])
        if len(candidates) == 2 and candidates[0][0].endswith("-before"):
            if not remaining:
                raise AssertionError("before と after の対戦の呼び出しが想定より多い")
            before_rank, after_rank = remaining.pop(0)
            before_name, after_name = candidates[0][0], candidates[1][0]
            return [
                _fake_record(before_name, 0, (before_rank,) * 4),
                _fake_record(after_name, 1, (after_rank,) * 4),
            ]
        records = []
        for index, (name, _weights) in enumerate(candidates):
            records.append(_fake_record(name, index, (1, 2, 3, 4)))
        return records

    return runner, calls


# JSON-like comment
# {
#   "責務": { "_pair_calls": "偽の league_runner の呼び出しの記録から、before と after の対戦の呼び出し（候補2件）だけを取り出す" },
#   "引数": { "calls": "呼ばれた候補の list の記録" },
#   "戻り値": { "pair_calls": "候補2件の呼び出しの list" }
# }
def _pair_calls(calls):
    return [call for call in calls if len(call) == 2]


# JSON-like comment
# {
#   "責務": { "test_improvement_is_adopted": "改善（after が before より小さい）なら採用され、更新後の重みが次の世代の現在になることを確かめる" },
#   "処理": [
#     "before=2、after=1 の対戦の順位にして1世代実行する",
#     "判定が adopt で、対戦の呼び出しの after の重みが採用後の重みと一致することを確かめる",
#     "採用後の重みは開始の重みと異なり、有限で合計が 1 に近いことを確かめる"
#   ]
# }
def test_improvement_is_adopted():
    runner, calls = _scripted_runner_factory([(2, 1)])
    history, records = train_generations_with_adoption(START, 1, runner, seed=3)
    assert records[0]["decision"] == ADOPT
    pair = _pair_calls(calls)[0]
    assert pair[0] == ("gen000-before", START)
    assert history[0] == pair[1][1]
    assert history[0] != START
    assert all(math.isfinite(value) for value in history[0].values())
    assert math.isclose(sum(history[0].values()), 1.0, rel_tol=1e-9)


# JSON-like comment
# {
#   "責務": { "test_worse_is_rejected_and_weights_kept": "悪化（after が before より大きい）なら不採用で、現在の重みが変わらないことを確かめる" },
#   "処理": [
#     "before=1、after=2 の対戦の順位にして2世代実行する",
#     "両世代とも reject で、採用後の重みが開始の重みと同じことを確かめる"
#   ]
# }
def test_worse_is_rejected_and_weights_kept():
    runner, _ = _scripted_runner_factory([(1, 2), (1, 2)])
    history, records = train_generations_with_adoption(START, 2, runner, seed=3)
    assert [record["decision"] for record in records] == [REJECT, REJECT]
    assert history == [START, START]


# JSON-like comment
# {
#   "責務": { "test_equal_is_rejected": "同値（before と after が等しい）なら不採用で、重みが変わらないことを確かめる" },
#   "処理": ["before=2、after=2 の対戦の順位にして1世代実行し、reject で開始の重みが残ることを確かめる"]
# }
def test_equal_is_rejected():
    runner, _ = _scripted_runner_factory([(2, 2)])
    history, records = train_generations_with_adoption(START, 1, runner, seed=3)
    assert records[0]["decision"] == REJECT
    assert history == [START]


# JSON-like comment
# {
#   "責務": { "test_records_contents": "採否の記録に、世代番号・before・after・判定が世代ごとに入ることを確かめる" },
#   "処理": [
#     "2世代で、1世代目は改善（adopt）、2世代目は悪化（reject）にする",
#     "記録の件数が2、各要素のキーが generation・before・after・decision の4つ、値が期待どおりであることを確かめる"
#   ]
# }
def test_records_contents():
    runner, _ = _scripted_runner_factory([(3, 1), (1, 4)])
    _history, records = train_generations_with_adoption(START, 2, runner, seed=9)
    assert len(records) == 2
    for record in records:
        assert set(record) == {"generation", "before", "after", "decision"}
    assert records[0] == {"generation": 0, "before": 3, "after": 1, "decision": ADOPT}
    assert records[1] == {"generation": 1, "before": 1, "after": 4, "decision": REJECT}


# JSON-like comment
# {
#   "責務": { "test_same_seed_is_reproducible": "同じ seed と同じ対戦の順位なら、重みの列と採否の記録が同じになることを確かめる" },
#   "処理": ["同じ条件で2回実行し、結果の組が等しいことを確かめる"]
# }
def test_same_seed_is_reproducible():
    first, _ = _scripted_runner_factory([(2, 1), (1, 1)])
    second, _ = _scripted_runner_factory([(2, 1), (1, 1)])
    assert train_generations_with_adoption(START, 2, first, seed=11) == (
        train_generations_with_adoption(START, 2, second, seed=11)
    )


# JSON-like comment
# {
#   "責務": { "test_before_and_after_share_one_call": "before と after が同じ league_runner の1回の呼び出しで対戦し、候補の名前と重みが正しいことを確かめる" },
#   "処理": [
#     "1世代実行し、候補2件の呼び出しがちょうど1回であることを確かめる",
#     "その呼び出しの名前は gen000-before と gen000-after で、before は開始の重み、after は採用後（更新後）の重みであることを確かめる",
#     "候補の一覧の呼び出しは CANDIDATE_COUNT 件であることを確かめる"
#   ]
# }
def test_before_and_after_share_one_call():
    runner, calls = _scripted_runner_factory([(2, 1)])
    history, _ = train_generations_with_adoption(START, 1, runner, seed=4)
    pool_calls = [call for call in calls if len(call) == CANDIDATE_COUNT]
    pair_calls = _pair_calls(calls)
    assert len(pool_calls) == 1
    assert len(pair_calls) == 1
    names = [name for name, _weights in pair_calls[0]]
    assert names == ["gen000-before", "gen000-after"]
    assert pair_calls[0][0][1] == START
    assert pair_calls[0][1][1] == history[0]


# JSON-like comment
# {
#   "責務": { "test_invalid_inputs_raise_value_error": "不正な入力と、対戦の平均順位が求まらない場合が ValueError になることを確かめる" },
#   "処理": [
#     "generations=0 と generations=True は ValueError",
#     "start_weights が空の辞書は ValueError",
#     "league_runner が None の場合は ValueError",
#     "before と after の対戦の呼び出しが順位の無い記録だけを返す場合は ValueError（黙って既定値にしない）"
#   ]
# }
def test_invalid_inputs_raise_value_error():
    runner, _ = _scripted_runner_factory([(1, 1)])
    with pytest.raises(ValueError):
        train_generations_with_adoption(START, generations=0, league_runner=runner, seed=0)
    with pytest.raises(ValueError):
        train_generations_with_adoption(START, generations=True, league_runner=runner, seed=0)
    with pytest.raises(ValueError):
        train_generations_with_adoption({}, generations=1, league_runner=runner, seed=0)
    with pytest.raises(ValueError):
        train_generations_with_adoption(START, generations=1, league_runner=None, seed=0)

    def no_rank_runner(candidates):
        if len(candidates) == 2 and candidates[0][0].endswith("-before"):
            records = []
            for index, (name, _w) in enumerate(candidates):
                spec = MatchSpec(index=index, seed=0, seats=(name, name, name, name), rules="test")
                records.append(MatchRecord(match=spec, status="ok", ranks=None))
            return records
        return [_fake_record(name, i, (1, 2, 3, 4)) for i, (name, _w) in enumerate(candidates)]

    with pytest.raises(ValueError):
        train_generations_with_adoption(START, generations=1, league_runner=no_rank_runner, seed=0)
