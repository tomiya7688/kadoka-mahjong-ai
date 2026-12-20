"""重み付きの AI（weighted_ai）のテスト。

サブプロセスで `python3 -m mahjong.weighted_ai` を起動し、返る行動が合法手の中にあることを確かめる。
設計: docs/features/ai-weighting.md
"""

import dataclasses
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from mahjong import weighted_ai
from mahjong.reference import draw, start_round
from mahjong.state_view import build_view
from mahjong.weighted_ai import make_weighted_policy, read_weights, serve, write_weights

# テストで起動する src の場所（mahjong パッケージのある場所）
SRC_DIR = Path(__file__).resolve().parents[1] / "src"


def _view_line(seat: int) -> str:
    # JSON-like comment
    # {
    #   "責務": { "_view_line": "テスト用の状態ビューを、1行の JSON（StateView.to_dict()）にする" },
    #   "引数": { "seat": "自分の座席（0〜3）" },
    #   "戻り値": { "line": "改行つきの1行の JSON" }
    # }
    view = build_view(draw(start_round(4))[0], seat)
    return json.dumps(view.to_dict(), ensure_ascii=False, separators=(",", ":")) + "\n"


def _run_weighted_ai(
    weights_path: Path, stdin_text: str
) -> subprocess.CompletedProcess:
    # JSON-like comment
    # {
    #   "責務": { "_run_weighted_ai": "weighted_ai をサブプロセスで起動し、標準入力を渡して結果を得る" },
    #   "引数": { "weights_path": "重みファイルのパス", "stdin_text": "標準入力へ渡す文字列（改行つきの JSON 行）" },
    #   "戻り値": { "result": "終了コード、標準出力、標準エラーを持つ subprocess.CompletedProcess" },
    #   "副作用": "サブプロセスを起動する"
    # }
    env = {
        **os.environ,
        "PYTHONPATH": f"{SRC_DIR}{os.pathsep}{os.environ.get('PYTHONPATH', '')}",
    }
    return subprocess.run(
        [sys.executable, "-m", "mahjong.weighted_ai", "--weights", str(weights_path)],
        input=stdin_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        env=env,
    )


def test_weighted_ai_subprocess_returns_legal_actions(tmp_path):
    # 既定の部品と拡張の部品を混ぜた重みで、4家それぞれの判断が合法手になることを確かめる
    # 合法手が無い家（手番でない家）は見送りになる
    weights_path = tmp_path / "weights.json"
    write_weights(str(weights_path), {"shanten": 1.0, "ukeire": 0.5, "material": 0.25})
    views = [build_view(draw(start_round(4))[0], seat) for seat in range(4)]
    stdin_text = "".join(_view_line(seat) for seat in range(4))
    result = _run_weighted_ai(weights_path, stdin_text)
    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    assert len(lines) == 4
    checked_legal = 0
    for view, line in zip(views, lines):
        action = json.loads(line)
        legal = json.loads(json.dumps([dict(item) for item in view.legal]))
        if legal:
            assert action in legal
            checked_legal += 1
        else:
            assert action == {"type": "pass"}
    # 手番の家が少なくとも1つあり、合法手の検査が行われたことを確かめる
    assert checked_legal >= 1


def test_weighted_ai_eof_ends_without_output(tmp_path):
    # 入力が空（EOF のみ）なら、何も書かずに正常終了する
    weights_path = tmp_path / "weights.json"
    write_weights(str(weights_path), {"shanten": 1.0})
    result = _run_weighted_ai(weights_path, "")
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""


def test_serve_returns_pass_when_no_legal_action():
    # 合法手が無い場合は見送りを返す（sample_ai.py と同じ扱い）
    policy = make_weighted_policy({"shanten": 1.0})
    view = build_view(draw(start_round(4))[0], 0)
    empty = dataclasses.replace(view, legal=())
    out = io.StringIO()
    serve(policy, io.StringIO(json.dumps(empty.to_dict()) + "\n"), out)
    assert json.loads(out.getvalue()) == {"type": "pass"}


def test_write_and_read_weights_roundtrip(tmp_path):
    # 書いた重みを読み直すと、同じ部品名と値（float）になる
    path = tmp_path / "weights.json"
    weights = {"shanten": 2, "safety": 0.5}
    write_weights(str(path), weights)
    assert read_weights(str(path)) == {"shanten": 2.0, "safety": 0.5}


def test_write_weights_rejects_invalid_values(tmp_path):
    # 検査に通らない重みは書かず、ファイルも作らない
    path = tmp_path / "weights.json"
    with pytest.raises(ValueError):
        write_weights(str(path), {"shanten": -1.0})
    assert not path.exists()


@pytest.mark.parametrize("weights", [{}, {"shanten": 0.0}, {"shanten": 0, "safety": 0.0}])
def test_write_weights_rejects_empty_or_all_zero(tmp_path, weights):
    # 空や全部 0 の重みは read_weights と同じく拒否し、ファイルも作らない
    path = tmp_path / "weights.json"
    with pytest.raises(ValueError):
        write_weights(str(path), weights)
    assert not path.exists()


def test_write_weights_rejects_huge_integer(tmp_path):
    # float にできない巨大な整数は、OverflowError ではなく ValueError にし、ファイルも作らない
    path = tmp_path / "weights.json"
    with pytest.raises(ValueError):
        write_weights(str(path), {"shanten": 10**309})
    assert not path.exists()


def test_write_weights_keeps_old_file_when_replace_fails(tmp_path, monkeypatch):
    # 一時ファイルの置き換えが失敗しても、既存の内容は残り、一時ファイルも残らない
    path = tmp_path / "weights.json"
    write_weights(str(path), {"shanten": 1.0})
    old_text = path.read_text(encoding="utf-8")

    def broken_replace(src, dst):
        raise OSError("置き換えに失敗（テスト用）")

    monkeypatch.setattr(weighted_ai.os, "replace", broken_replace)
    with pytest.raises(OSError):
        write_weights(str(path), {"safety": 0.5})
    assert path.read_text(encoding="utf-8") == old_text
    assert sorted(item.name for item in tmp_path.iterdir()) == ["weights.json"]


@pytest.mark.parametrize(
    "body",
    [
        '{"format": 2, "weights": {"shanten": 1.0}}',
        '{"weights": {"shanten": 1.0}}',
        '{"format": true, "weights": {"shanten": 1.0}}',
        '{"format": 1, "weights": {"no_such_part": 1.0}}',
        '{"format": 1, "weights": {"shanten": "1.0"}}',
        '{"format": 1, "weights": {"shanten": true}}',
        '{"format": 1, "weights": {"shanten": -0.5}}',
        '{"format": 1, "weights": {"shanten": NaN}}',
        '{"format": 1, "weights": {"shanten": Infinity}}',
        '{"format": 1, "weights": {"shanten": ' + "1" + "0" * 309 + "}}",
        '{"format": 1, "weights": {}}',
        '{"format": 1, "weights": {"shanten": 0}}',
        '{"format": 1, "weights": []}',
        '["not", "a", "dict"]',
    ],
)
def test_read_weights_rejects_invalid_file(tmp_path, body):
    # 形式・部品名・重みの値が不正なら、日本語の ValueError にする
    path = tmp_path / "weights.json"
    path.write_text(body, encoding="utf-8")
    with pytest.raises(ValueError):
        read_weights(str(path))


def test_weighted_ai_subprocess_exits_nonzero_for_invalid_weights(tmp_path):
    # 不正な重みファイルで起動すると、終了コードが 0 でなく、標準エラーに ValueError が出る
    path = tmp_path / "weights.json"
    path.write_text('{"format": 1, "weights": {"no_such_part": 1.0}}', encoding="utf-8")
    result = _run_weighted_ai(path, "")
    assert result.returncode != 0
    assert "ValueError" in result.stderr
