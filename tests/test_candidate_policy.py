import json

import pytest

import mahjong_app.candidate_policy as candidate_policy
from mahjong_app.candidate_policy import load_candidate_policy


# JSON-like comment
# {
#   "責務": { "_write_file": "テスト用に、候補ファイルを作って、そのパスを返す" },
#   "処理": ["内容を JSON にして tmp_path の下に書く"],
#   "引数": { "tmp_path": "pytest の一時ディレクトリ", "content": "候補ファイルの中身（JSON にできる値）" },
#   "戻り値": { "path": "書いた候補ファイルのパス" }
# }
def _write_file(tmp_path, content):
    path = tmp_path / "candidates.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    return path


# JSON-like comment
# {
#   "責務": { "test_normal_uses_named_weights": "候補名の重みだけが make_policy に渡され、方策が返ることを確かめる" },
#   "引数": { "tmp_path": "pytest の一時ディレクトリ", "monkeypatch": "make_policy を差し替えて渡された重みを取るため" },
#   "処理": [
#     "2つの候補を持つファイルを作り、片方の名前で読む",
#     "make_policy に渡った重みが、その候補の重みと一致することを確かめる",
#     "返り値が呼び出せることを確かめる"
#   ],
#   "戻り値": {}
# }
def test_normal_uses_named_weights(tmp_path, monkeypatch):
    path = _write_file(
        tmp_path,
        {
            "gen000-c000": {"shanten": 1.0, "ukeire": 0.5},
            "gen000-c001": {"position": 2},
        },
    )
    received = {}

    def fake_make_policy(weights):
        received["weights"] = weights

        def policy(view):
            return {}

        return policy

    monkeypatch.setattr(candidate_policy, "make_policy", fake_make_policy)
    policy = load_candidate_policy(path, "gen000-c000")
    assert received["weights"] == {"shanten": 1.0, "ukeire": 0.5}
    assert callable(policy)


# JSON-like comment
# {
#   "責務": { "test_missing_name_raises": "候補ファイルに無い候補名は ValueError になることを確かめる" },
#   "引数": { "tmp_path": "pytest の一時ディレクトリ" },
#   "処理": ["ファイルにない名前で読み、ValueError を確かめる"],
#   "戻り値": {}
# }
def test_missing_name_raises(tmp_path):
    path = _write_file(tmp_path, {"gen000-c000": {"shanten": 1.0}})
    with pytest.raises(ValueError):
        load_candidate_policy(path, "gen999-c999")


# JSON-like comment
# {
#   "責務": { "test_non_finite_weight_raises": "有限でない重み（JSON の Infinity）は ValueError になることを確かめる" },
#   "引数": { "tmp_path": "pytest の一時ディレクトリ" },
#   "処理": ["Infinity を含むファイルを書き、読む時の ValueError を確かめる"],
#   "戻り値": {}
# }
def test_non_finite_weight_raises(tmp_path):
    path = tmp_path / "candidates.json"
    path.write_text('{"gen000-c000": {"shanten": Infinity}}', encoding="utf-8")
    with pytest.raises(ValueError):
        load_candidate_policy(path, "gen000-c000")


# JSON-like comment
# {
#   "責務": { "test_bool_weight_raises": "重みの bool は数として扱わず、ValueError になることを確かめる" },
#   "引数": { "tmp_path": "pytest の一時ディレクトリ" },
#   "処理": ["true の重みを持つファイルを読み、ValueError を確かめる"],
#   "戻り値": {}
# }
def test_bool_weight_raises(tmp_path):
    path = _write_file(tmp_path, {"gen000-c000": {"shanten": True}})
    with pytest.raises(ValueError):
        load_candidate_policy(path, "gen000-c000")


# JSON-like comment
# {
#   "責務": { "test_empty_weights_raises": "空の重みの候補は ValueError になることを確かめる" },
#   "引数": { "tmp_path": "pytest の一時ディレクトリ" },
#   "処理": ["重みが空の候補を持つファイルを読み、ValueError を確かめる"],
#   "戻り値": {}
# }
def test_empty_weights_raises(tmp_path):
    path = _write_file(tmp_path, {"gen000-c000": {}})
    with pytest.raises(ValueError):
        load_candidate_policy(path, "gen000-c000")


# JSON-like comment
# {
#   "責務": { "test_unknown_part_raises": "既定の部品に無い部品名は make_policy の ValueError になることを確かめる" },
#   "引数": { "tmp_path": "pytest の一時ディレクトリ" },
#   "処理": ["未知の部品名の重みを持つファイルを読み、ValueError を確かめる"],
#   "戻り値": {}
# }
def test_unknown_part_raises(tmp_path):
    path = _write_file(tmp_path, {"gen000-c000": {"no_such_part": 1.0}})
    with pytest.raises(ValueError):
        load_candidate_policy(path, "gen000-c000")
