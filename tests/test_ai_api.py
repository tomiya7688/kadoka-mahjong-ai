"""AIの読み込みと検査のテスト。

設計: docs/features/ai-interface.md、ADR-0013
"""

import pytest

from mahjong.ai_api import IllegalDecision, checked_decision, load_policy
from mahjong.reference import draw, start_round
from mahjong.state_view import build_view


def write_ai(tmp_path, body: str):
    # JSON-like comment
    # {
    #   "責務": { "write_ai": "テスト用の AI のファイルを作る" },
    #   "引数": { "tmp_path": "一時ディレクトリ", "body": "ファイルの中身（Python のコード）" },
    #   "戻り値": { "path": "作ったファイルのパス" }
    # }
    path = tmp_path / "my_ai.py"
    path.write_text(body, encoding="utf-8")
    return path


def test_load_policy_reads_named_function(tmp_path):
    path = write_ai(tmp_path, "def decide(view):\n    return {'type': 'pass'}\n")
    policy = load_policy(f"{path}:decide")
    view = build_view(draw(start_round(1))[0], 0)
    assert policy(view) == {"type": "pass"}


@pytest.mark.parametrize("spec", ["no_colon", ":decide", "x.py:"])
def test_load_policy_rejects_bad_spec(spec):
    with pytest.raises(ValueError):
        load_policy(spec)


def test_load_policy_rejects_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_policy(f"{tmp_path / 'none.py'}:decide")


def test_load_policy_rejects_missing_function(tmp_path):
    path = write_ai(tmp_path, "x = 1\n")
    with pytest.raises(ValueError):
        load_policy(f"{path}:decide")


def test_checked_decision_returns_legal_action():
    view = build_view(draw(start_round(4))[0], 0)
    legal = view.legal[0]
    assert checked_decision(lambda _view: dict(legal), view) == legal


def test_checked_decision_rejects_illegal_action():
    # 合法でない打牌（手牌にない種類）は拒否され、行動は返らない
    view = build_view(draw(start_round(4))[0], 0)
    missing = next(kind for kind in range(34) if view.own_hand[kind] == 0)
    with pytest.raises(IllegalDecision):
        checked_decision(lambda _view: {"type": "discard", "kind": missing, "riichi": False}, view)


def test_checked_decision_rejects_non_dict():
    view = build_view(draw(start_round(4))[0], 0)
    with pytest.raises(TypeError):
        checked_decision(lambda _view: "discard", view)


def test_ai_exception_is_not_hidden(tmp_path):
    # AI の中の例外は、そのまま伝える（既定の行動で続けない）
    view = build_view(draw(start_round(4))[0], 0)

    def broken(_view):
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        checked_decision(broken, view)
