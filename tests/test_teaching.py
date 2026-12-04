"""教示データの保存（teaching.py）のテスト。追加・読み出し・削除と、形式の検査を確かめる。"""

import pytest

from mahjong.teaching import MEMO_MAX, Label, add_label, delete_label, list_labels, validate_label


def test_add_then_list_round_trips(tmp_path):
    # 追加した教示は、読み出すと同じ値になる
    label = add_label(tmp_path, b"\x89PNG-fake", kind=4, memo="5m")
    labels = list_labels(tmp_path)
    assert labels == [label]
    assert (tmp_path / label.image).read_bytes() == b"\x89PNG-fake"


def test_delete_removes_the_index_row_and_the_image(tmp_path):
    # 削除すると、索引の行と画像ファイルが消える。無い番号は偽を返す
    label = add_label(tmp_path, b"img", kind=0)
    assert delete_label(tmp_path, label.id) is True
    assert list_labels(tmp_path) == []
    assert not (tmp_path / label.image).exists()
    assert delete_label(tmp_path, "no-such-id") is False


@pytest.mark.parametrize("kind", [-1, 34])
def test_kind_out_of_range_is_rejected(tmp_path, kind):
    # 牌の種類が範囲外なら保存しない
    with pytest.raises(ValueError):
        add_label(tmp_path, b"img", kind=kind)
    assert list_labels(tmp_path) == []


def test_long_memo_and_escaping_paths_are_rejected():
    # メモが長すぎる、保存フォルダの外を指すパスは拒否する
    with pytest.raises(ValueError):
        validate_label(Label(id="x", image="images/a.png", kind=0, recorded_at="t", memo="a" * (MEMO_MAX + 1)))
    with pytest.raises(ValueError):
        validate_label(Label(id="x", image="../secret.png", kind=0, recorded_at="t"))
