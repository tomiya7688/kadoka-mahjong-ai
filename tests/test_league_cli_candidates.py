import json

import pytest

from mahjong_app.league import load_registry
from mahjong_app.league_cli import _cmd_register_candidates, build_parser, main_league


# JSON-like comment
# {
#   "責務": { "_write_candidates": "テスト用に、候補ファイル（候補名 → 重みの JSON）を書く" },
#   "引数": { "path": "書き込む候補ファイル", "data": "書き込む JSON の値" },
#   "戻り値": [],
#   "副作用": { "候補ファイル": "data を JSON にして上書きする" }
# }
def _write_candidates(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


# JSON-like comment
# {
#   "責務": { "_register_candidates_argv": "テスト用に、register-candidates の引数の列を組む" },
#   "引数": {
#     "registry": "台帳のファイル",
#     "candidates": "候補ファイル"
#   },
#   "戻り値": { "argv": "main_league に渡す引数の列（雛形は candidates/{name}.py:decide）" }
# }
def _register_candidates_argv(registry, candidates):
    return [
        "register-candidates",
        "--registry",
        str(registry),
        "--candidates",
        str(candidates),
        "--spec-template",
        "candidates/{name}.py:decide",
        "--rules",
        "jantama_ranked",
    ]


# JSON-like comment
# {
#   "責務": { "test_register_candidates_adds_each_entry": "候補ごとに AiEntry が台帳に登録され、spec の雛形の {name} が候補名に置き換わることを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ" },
#   "処理": ["2件の候補を含む候補ファイルを作り、register-candidates を実行する", "台帳を読み直して名前、版、spec、ルールを比べる"],
#   "戻り値": [],
#   "期待": "終了コード 0、2件とも版 1、spec は candidates/<名前>.py:decide、ルールは jantama_ranked"
# }
def test_register_candidates_adds_each_entry(tmp_path):
    registry_path = tmp_path / "registry.jsonl"
    candidates_path = tmp_path / "candidates.json"
    _write_candidates(
        candidates_path,
        {"gen001-c002": {"alpha": 0.5, "beta": 0.25}, "gen001-c001": {"alpha": 1, "beta": 0}},
    )

    assert main_league(_register_candidates_argv(registry_path, candidates_path)) == 0

    registry = load_registry(registry_path)
    assert set(registry.entries) == {"gen001-c002", "gen001-c001"}
    for name in ("gen001-c002", "gen001-c001"):
        entry = registry.entries[name]
        assert entry.version == 1
        assert entry.rules == "jantama_ranked"
        assert entry.spec == f"candidates/{name}.py:decide"


# JSON-like comment
# {
#   "責務": { "test_register_candidates_rejects_duplicate_without_partial_write": "既に登録済みの名前があれば ValueError になり、同じ候補ファイルの他の候補も登録されないことを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ" },
#   "処理": [
#     "gen001-c001 を先に登録する",
#     "gen001-c001 と gen001-c002 を含む候補ファイルで _cmd_register_candidates を呼ぶ",
#     "台帳を読み直して名前の集合を見る"
#   ],
#   "戻り値": [],
#   "期待": "ValueError が出て、台帳は gen001-c001 だけのまま（gen001-c002 は追記されない）"
# }
def test_register_candidates_rejects_duplicate_without_partial_write(tmp_path):
    registry_path = tmp_path / "registry.jsonl"
    candidates_path = tmp_path / "candidates.json"
    assert main_league(["register", "--registry", str(registry_path), "--name", "gen001-c001", "--spec", "x.py:decide", "--rules", "jantama_ranked"]) == 0
    _write_candidates(candidates_path, {"gen001-c001": {"alpha": 0.5}, "gen001-c002": {"alpha": 0.25}})

    args = build_parser().parse_args(_register_candidates_argv(registry_path, candidates_path))
    with pytest.raises(ValueError, match="重複"):
        _cmd_register_candidates(args)

    assert set(load_registry(registry_path).entries) == {"gen001-c001"}
    # main_league では終了コード 2 になる
    assert main_league(_register_candidates_argv(registry_path, candidates_path)) == 2
    assert set(load_registry(registry_path).entries) == {"gen001-c001"}


# JSON-like comment
# {
#   "責務": { "test_register_candidates_rejects_invalid_format": "候補ファイルの形式が不正なら ValueError になり、終了コード 2 で、何も登録されないことを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ", "content": "候補ファイルに書く本文（JSON でないものを含む）" },
#   "処理": ["形式の誤りの候補ファイルごとに register-candidates を実行する", "台帳が作られず、終了コードが 2 になることを見る"],
#   "戻り値": [],
#   "期待": "どの誤りも終了コード 2、台帳に何も追記されない"
# }
@pytest.mark.parametrize(
    "content",
    [
        "[1, 2, 3]",
        '{"gen001-c001": {"alpha": "0.5"}}',
        '{"gen001-c001": {"alpha": true}}',
        '{"gen001-c001": {}}',
        '{"gen001-c001": 0.5}',
        '{"gen001-c001": {"alpha": NaN}}',
        "{ 壊れた JSON",
    ],
)
def test_register_candidates_rejects_invalid_format(tmp_path, content):
    registry_path = tmp_path / "registry.jsonl"
    candidates_path = tmp_path / "candidates.json"
    candidates_path.write_text(content, encoding="utf-8")

    args = build_parser().parse_args(_register_candidates_argv(registry_path, candidates_path))
    with pytest.raises(ValueError):
        _cmd_register_candidates(args)

    assert not registry_path.exists()
    assert main_league(_register_candidates_argv(registry_path, candidates_path)) == 2
    assert not registry_path.exists()
