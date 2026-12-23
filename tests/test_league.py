import json
import time
from collections import Counter

import pytest

from mahjong_app.league import (
    AiEntry,
    MatchRecord,
    Registry,
    append_records,
    build_matches,
    load_registry,
    rank_seats,
    run_league,
    schedule_random,
    schedule_round_robin,
    schedule_specified,
    summarize,
)

FOUR_POINTS = (25000, 25000, 25000, 25000)


# JSON-like comment
# {
#   "責務": { "_registry": "テスト用に、名前の列の AI を登録した台帳を作る" },
#   "処理": ["名前ごとに、既定のプリセットで AiEntry を登録する"],
#   "引数": { "names": "登録する AI の名前の列" },
#   "戻り値": { "registry": "登録済みの台帳" }
# }
def _registry(*names):
    registry = Registry()
    for name in names:
        registry.add(AiEntry(name=name, version=1, spec=f"{name}.py:decide", rules="mahjongsoul_dan"))
    return registry


# JSON-like comment
# {
#   "責務": { "test_registry_rejects_duplicate_and_unknown_rules": "登録の重複、空の名前、知らないルールを誤りにする" },
#   "引数": {},
#   "処理": ["同じ名前を2回登録する", "空の名前を登録する", "知らないプリセットで登録する"],
#   "戻り値": [],
#   "エラー": { "ValueError": "それぞれ誤りとして拒否される" }
# }
def test_registry_rejects_duplicate_and_unknown_rules():
    registry = _registry("a")
    with pytest.raises(ValueError):
        registry.add(AiEntry("a", 2, "a.py:decide", "mahjongsoul_dan"))
    with pytest.raises(ValueError):
        registry.add(AiEntry("", 1, "x.py:decide", "mahjongsoul_dan"))
    with pytest.raises(ValueError):
        registry.add(AiEntry("b", 1, "b.py:decide", "存在しないプリセット"))


# JSON-like comment
# {
#   "責務": { "test_registry_is_persisted_and_reloaded": "登録が台帳のファイルに残り、読み直すと同じ台帳になることを確かめる" },
#   "処理": ["2件登録して追記する", "ファイルから読み直す", "名前と順序を比べる"],
#   "引数": { "tmp_path": "一時のフォルダ" },
#   "戻り値": [],
#   "期待": "読み直した台帳は、登録した名前と順序が同じ"
# }
def test_registry_is_persisted_and_reloaded(tmp_path):
    path = tmp_path / "registry.jsonl"
    registry = Registry()
    registry.add(AiEntry("a", 1, "a.py:decide", "mahjongsoul_dan"), store_path=path)
    registry.add(AiEntry("b", 1, "b.py:decide", "mahjongsoul_dan"), store_path=path)
    assert load_registry(path).names() == ["a", "b"]


# JSON-like comment
# {
#   "責務": { "test_load_registry_reports_bad_line": "台帳の壊れた行を、行の番号付きの誤りにすることを確かめる" },
#   "処理": ["JSON でない行を書く", "読み込む"],
#   "引数": { "tmp_path": "一時のフォルダ" },
#   "戻り値": [],
#   "エラー": { "ValueError": "行の番号を含む誤り" }
# }
def test_load_registry_reports_bad_line(tmp_path):
    path = tmp_path / "registry.jsonl"
    path.write_text("これは JSON ではない\n", encoding="utf-8")
    with pytest.raises(ValueError, match="1 行目"):
        load_registry(path)


# JSON-like comment
# {
#   "責務": { "test_round_robin_balances_every_seat": "総当たりで、各 AI が各座席に同じ回数ずつ座ることを確かめる" },
#   "引数": {},
#   "処理": [
#     "5人の登録で総当たりの座席列を作る",
#     "全ての対戦が4人の異なる名前を持つことを確かめる",
#     "各 AI の座席ごとの回数を数える"
#   ],
#   "戻り値": [],
#   "期待": "対戦数は5組×24通り。全 AI の座席ごとの回数が同じ値になる"
# }
def test_round_robin_balances_every_seat():
    registry = _registry("a", "b", "c", "d", "e")
    groups = list(schedule_round_robin(registry))
    assert len(groups) == 5 * 24
    assert all(len(set(g)) == 4 and len(g) == 4 for g in groups)
    counts = Counter((name, seat) for group in groups for seat, name in enumerate(group))
    assert set(counts.values()) == {24}


# JSON-like comment
# {
#   "責務": { "test_random_schedule_is_deterministic": "同じシードなら同じ列になり、違うシードなら違う列になることを確かめる" },
#   "引数": {},
#   "処理": ["同じシードで2回作る", "別のシードで作る"],
#   "戻り値": [],
#   "期待": "同じシードは同じ列、別のシードは別の列"
# }
def test_random_schedule_is_deterministic():
    registry = _registry("a", "b", "c", "d", "e", "f")
    first = schedule_random(registry, 50, seed=7)
    assert first == schedule_random(registry, 50, seed=7)
    assert first != schedule_random(registry, 50, seed=8)


# JSON-like comment
# {
#   "責務": { "test_random_schedule_balances_seats": "ランダムな対戦でも、座席の回数の差が小さいことを確かめる" },
#   "引数": {},
#   "処理": ["6人から240対戦を作る", "AI ごとに、座席の回数の最大と最小の差を調べる"],
#   "戻り値": [],
#   "期待": "同じ AI の座席の回数の差は、どの座席でも3以下"
# }
def test_random_schedule_balances_seats():
    registry = _registry("a", "b", "c", "d", "e", "f")
    groups = schedule_random(registry, 240, seed=3)
    counts = Counter((name, seat) for group in groups for seat, name in enumerate(group))
    for name in "abcdef":
        per_seat = [counts[(name, seat)] for seat in range(4)]
        assert max(per_seat) - min(per_seat) <= 3, (name, per_seat)


# JSON-like comment
# {
#   "責務": { "test_random_schedule_needs_four_ais": "4人未満ではランダムな対戦を作らないことを確かめる" },
#   "引数": {},
#   "戻り値": [],
#   "エラー": { "ValueError": "登録が4人未満" }
# }
def test_random_schedule_needs_four_ais():
    with pytest.raises(ValueError):
        schedule_random(_registry("a", "b", "c"), 4, seed=1)


# JSON-like comment
# {
#   "責務": { "test_specified_groups_are_checked": "指定の組の、重複と未登録の名前を誤りにし、3人の組も拒否することを確かめる" },
#   "引数": {},
#   "処理": ["重複のある組", "未登録の名前を含む組", "3人だけの組"],
#   "戻り値": [],
#   "エラー": { "ValueError": "それぞれ誤りとして拒否される" }
# }
def test_specified_groups_are_checked():
    registry = _registry("a", "b", "c", "d")
    with pytest.raises(ValueError):
        schedule_specified(registry, [("a", "a", "b", "c")], 1)
    with pytest.raises(ValueError):
        schedule_specified(registry, [("a", "b", "c", "z")], 1)
    with pytest.raises(ValueError):
        schedule_specified(registry, [("a", "b", "c")], 1)


# JSON-like comment
# {
#   "責務": { "test_specified_rotation_is_shared_by_reordered_groups": "同じ4人を並べ替えて指定しても、座席の回転を共有することを確かめる" },
#   "引数": {},
#   "処理": ["同じ4人を、順序を変えて2組指定し、1組ずつ回数を渡す", "座席の並びを比べる"],
#   "戻り値": [],
#   "期待": "2組目は、1組目の続きの座席の並びから始まる（同じ座席の並びを繰り返さない）"
# }
def test_specified_rotation_is_shared_by_reordered_groups():
    registry = _registry("a", "b", "c", "d")
    groups = schedule_specified(registry, [("a", "b", "c", "d"), ("d", "c", "b", "a")], 1)
    assert len(set(groups)) == 2


# JSON-like comment
# {
#   "責務": { "test_match_seed_depends_on_index_and_league_seed": "対戦のシードが番号とリーグのシードで決まり、組の内容には依らないことを確かめる" },
#   "引数": {},
#   "処理": ["同じ番号で、違う組を渡す", "同じ入力を2回作って比べる", "番号ごとに違うシードになることを確かめる"],
#   "戻り値": [],
#   "期待": "組が違っても同じ番号・同じリーグのシードならシードは同じ。番号が違えばシードも違う"
# }
def test_match_seed_depends_on_index_and_league_seed():
    same_index_a = build_matches([("a", "b", "c", "d")], league_seed=11, rules="mahjongsoul_dan")[0]
    same_index_b = build_matches([("e", "f", "g", "h")], league_seed=11, rules="mahjongsoul_dan")[0]
    assert same_index_a.seed == same_index_b.seed
    matches = build_matches([("a", "b", "c", "d")] * 3, league_seed=11, rules="mahjongsoul_dan")
    assert len({m.seed for m in matches}) == 3


# JSON-like comment
# {
#   "責務": { "test_build_matches_rejects_bad_input": "知らないルール、3人の組、重複のある組を、対戦を作る前に拒否することを確かめる" },
#   "引数": {},
#   "戻り値": [],
#   "エラー": { "ValueError": "それぞれ誤りとして拒否される" }
# }
def test_build_matches_rejects_bad_input():
    with pytest.raises(ValueError):
        build_matches([("a", "b", "c", "d")], league_seed=1, rules="存在しないプリセット")
    with pytest.raises(ValueError):
        build_matches([("a", "b", "c")], league_seed=1, rules="mahjongsoul_dan")
    with pytest.raises(ValueError):
        build_matches([("a", "a", "b", "c")], league_seed=1, rules="mahjongsoul_dan")


# JSON-like comment
# {
#   "責務": { "test_rank_ties_go_to_lower_seat": "点数の同点は座席番号の小さい方を上位にすることを確かめる" },
#   "引数": {},
#   "処理": ["同点を含む点数を順位にする"],
#   "戻り値": [],
#   "期待": "同点の座席は、番号の小さい方が上の順位になる"
# }
def test_rank_ties_go_to_lower_seat():
    assert rank_seats((25000, 25000, 30000, 20000)) == (2, 3, 1, 4)


# JSON-like comment
# {
#   "責務": { "test_failed_match_is_recorded_and_league_continues": "例外を出す対戦を失敗として記録し、残りの対戦を続けることを確かめる" },
#   "引数": {},
#   "処理": ["3つの対戦のうち真ん中だけ例外を出す", "実行する"],
#   "戻り値": [],
#   "期待": "3件の記録があり、真ん中だけ failed で、理由が残る"
# }
def test_failed_match_is_recorded_and_league_continues():
    matches = build_matches([("a", "b", "c", "d")] * 3, league_seed=1, rules="mahjongsoul_dan")

    def play(match):
        if match.index == 1:
            raise RuntimeError("応答がない")
        return FOUR_POINTS

    records = run_league(matches, play)
    assert [r.status for r in records] == ["ok", "failed", "ok"]
    assert records[1].error.startswith("RuntimeError")


# JSON-like comment
# {
#   "責務": { "test_slow_match_times_out_and_league_continues": "制限時間を過ぎる対戦を失敗にし、次の対戦へ進むことを確かめる" },
#   "引数": {},
#   "処理": ["1つ目の対戦を、制限時間より長く止める", "2つ目は、すぐに終わる", "制限時間を0.2秒にして実行する"],
#   "戻り値": [],
#   "期待": "1つ目は failed（TimeoutError）、2つ目は ok"
# }
def test_slow_match_times_out_and_league_continues():
    matches = build_matches([("a", "b", "c", "d")] * 2, league_seed=1, rules="mahjongsoul_dan")

    def play(match):
        if match.index == 0:
            time.sleep(2)
        return FOUR_POINTS

    records = run_league(matches, play, timeout_seconds=0.2)
    assert [r.status for r in records] == ["failed", "ok"]
    assert records[0].error.startswith("TimeoutError")


# JSON-like comment
# {
#   "責務": { "test_invalid_points_are_failures": "点数が4つの整数でない結果、特に真偽値を、失敗として記録することを確かめる" },
#   "引数": {},
#   "処理": ["3つだけの点数", "真偽値を含む点数"],
#   "戻り値": [],
#   "期待": "どちらも failed になる"
# }
def test_invalid_points_are_failures():
    matches = build_matches([("a", "b", "c", "d")] * 2, league_seed=1, rules="mahjongsoul_dan")
    records = run_league(matches, lambda m: (1, 2, 3) if m.index == 0 else (True, 1, 2, 3))
    assert [r.status for r in records] == ["failed", "failed"]


# JSON-like comment
# {
#   "責務": { "test_store_is_append_only": "記録のファイルに追記され、既存の行が書き換えられないことを確かめる" },
#   "処理": ["同じファイルに2回追記する", "行数と内容を読む"],
#   "引数": { "tmp_path": "一時のフォルダ" },
#   "戻り値": [],
#   "期待": "行は追記の順に並び、先の行は変わらない"
# }
def test_store_is_append_only(tmp_path):
    path = tmp_path / "league.jsonl"
    matches = build_matches([("a", "b", "c", "d")] * 2, league_seed=1, rules="mahjongsoul_dan")
    run_league(matches[:1], lambda m: FOUR_POINTS, store_path=path)
    first_line = path.read_text(encoding="utf-8").splitlines()[0]
    run_league(matches[1:], lambda m: (30000, 20000, 25000, 25000), store_path=path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert lines[0] == first_line
    assert json.loads(lines[1])["index"] == 1


# JSON-like comment
# {
#   "責務": { "test_append_does_not_join_lines": "末尾に改行のない記録の後に追記しても、1行に続けて書かないことを確かめる" },
#   "処理": ["改行なしで1行書いたファイルに、記録を追記する", "全ての行を JSON として読む"],
#   "引数": { "tmp_path": "一時のフォルダ" },
#   "戻り値": [],
#   "期待": "2行とも、単独で JSON として読める"
# }
def test_append_does_not_join_lines(tmp_path):
    path = tmp_path / "league.jsonl"
    path.write_text('{"index": 0}', encoding="utf-8")
    spec = build_matches([("a", "b", "c", "d")], league_seed=1, rules="mahjongsoul_dan")[0]
    append_records(path, [MatchRecord(spec, "failed", error="x")])
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert rows[0] == {"index": 0}
    assert rows[1]["status"] == "failed"


# JSON-like comment
# {
#   "責務": { "test_record_keeps_seat_versions": "対戦の記録に、座席ごとの AI の版の番号が残ることを確かめる" },
#   "処理": ["版の対応を渡して対戦を回す", "記録の versions を読む"],
#   "引数": {},
#   "戻り値": [],
#   "期待": "記録の versions は、座席の順の版の番号になる"
# }
def test_record_keeps_seat_versions():
    matches = build_matches([("a", "b", "c", "d")], league_seed=1, rules="mahjongsoul_dan")
    records = run_league(matches, lambda m: FOUR_POINTS, versions={"a": 1, "b": 2, "c": 3, "d": 4})
    assert records[0].versions == (1, 2, 3, 4)
    assert records[0].to_json()["versions"] == [1, 2, 3, 4]


# JSON-like comment
# {
#   "責務": { "test_rerun_does_not_record_again": "記録済みの対戦を、同じファイルへの再実行で二重に記録しないことを確かめる" },
#   "処理": ["3対戦のうち1つを記録する", "同じ3対戦を、同じファイルで回す", "行数を数える"],
#   "引数": { "tmp_path": "一時のフォルダ" },
#   "戻り値": [],
#   "期待": "記録は計3行。同じ番号は1度だけ記録される"
# }
def test_rerun_does_not_record_again(tmp_path):
    path = tmp_path / "league.jsonl"
    matches = build_matches([("a", "b", "c", "d")] * 3, league_seed=1, rules="mahjongsoul_dan")
    run_league(matches[:1], lambda m: FOUR_POINTS, store_path=path)
    run_league(matches, lambda m: FOUR_POINTS, store_path=path)
    indexes = [json.loads(line)["index"] for line in path.read_text(encoding="utf-8").splitlines()]
    assert sorted(indexes) == [0, 1, 2]


# JSON-like comment
# {
#   "責務": { "test_build_matches_can_start_later": "別の列を、続きの番号で作れることを確かめる" },
#   "処理": ["番号10から2対戦を作る", "番号を確かめる"],
#   "引数": {},
#   "戻り値": [],
#   "期待": "番号は 10 と 11"
# }
def test_build_matches_can_start_later():
    matches = build_matches([("a", "b", "c", "d")] * 2, league_seed=1, rules="mahjongsoul_dan", start_index=10)
    assert [m.index for m in matches] == [10, 11]


# JSON-like comment
# {
#   "責務": { "test_summary_counts_seats_and_failures": "AI ごとの対戦数、平均順位、1位と4位の率、失敗の数を集計し、同じ番号は1度だけ数えることを確かめる" },
#   "引数": {},
#   "処理": ["a が1位、d が4位の対戦を作り、1回は成功、1回は失敗にする", "同じ番号の記録を重ねる", "集計する"],
#   "戻り値": [],
#   "期待": "a は1回成功・1回失敗。重複した番号は数えない"
# }
def test_summary_counts_seats_and_failures():
    first, second = build_matches([("a", "b", "c", "d")] * 2, league_seed=1, rules="mahjongsoul_dan")
    ok = MatchRecord(first, "ok", points=(40000, 30000, 20000, 10000), ranks=(1, 2, 3, 4))
    failed = MatchRecord(second, "failed", error="RuntimeError: x")
    summary = summarize([ok, failed, ok])
    assert summary["a"].games == 1
    assert summary["a"].failed == 1
    assert summary["a"].mean_rank == 1
    assert summary["a"].top_rate == 1.0
    assert summary["d"].last_rate == 1.0
    assert summary["a"].se_rank is None  # 2対戦未満は標準誤差を出さない
