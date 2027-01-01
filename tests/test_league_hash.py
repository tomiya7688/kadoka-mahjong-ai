import pytest

from mahjong_app.league import AiEntry, Registry, load_registry, weights_hash

WEIGHTS = {"layer": [1.0, 2.0], "bias": 0.5, "name": "重み"}


# JSON-like comment
# {
#   "責務": { "_entry": "重みの hash を持つ AiEntry を作る" },
#   "処理": ["重みの hash を付けた AiEntry を返す"],
#   "引数": { "name": "AI の名前", "weights": "重み（辞書）" },
#   "戻り値": { "entry": "重みの hash を持つ AiEntry" }
# }
def _entry(name, weights):
    return AiEntry(name, 1, f"{name}.py:decide", "jantama_ranked", weights_hash(weights))


# JSON-like comment
# {
#   "責務": { "test_same_weights_give_same_hash": "同じ重みからは、同じ hash と ID になることを確かめる" },
#   "引数": {},
#   "処理": ["同じ内容の重みを2回 hash にする", "hash と ID を比べる"],
#   "戻り値": [],
#   "期待": "hash も ID も同じ"
# }
def test_same_weights_give_same_hash():
    first = weights_hash(WEIGHTS)
    second = weights_hash(dict(WEIGHTS))
    assert first == second
    assert _entry("a", WEIGHTS).ai_id == _entry("a", dict(WEIGHTS)).ai_id


# JSON-like comment
# {
#   "責務": { "test_key_order_does_not_change_hash": "キーの順序が違っても、hash が同じになることを確かめる（入れ子も含む）" },
#   "引数": {},
#   "処理": ["キーの順序を変えた重みを作る", "hash を比べる"],
#   "戻り値": [],
#   "期待": "hash が同じ"
# }
def test_key_order_does_not_change_hash():
    reordered = {"name": "重み", "bias": 0.5, "layer": [1.0, 2.0]}
    nested_a = {"x": {"p": 1, "q": 2}}
    nested_b = {"x": {"q": 2, "p": 1}}
    assert weights_hash(WEIGHTS) == weights_hash(reordered)
    assert weights_hash(nested_a) == weights_hash(nested_b)


# JSON-like comment
# {
#   "責務": { "test_changed_value_changes_hash": "値が違えば hash も違うことを確かめる" },
#   "引数": {},
#   "処理": ["1つの値だけ変えた重みを作る", "hash を比べる"],
#   "戻り値": [],
#   "期待": "hash が違い、長さは12文字"
# }
def test_changed_value_changes_hash():
    changed = {**WEIGHTS, "bias": 0.6}
    assert weights_hash(WEIGHTS) != weights_hash(changed)
    assert len(weights_hash(WEIGHTS)) == 12


# JSON-like comment
# {
#   "責務": { "test_same_name_different_weights_is_rejected": "同じ名前で中身の違う重みを登録すると、誤りにすることを確かめる" },
#   "引数": {},
#   "処理": ["重みAで登録する", "同じ名前で重みBを登録する"],
#   "戻り値": [],
#   "エラー": { "ValueError": "重みの内容が違うため拒否される" }
# }
def test_same_name_different_weights_is_rejected():
    registry = Registry()
    registry.add(_entry("a", WEIGHTS))
    with pytest.raises(ValueError):
        registry.add(_entry("a", {**WEIGHTS, "bias": 9.0}))
    assert registry.names() == ["a"]


# JSON-like comment
# {
#   "責務": { "test_same_name_same_weights_is_accepted": "同じ名前で同じ重みを登録しても成功し、台帳と追記が増えないことを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ" },
#   "処理": ["同じ重みで2回登録する（2回目は追記のあるパスを使う）", "台帳と追記の行数を数える"],
#   "戻り値": [],
#   "期待": "例外なし、台帳に1件、追記は1行"
# }
def test_same_name_same_weights_is_accepted(tmp_path):
    path = tmp_path / "registry.jsonl"
    registry = Registry()
    registry.add(_entry("a", WEIGHTS), store_path=path)
    registry.add(_entry("a", dict(WEIGHTS)), store_path=path)
    assert registry.names() == ["a"]
    assert len(path.read_text(encoding="utf-8").splitlines()) == 1


# JSON-like comment
# {
#   "責務": { "test_weights_hash_survives_reload": "台帳に書いた重みの hash が、読み直しても残り、違う重みは読み直しでも拒否されることを確かめる" },
#   "引数": { "tmp_path": "一時のフォルダ" },
#   "処理": ["重み付きの AI を台帳に書く", "読み直して ID を比べる", "違う重みで同名を登録する"],
#   "戻り値": [],
#   "エラー": { "ValueError": "読み直した台帳に対して、違う重みの同名は拒否される" }
# }
def test_weights_hash_survives_reload(tmp_path):
    path = tmp_path / "registry.jsonl"
    Registry().add(_entry("a", WEIGHTS), store_path=path)
    loaded = load_registry(path)
    assert loaded.entries["a"].ai_id == _entry("a", WEIGHTS).ai_id
    with pytest.raises(ValueError):
        loaded.add(_entry("a", {**WEIGHTS, "bias": 9.0}))


# JSON-like comment
# {
#   "責務": { "test_ai_without_weights_keeps_plain_id": "重みの無い AI は、ID が名前のままで、同名の再登録は従来どおり誤りになることを確かめる" },
#   "引数": {},
#   "処理": ["重みなしで登録する", "ID を見る", "同名を重みなしで登録する"],
#   "戻り値": [],
#   "エラー": { "ValueError": "従来どおり名前の重複として拒否される" }
# }
def test_ai_without_weights_keeps_plain_id():
    registry = Registry()
    registry.add(AiEntry("a", 1, "a.py:decide", "jantama_ranked"))
    assert registry.entries["a"].ai_id == "a"
    with pytest.raises(ValueError):
        registry.add(AiEntry("a", 2, "a.py:decide", "jantama_ranked"))
