import json

import pytest

from mahjong_app.league import MatchRecord, MatchSpec, rank_seats, summarize
from mahjong_app.league_cli import _format_table, _read_records, build_parser, main_league, record_from_json

FIXED_POINTS = (40000, 30000, 20000, 10000)


# JSON-like comment
# {
#   "責務": { "_fixed_play_factory": "台帳によらず、どの対戦も固定の点数を返す play を作る（半荘を回さないためのテスト用）" },
#   "引数": {},
#   "処理": ["対戦の入力を受け取らず、固定の点数を返す関数を作る"],
#   "戻り値": { "factory": "台帳を受け取り play を返す関数" }
# }
def _fixed_play_factory():
    def factory(registry):
        def play(match: MatchSpec):
            return FIXED_POINTS

        return play

    return factory


# JSON-like comment
# {
#   "責務": { "_run_cli": "テスト用に、main_league の下位の _dispatch を固定点数の play で呼ぶ" },
#   "処理": ["引数を解析し、固定点数の play 工場で実行する"],
#   "引数": { "argv": "league の後ろの引数の列" },
#   "戻り値": { "status": "終了コード" }
# }
def _run_cli(argv):
    from mahjong_app.league_cli import _dispatch

    args = build_parser().parse_args(argv)
    return _dispatch(args, _fixed_play_factory())


# JSON-like comment
# {
#   "責務": { "_register_all": "テスト用に、名前の列を台帳のファイルへ登録する" },
#   "処理": ["名前ごとに register の引数を組み、main_league で実行する"],
#   "引数": { "path": "台帳のファイル", "names": "登録する AI の名前の列" },
#   "戻り値": []
# }
def _register_all(path, names):
    for name in names:
        assert main_league(["register", "--registry", str(path), "--name", name, "--spec", f"{name}.py:decide", "--rules", "mahjongsoul_dan"]) == 0


# JSON-like comment
# {
#   "責務": { "test_register_writes_default_version_one": "register が版の既定の 1 で台帳に書き、版を指定すればその値になることを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ" },
#   "処理": ["版を指定せずに1件、--version 2 で1件登録する", "台帳を読み直して版を比べる"],
#   "戻り値": [],
#   "期待": "既定の版は1、指定した版は2"
# }
def test_register_writes_default_version_one(tmp_path):
    path = tmp_path / "registry.jsonl"
    assert main_league(["register", "--registry", str(path), "--name", "a", "--spec", "a.py:decide", "--rules", "mahjongsoul_dan"]) == 0
    assert main_league(["register", "--registry", str(path), "--name", "b", "--spec", "b.py:decide", "--rules", "mahjongsoul_dan", "--version", "2"]) == 0
    from mahjong_app.league import load_registry

    registry = load_registry(path)
    assert registry.entries["a"].version == 1
    assert registry.entries["b"].version == 2


# JSON-like comment
# {
#   "責務": { "test_register_rejects_duplicate_and_unknown_rules": "重複の登録と、知らないルールは終了コード 2 で、標準エラーに出ることを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ", "capsys": "標準エラーを読む pytest の器具" },
#   "処理": ["同じ名前を2回登録する", "知らないルールで登録する"],
#   "戻り値": [],
#   "期待": "どちらも終了コード 2、標準エラーにエラーの文"
# }
def test_register_rejects_duplicate_and_unknown_rules(tmp_path, capsys):
    path = tmp_path / "registry.jsonl"
    _register_all(path, ["a"])
    assert main_league(["register", "--registry", str(path), "--name", "a", "--spec", "a.py:decide", "--rules", "mahjongsoul_dan"]) == 2
    assert "エラー" in capsys.readouterr().err
    assert main_league(["register", "--registry", str(path), "--name", "b", "--spec", "b.py:decide", "--rules", "存在しない"]) == 2


# JSON-like comment
# {
#   "責務": { "test_run_roundrobin_records_and_summary_matches_summarize": "総当たりを固定点数で回し、表の値が summarize の結果と一致することを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ", "capsys": "標準出力を読む器具" },
#   "処理": [
#     "4人を登録し、総当たりを1回回す",
#     "記録のファイルを読み直して summarize する",
#     "summary コマンドの表の各行に、summarize の値が出ているかを見る"
#   ],
#   "戻り値": [],
#   "期待": "記録は24対戦。表の平均順位・1位率・平均点が summarize の値と同じ"
# }
def test_run_roundrobin_records_and_summary_matches_summarize(tmp_path, capsys):
    registry_path = tmp_path / "registry.jsonl"
    store = tmp_path / "store.jsonl"
    _register_all(registry_path, ["a", "b", "c", "d"])
    assert _run_cli(["run", "--registry", str(registry_path), "--store", str(store), "--mode", "roundrobin", "--rules", "mahjongsoul_dan"]) == 0
    assert "記録した対戦: 24 件" in capsys.readouterr().out
    assert len(store.read_text(encoding="utf-8").splitlines()) == 24

    expected = summarize(_read_records(store))
    assert main_league(["summary", "--store", str(store)]) == 0
    out = capsys.readouterr().out
    assert out.strip() == _format_table(expected)
    for name in "abcd":
        s = expected[name]
        line = next(line for line in out.splitlines() if line.startswith(name))
        assert f"{s.mean_rank:.2f}" in line
        assert f"{s.top_rate * 100:.1f}%" in line
        assert str(s.games) in line


# JSON-like comment
# {
#   "責務": { "test_rerun_does_not_add_records": "同じ対戦を2回目に回しても、記録が増えないことを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ" },
#   "処理": ["総当たりを回して記録する", "同じ命令をもう一度回し、記録の行数を比べる"],
#   "戻り値": [],
#   "期待": "2回目は対戦0件、行数は変わらない"
# }
def test_rerun_does_not_add_records(tmp_path, capsys):
    registry_path = tmp_path / "registry.jsonl"
    store = tmp_path / "store.jsonl"
    _register_all(registry_path, ["a", "b", "c", "d"])
    argv = ["run", "--registry", str(registry_path), "--store", str(store), "--mode", "roundrobin", "--rules", "mahjongsoul_dan"]
    assert _run_cli(argv) == 0
    first = store.read_text(encoding="utf-8")
    capsys.readouterr()
    assert _run_cli(argv) == 0
    assert "記録した対戦: 0 件" in capsys.readouterr().out
    assert store.read_text(encoding="utf-8") == first


# JSON-like comment
# {
#   "責務": { "test_rerun_same_combo_and_seed_records_zero": "同じ store に同じ --combo と同じ --seed で2回 run すると、2回目は記録が0件になることを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ", "capsys": "標準出力を読む器具" },
#   "処理": ["4人を登録し、specified の1組を --seed 0 で1回回す", "同じ命令をもう一度回し、出力の件数を見る"],
#   "戻り値": [],
#   "期待": "1回目は記録 1 件以上、2回目は「記録した対戦: 0 件」で行数は変わらない"
# }
def test_rerun_same_combo_and_seed_records_zero(tmp_path, capsys):
    registry_path = tmp_path / "registry.jsonl"
    store = tmp_path / "store.jsonl"
    _register_all(registry_path, ["a", "b", "c", "d"])
    argv = [
        "run", "--registry", str(registry_path), "--store", str(store),
        "--mode", "specified", "--combo", "a,b,c,d", "--games-per-combo", "3",
        "--seed", "0", "--rules", "mahjongsoul_dan",
    ]
    assert _run_cli(argv) == 0
    assert "記録した対戦: 3 件" in capsys.readouterr().out
    first = store.read_text(encoding="utf-8")
    assert _run_cli(argv) == 0
    assert "記録した対戦: 0 件" in capsys.readouterr().out
    assert store.read_text(encoding="utf-8") == first


# JSON-like comment
# {
#   "責務": { "test_run_specified_unknown_name_is_exit_2": "台帳にない名前を --combo に書いたら、終了コード 2 で標準エラーに出ることを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ", "capsys": "標準エラーを読む器具" },
#   "処理": ["3人を登録し、4人目に未登録の名前を書いて run する"],
#   "戻り値": [],
#   "期待": "終了コード 2、標準エラーに未登録の名前の文、記録は作られない"
# }
def test_run_specified_unknown_name_is_exit_2(tmp_path, capsys):
    registry_path = tmp_path / "registry.jsonl"
    store = tmp_path / "store.jsonl"
    _register_all(registry_path, ["a", "b", "c"])
    argv = ["run", "--registry", str(registry_path), "--store", str(store), "--mode", "specified", "--combo", "a,b,c,zzz", "--rules", "mahjongsoul_dan"]
    assert main_league(argv) == 2
    assert "未登録" in capsys.readouterr().err
    assert not store.exists()


# JSON-like comment
# {
#   "責務": { "test_run_rejects_bad_rules_and_seat_duplicates": "不正なルールと座席の重複を、終了コード 2 にすることを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ" },
#   "処理": [
#     "知らないルールで run する",
#     "同じ AI を2つ座らせる組（a,a,b,c）で run する"
#   ],
#   "戻り値": [],
#   "期待": "どちらも終了コード 2"
# }
def test_run_rejects_bad_rules_and_seat_duplicates(tmp_path):
    registry_path = tmp_path / "registry.jsonl"
    store = tmp_path / "store.jsonl"
    _register_all(registry_path, ["a", "b", "c", "d"])
    base = ["run", "--registry", str(registry_path), "--store", str(store), "--mode", "roundrobin"]
    assert main_league(base + ["--rules", "存在しない"]) == 2
    assert main_league(["run", "--registry", str(registry_path), "--store", str(store), "--mode", "specified", "--combo", "a,a,b,c", "--rules", "mahjongsoul_dan"]) == 2


# JSON-like comment
# {
#   "責務": { "test_summary_without_store_prints_empty_table": "記録のファイルが無くても、見出しだけの表を出して終了コード 0 になることを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ", "capsys": "標準出力を読む器具" },
#   "処理": ["存在しないファイルで summary する"],
#   "戻り値": [],
#   "期待": "終了コード 0、出力は見出しの1行だけ"
# }
def test_summary_without_store_prints_empty_table(tmp_path, capsys):
    assert main_league(["summary", "--store", str(tmp_path / "none.jsonl")]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1 and "平均順位" in lines[0]


# JSON-like comment
# {
#   "責務": { "test_record_from_json_round_trips": "MatchRecord の to_json を record_from_json で読み直すと、同じ記録になることを確かめる" },
#   "引数": {},
#   "処理": ["成功と失敗の記録を作り、to_json して record_from_json で読み直す"],
#   "戻り値": [],
#   "期待": "読み直した記録は元の記録と等しい"
# }
def test_record_from_json_round_trips():
    match = MatchSpec(index=3, seed=99, seats=("a", "b", "c", "d"), rules="mahjongsoul_dan")
    ok = MatchRecord(match, "ok", points=FIXED_POINTS, ranks=rank_seats(FIXED_POINTS), versions=(1, 1, 2, 1))
    failed = MatchRecord(match, "failed", error="TimeoutError: x", versions=(1, 1, 1, 1))
    for record in (ok, failed):
        assert record_from_json(json.loads(json.dumps(record.to_json()))) == record


# JSON-like comment
# {
#   "責務": { "test_read_records_skips_broken_lines": "書き込みの途中で切れた行を読み飛ばし、正しい行だけを返すことを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ" },
#   "処理": ["正しい1行と、切れた行を書く", "読み直す"],
#   "戻り値": [],
#   "期待": "読めた記録は1件"
# }
def test_read_records_skips_broken_lines(tmp_path):
    match = MatchSpec(index=0, seed=1, seats=("a", "b", "c", "d"), rules="mahjongsoul_dan")
    store = tmp_path / "store.jsonl"
    store.write_text(json.dumps(MatchRecord(match, "ok", points=FIXED_POINTS, ranks=rank_seats(FIXED_POINTS)).to_json()) + '\n{"index": 1,', encoding="utf-8")
    assert len(_read_records(store)) == 1


# JSON-like comment
# {
#   "責務": { "test_random_mode_records_requested_count": "random モードで指定の数の対戦が記録されることを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ", "capsys": "標準出力を読む器具" },
#   "処理": ["5人を登録し、random で3対戦を回す"],
#   "戻り値": [],
#   "期待": "記録は3件"
# }
def test_random_mode_records_requested_count(tmp_path, capsys):
    registry_path = tmp_path / "registry.jsonl"
    store = tmp_path / "store.jsonl"
    _register_all(registry_path, ["a", "b", "c", "d", "e"])
    assert _run_cli(["run", "--registry", str(registry_path), "--store", str(store), "--mode", "random", "--count", "3", "--rules", "mahjongsoul_dan"]) == 0
    assert "記録した対戦: 3 件" in capsys.readouterr().out


# JSON-like comment
# {
#   "責務": { "test_parser_rejects_unknown_mode": "run の --mode に知らない値を渡すと、解析の段階で終了コード 2 になることを確かめる" },
#   "引数": {},
#   "処理": ["--mode bogus で main_league を呼ぶ"],
#   "戻り値": [],
#   "期待": "終了コード 2"
# }
def test_parser_rejects_unknown_mode():
    assert main_league(["run", "--registry", "r", "--store", "s", "--mode", "bogus", "--rules", "mahjongsoul_dan"]) == 2


# JSON-like comment
# {
#   "責務": { "test_top_level_league_command_dispatches": "python -m mahjong_app league の経路で、summary が動くことを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ", "capsys": "標準出力を読む器具" },
#   "処理": ["__main__.main に league summary を渡す"],
#   "戻り値": [],
#   "期待": "終了コード 0、見出しの表が出る"
# }
def test_top_level_league_command_dispatches(tmp_path, capsys):
    from mahjong_app.__main__ import main

    assert main(["league", "summary", "--store", str(tmp_path / "none.jsonl")]) == 0
    assert "平均順位" in capsys.readouterr().out


# JSON-like comment
# {
#   "責務": { "test_top_level_league_help_exits_zero": "python -m mahjong_app league --help と league run --help が、終了コード 0 で操作一覧を表示することを確かめる" },
#   "引数": { "capsys": "標準出力を読む器具" },
#   "処理": ["__main__.main に league --help と league run --help を渡す", "標準出力に下位コマンドの名前があるかを見る"],
#   "戻り値": [],
#   "期待": "どちらも終了コード 0、league --help には register・run・summary が出る"
# }
def test_top_level_league_help_exits_zero(capsys):
    from mahjong_app.__main__ import main

    assert main(["league", "--help"]) == 0
    help_text = capsys.readouterr().out
    for name in ("register", "run", "summary"):
        assert name in help_text
    assert main(["league", "run", "--help"]) == 0
    assert "--start-index" in capsys.readouterr().out


# JSON-like comment
# {
#   "責務": { "test_summary_skips_truncated_utf8_line": "末尾が UTF-8 の文字の途中で切れた記録があっても、正常な記録を表示して終了コード 0 になることを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ", "capsys": "標準出力を読む器具" },
#   "処理": [
#     "正常な1件の記録の行を書く",
#     "日本語の文字の途中（3バイトの文字の先頭2バイト）で切れた行を末尾に書く",
#     "summary を実行する"
#   ],
#   "戻り値": [],
#   "期待": "終了コード 0、表に a の行が出て対戦数は 1"
# }
def test_summary_skips_truncated_utf8_line(tmp_path, capsys):
    match = MatchSpec(index=0, seed=1, seats=("a", "b", "c", "d"), rules="mahjongsoul_dan")
    ok_line = json.dumps(MatchRecord(match, "ok", points=FIXED_POINTS, ranks=rank_seats(FIXED_POINTS)).to_json(), ensure_ascii=False)
    store = tmp_path / "store.jsonl"
    # 「日」の UTF-8 は e6 97 a5 で、その先頭2バイトだけを書く（途中で切れた末尾）
    store.write_bytes(ok_line.encode("utf-8") + b'\n{"index": 1, "error": "\xe6\x97')
    assert main_league(["summary", "--store", str(store)]) == 0
    out = capsys.readouterr().out
    line = next(line for line in out.splitlines() if line.startswith("a"))
    assert line.split()[1] == "1"


# JSON-like comment
# {
#   "責務": { "test_run_with_other_seed_records_on_same_store": "同じ記録に --seed を変えて2回 run すると、2回目も記録が増えることを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ", "capsys": "標準出力を読む器具" },
#   "処理": ["総当たりを seed 0 で回す", "同じ店に seed 1 で回し、記録の件数と番号の重なりを見る"],
#   "戻り値": [],
#   "期待": "2回目は24件記録され、番号は重ならず全部で48件"
# }
def test_run_with_other_seed_records_on_same_store(tmp_path, capsys):
    registry_path = tmp_path / "registry.jsonl"
    store = tmp_path / "store.jsonl"
    _register_all(registry_path, ["a", "b", "c", "d"])
    base = ["run", "--registry", str(registry_path), "--store", str(store), "--mode", "roundrobin", "--rules", "mahjongsoul_dan"]
    assert _run_cli(base + ["--seed", "0"]) == 0
    capsys.readouterr()
    assert _run_cli(base + ["--seed", "1"]) == 0
    assert "記録した対戦: 24 件" in capsys.readouterr().out
    indexes = [record.match.index for record in _read_records(store)]
    assert len(indexes) == 48
    assert len(set(indexes)) == 48


# JSON-like comment
# {
#   "責務": { "test_rules_default_to_mahjongsoul_dan": "--rules を省略すると雀魂の段位戦（mahjongsoul_dan）になり、台帳と記録に残ることを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ" },
#   "処理": [
#     "register と run を --rules なしで実行する",
#     "台帳の rules と、記録の対戦のルールを調べる"
#   ],
#   "戻り値": [],
#   "期待": "解析結果も台帳も記録も mahjongsoul_dan"
# }
def test_rules_default_to_mahjongsoul_dan(tmp_path):
    registry_path = tmp_path / "registry.jsonl"
    store = tmp_path / "store.jsonl"
    for name in ["a", "b", "c", "d"]:
        assert main_league(["register", "--registry", str(registry_path), "--name", name, "--spec", f"{name}.py:decide"]) == 0
    rows = [json.loads(line) for line in registry_path.read_text(encoding="utf-8").splitlines()]
    assert {row["rules"] for row in rows} == {"mahjongsoul_dan"}
    argv = ["run", "--registry", str(registry_path), "--store", str(store), "--mode", "random", "--count", "1"]
    assert build_parser().parse_args(argv).rules == "mahjongsoul_dan"
    assert _run_cli(argv) == 0
    assert {record.match.rules for record in _read_records(store)} == {"mahjongsoul_dan"}


# JSON-like comment
# {
#   "責務": { "test_unknown_rules_raise_value_error": "明示した知らないルール名は、既定へ戻らず ValueError になることを確かめる" },
#   "引数": {},
#   "処理": ["build_matches に知らない名前を渡す"],
#   "戻り値": [],
#   "期待": "ValueError"
# }
def test_unknown_rules_raise_value_error():
    from mahjong_app.league import build_matches

    with pytest.raises(ValueError):
        build_matches([("a", "b", "c", "d")], league_seed=0, rules="存在しない")


# JSON-like comment
# {
#   "責務": { "test_rule_alias_counts_as_same_content": "mahjongsoul_dan（別名）で記録済みの対戦に、同値の正規名 jantama_ranked で同じシード・座席を指定すると、対応表で同じ内容と扱われ重複として回さないことを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ", "capsys": "標準出力を読む器具" },
#   "処理": [
#     "4人を登録し、specified の1組を --seed 0 で mahjongsoul_dan として1回回す",
#     "同じ座席・同じシードで、ルールだけ別名ではない正規名 jantama_ranked にして run する（対応表 _RULE_CANONICAL_NAMES で同じ内容になる）"
#   ],
#   "戻り値": [],
#   "期待": "2回目は「記録した対戦: 0 件」で、記録の内容は変わらない"
# }
def test_rule_alias_counts_as_same_content(tmp_path, capsys):
    registry_path = tmp_path / "registry.jsonl"
    store = tmp_path / "store.jsonl"
    _register_all(registry_path, ["a", "b", "c", "d"])
    base = [
        "run", "--registry", str(registry_path), "--store", str(store),
        "--mode", "specified", "--combo", "a,b,c,d", "--games-per-combo", "1", "--seed", "0",
    ]
    assert _run_cli(base + ["--rules", "mahjongsoul_dan"]) == 0
    assert "記録した対戦: 1 件" in capsys.readouterr().out
    first = store.read_text(encoding="utf-8")
    assert _run_cli(base + ["--rules", "jantama_ranked"]) == 0
    assert "記録した対戦: 0 件" in capsys.readouterr().out
    assert store.read_text(encoding="utf-8") == first
