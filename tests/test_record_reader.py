import json

import pytest

from mahjong_app.league import MatchRecord, MatchSpec, append_records, rank_seats
from mahjong_app.record_reader import (
    match_record_from_json,
    match_spec_from_json,
    read_records,
)


# JSON-like comment
# {
#   "責務": { "_sample_records": "成功と失敗の記録を1件ずつ作る（読み直しの確認用）" },
#   "処理": ["成功の記録は点数と順位と版を持ち、失敗の記録は理由を持つ"],
#   "引数": {},
#   "戻り値": { "records": "対戦の記録の列" }
# }
def _sample_records() -> list[MatchRecord]:
    ok_spec = MatchSpec(index=0, seed=123, seats=("a", "b", "c", "d"), rules="default")
    failed_spec = MatchSpec(
        index=1, seed=456, seats=("d", "c", "b", "a"), rules="default"
    )
    points = (30000, 20000, 25000, 25000)
    ok = MatchRecord(
        ok_spec, "ok", points=points, ranks=rank_seats(points), versions=(1, 2, 3, 4)
    )
    failed = MatchRecord(failed_spec, "failed", error="TimeoutError: 制限時間")
    return [ok, failed]


def test_round_trip_through_append_records(tmp_path):
    path = tmp_path / "records.jsonl"
    original = _sample_records()
    append_records(path, original)
    assert read_records(path) == original


def test_missing_key_raises_value_error(tmp_path):
    record = _sample_records()[0].to_json()
    del record["seed"]
    with pytest.raises(ValueError):
        match_record_from_json(record)
    path = tmp_path / "records.jsonl"
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="1 行目"):
        read_records(path)


def test_wrong_type_raises_value_error():
    record = _sample_records()[0].to_json()
    record["points"] = [25000, "x", 25000, 25000]
    with pytest.raises(ValueError):
        match_record_from_json(record)


def test_spec_missing_key_raises_value_error():
    with pytest.raises(ValueError):
        match_spec_from_json({"index": 0, "seed": 1, "seats": ["a", "b", "c", "d"]})


def test_broken_line_reports_line_number(tmp_path):
    path = tmp_path / "records.jsonl"
    lines = [
        json.dumps(r.to_json(), ensure_ascii=False, sort_keys=True)
        for r in _sample_records()
    ]
    path.write_text(lines[0] + "\n" + "{not json\n" + lines[1] + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="2 行目"):
        read_records(path)


def test_empty_file_returns_empty_list(tmp_path):
    path = tmp_path / "empty.jsonl"
    path.write_text("", encoding="utf-8")
    assert read_records(path) == []


def test_blank_lines_are_ignored(tmp_path):
    path = tmp_path / "records.jsonl"
    original = _sample_records()
    append_records(path, original[:1])
    with path.open("a", encoding="utf-8") as handle:
        handle.write("\n   \n")
    append_records(path, original[1:])
    assert read_records(path) == original
