"""mahjong_app.learn_step のテスト。"""

import json
import math

import pytest

from mahjong.weighted_ai import read_weights, write_weights
from mahjong_app.learn_step import (
    _read_match_records,
    learn_step,
    main,
    read_candidates,
)

CURRENT = {"material": 0.5, "safety": 0.3, "pairs": 0.2}
CANDIDATES = {
    "gen001-c001": {"material": 0.8, "safety": 0.1, "pairs": 0.1},
    "gen001-c002": {"material": 0.1, "safety": 0.1, "pairs": 0.8},
    "gen001-c003": {"material": 0.2, "safety": 0.7, "pairs": 0.1},
}


# JSON-like comment
# {
#   "責務": { "_row": "対局記録 1 行分の辞書（to_json の形）を作る" },
#   "引数": {
#     "index": "対局の番号",
#     "seats": "座席ごとの AI の名前（4 つ）",
#     "ranks": "座席ごとの順位（4 つ）"
#   },
#   "戻り値": { "row": "JSON の 1 行に書ける辞書" }
# }
def _row(index, seats, ranks):
    return {
        "index": index,
        "seed": index,
        "seats": list(seats),
        "rules": "mahjongsoul_dan",
        "status": "ok",
        "points": [40000, 30000, 20000, 10000],
        "ranks": list(ranks),
        "error": None,
        "versions": None,
    }


# JSON-like comment
# {
#   "責務": { "_write_records": "行の辞書の列を、JSON Lines のファイルに書く" },
#   "引数": {
#     "path": "書き出す先のパス",
#     "rows": "行の辞書の列"
#   },
#   "副作用": "path のファイルを作る（既存の内容は置き換える）"
# }
def _write_records(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


# JSON-like comment
# {
#   "責務": { "_write_candidates": "候補の辞書を、{\"candidates\": 辞書} の JSON ファイルに書く" },
#   "引数": {
#     "path": "書き出す先のパス",
#     "candidates": "候補名から部品ごとの重みへの辞書"
#   },
#   "副作用": "path のファイルを作る（既存の内容は置き換える）"
# }
def _write_candidates(path, candidates):
    path.write_text(json.dumps({"candidates": candidates}), encoding="utf-8")


# JSON-like comment
# {
#   "責務": { "_sample_rows": "3 つの候補が 4 席に入る対局の記録を作る" },
#   "処理": ["候補を席を変えて入れた対局を 2 つ作り、3 つの候補が全て現れるようにする"],
#   "戻り値": { "rows": "行の辞書の列" }
# }
def _sample_rows():
    return [
        _row(
            0,
            ("gen001-c001", "gen001-c002", "gen001-c003", "gen001-c001"),
            (1, 2, 4, 3),
        ),
        _row(
            1,
            ("gen001-c002", "gen001-c001", "gen001-c003", "gen001-c003"),
            (4, 1, 3, 2),
        ),
    ]


# JSON-like comment
# {
#   "責務": { "_setup": "一時ディレクトリに現在の重み、候補、対局記録を作り、そのパスを返す" },
#   "引数": {
#     "tmp_path": "pytest の一時ディレクトリ",
#     "rows": "対局記録の行（省略時は _sample_rows）",
#     "candidates": "候補（省略時は CANDIDATES）"
#   },
#   "戻り値": { "paths": "(重みのパス, 候補のパス, 記録のパス)" }
# }
def _setup(tmp_path, rows=None, candidates=None):
    weights = tmp_path / "current.json"
    write_weights(str(weights), CURRENT)
    candidate_file = tmp_path / "candidates.json"
    _write_candidates(candidate_file, CANDIDATES if candidates is None else candidates)
    records = tmp_path / "records.jsonl"
    _write_records(records, _sample_rows() if rows is None else rows)
    return str(weights), str(candidate_file), str(records)


# JSON-like comment
# {
#   "責務": { "test_same_input_same_seed_same_output": "同じ入力と seed なら、出力の重みも書いたファイルも同じになることを確かめる" },
#   "処理": ["同じ入力で 2 回実行し、返り値と書いたファイルを比べる"],
#   "引数": { "tmp_path": "pytest の一時ディレクトリ" }
# }
def test_same_input_same_seed_same_output(tmp_path):
    weights, candidates, records = _setup(tmp_path)
    first = learn_step(weights, candidates, records, str(tmp_path / "a.json"), seed=5)
    second = learn_step(weights, candidates, records, str(tmp_path / "b.json"), seed=5)
    assert first == second
    assert (tmp_path / "a.json").read_text(encoding="utf-8") == (
        tmp_path / "b.json"
    ).read_text(encoding="utf-8")


# JSON-like comment
# {
#   "責務": { "test_empty_records_raise": "対局記録が空なら ValueError になり、ファイルを書かないことを確かめる" },
#   "引数": { "tmp_path": "pytest の一時ディレクトリ" }
# }
def test_empty_records_raise(tmp_path):
    weights, candidates, records = _setup(tmp_path, rows=[])
    with pytest.raises(ValueError):
        learn_step(weights, candidates, records, str(tmp_path / "out.json"), seed=1)
    assert not (tmp_path / "out.json").exists()


# JSON-like comment
# {
#   "責務": { "test_empty_weights_raise": "重みが空なら ValueError になることを確かめる" },
#   "引数": { "tmp_path": "pytest の一時ディレクトリ" }
# }
def test_empty_weights_raise(tmp_path):
    weights = tmp_path / "empty.json"
    weights.write_text(json.dumps({"format": 1, "weights": {}}), encoding="utf-8")
    _, candidates, records = _setup(tmp_path)
    with pytest.raises(ValueError):
        learn_step(
            str(weights), candidates, records, str(tmp_path / "out.json"), seed=1
        )


# JSON-like comment
# {
#   "責務": { "test_name_mismatch_writes_nothing": "記録の AI 名と候補名が一致しないなら ValueError になり、出力を作らないことを確かめる" },
#   "処理": [
#     "候補に記録に無い名前を足す",
#     "候補から記録にある名前を欠かす",
#     "どちらも出力のファイルは作られない"
#   ],
#   "引数": { "tmp_path": "pytest の一時ディレクトリ" }
# }
def test_name_mismatch_writes_nothing(tmp_path):
    extra = dict(CANDIDATES, **{"gen001-c009": {"material": 1.0}})
    weights, candidates, records = _setup(tmp_path, candidates=extra)
    out = tmp_path / "out.json"
    with pytest.raises(ValueError, match="一致しません"):
        learn_step(weights, candidates, records, str(out), seed=1)
    assert not out.exists()

    missing = {name: CANDIDATES[name] for name in ("gen001-c001", "gen001-c002")}
    (tmp_path / "m").mkdir()
    weights, candidates, records = _setup(tmp_path / "m", candidates=missing)
    with pytest.raises(ValueError, match="一致しません"):
        learn_step(weights, candidates, records, str(out), seed=1)
    assert not out.exists()


# JSON-like comment
# {
#   "責務": { "test_part_mismatch_raises": "候補の部品名が現在の重みの部品名と一致しないなら ValueError になることを確かめる" },
#   "引数": { "tmp_path": "pytest の一時ディレクトリ" }
# }
def test_part_mismatch_raises(tmp_path):
    bad = {name: {"material": 0.5, "wind": 0.5} for name in CANDIDATES}
    weights, candidates, records = _setup(tmp_path, candidates=bad)
    out = tmp_path / "out.json"
    with pytest.raises(ValueError):
        learn_step(weights, candidates, records, str(out), seed=1)
    assert not out.exists()


# JSON-like comment
# {
#   "責務": { "test_invalid_candidates_file_raises": "候補ファイルの形が不正なら ValueError になることを確かめる" },
#   "引数": { "tmp_path": "pytest の一時ディレクトリ" }
# }
def test_invalid_candidates_file_raises(tmp_path):
    bad_shape = tmp_path / "bad_shape.json"
    bad_shape.write_text(json.dumps({"weights": {}}), encoding="utf-8")
    with pytest.raises(ValueError, match="candidates"):
        read_candidates(str(bad_shape))

    not_number = tmp_path / "not_number.json"
    not_number.write_text(
        json.dumps({"candidates": {"gen001-c001": {"material": "x"}}}), encoding="utf-8"
    )
    with pytest.raises(ValueError):
        read_candidates(str(not_number))

    boolean = tmp_path / "boolean.json"
    boolean.write_text(
        json.dumps({"candidates": {"gen001-c001": {"material": True}}}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        read_candidates(str(boolean))

    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError):
        read_candidates(str(broken))


# JSON-like comment
# {
#   "責務": { "test_output_is_normalized_and_finite": "出力の重みが部品名どおりで、有限かつ合計 1 に正規化されていることを確かめる" },
#   "引数": { "tmp_path": "pytest の一時ディレクトリ" }
# }
def test_output_is_normalized_and_finite(tmp_path):
    weights, candidates, records = _setup(tmp_path)
    out = tmp_path / "next.json"
    result = learn_step(weights, candidates, records, str(out), seed=3)
    loaded = read_weights(str(out))
    assert set(loaded) == set(CURRENT)
    assert all(math.isfinite(v) for v in loaded.values())
    assert all(math.isclose(loaded[k], result[k], rel_tol=1e-12) for k in CURRENT)
    assert math.isclose(sum(loaded.values()), 1.0, rel_tol=1e-9)


# JSON-like comment
# {
#   "責務": { "test_main_returns_codes": "main が成功で 0、入力の誤りで 2 を返すことを確かめる" },
#   "引数": { "tmp_path": "pytest の一時ディレクトリ" }
# }
def test_main_returns_codes(tmp_path):
    weights, candidates, records = _setup(tmp_path)
    out = str(tmp_path / "cli.json")
    argv = [
        "--weights",
        weights,
        "--candidates",
        candidates,
        "--records",
        records,
        "--out",
        out,
        "--seed",
        "2",
    ]
    assert main(argv) == 0
    assert read_weights(out)
    empty = tmp_path / "none.jsonl"
    empty.write_text("", encoding="utf-8")
    bad_argv = [
        "--weights",
        weights,
        "--candidates",
        candidates,
        "--records",
        str(empty),
        "--out",
        out,
        "--seed",
        "2",
    ]
    assert main(bad_argv) == 2


# JSON-like comment
# {
#   "責務": { "test_invalid_ranks_raise": "ranks が長さ 4 でない、または整数でない行は、行番号つきの ValueError になることを確かめる" },
#   "処理": [
#     "長さ 3、長さ 5、要素が文字列、要素が bool、要素が小数の 5 種類の行を 1 行ずつ書く",
#     "どれも _read_match_records が ValueError にし、文言に行番号が入ることを確かめる",
#     "ranks が null の行（失敗した対局）は通ることも確かめる"
#   ],
#   "引数": { "tmp_path": "pytest の一時ディレクトリ" }
# }
def test_invalid_ranks_raise(tmp_path):
    bad_ranks = [
        [1, 2, 3],
        [1, 2, 3, 4, 5],
        [1, 2, 3, "4"],
        [1, 2, 3, True],
        [1, 2, 3, 4.5],
    ]
    for index, ranks in enumerate(bad_ranks):
        path = tmp_path / f"bad{index}.jsonl"
        _write_records(path, [_row(0, ("a", "b", "c", "d"), ranks)])
        with pytest.raises(ValueError, match="1 行目"):
            _read_match_records(str(path))
    failed = tmp_path / "failed.jsonl"
    row = _row(0, ("a", "b", "c", "d"), (1, 2, 3, 4))
    row["ranks"] = None
    row["status"] = "error"
    _write_records(failed, [row])
    assert len(_read_match_records(str(failed))) == 1


# JSON-like comment
# {
#   "責務": { "test_huge_weight_integer_raises_value_error": "候補の重みが float にできない巨大な JSON 整数（10**309）なら、OverflowError ではなく ValueError になることを確かめる" },
#   "引数": { "tmp_path": "pytest の一時ディレクトリ" }
# }
def test_huge_weight_integer_raises_value_error(tmp_path):
    path = tmp_path / "huge.json"
    path.write_text(
        '{"candidates": {"gen001-c001": {"material": ' + str(10**309) + "}}}",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="大きすぎ"):
        read_candidates(str(path))


# JSON-like comment
# {
#   "責務": { "test_seats_ranks_length_mismatch_raises": "seats と ranks の件数が一致しない行は、黙って捨てず行番号つきの ValueError になることを確かめる" },
#   "処理": [
#     "seats が 3 件、ranks が 4 件の行を書く",
#     "_read_match_records が ValueError にし、文言に行番号が入ることを確かめる",
#     "seats が 4 件、ranks が 4 件の行は通ることも確かめる"
#   ],
#   "引数": { "tmp_path": "pytest の一時ディレクトリ" }
# }
def test_seats_ranks_length_mismatch_raises(tmp_path):
    path = tmp_path / "mismatch.jsonl"
    _write_records(path, [_row(0, ("a", "b", "c"), (1, 2, 3, 4))])
    with pytest.raises(ValueError, match="1 行目"):
        _read_match_records(str(path))
    ok = tmp_path / "ok.jsonl"
    _write_records(ok, [_row(0, ("a", "b", "c", "d"), (1, 2, 3, 4))])
    assert len(_read_match_records(str(ok))) == 1
