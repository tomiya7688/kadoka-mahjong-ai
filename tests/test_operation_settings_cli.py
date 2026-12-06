"""設定の入口（settings_cli.py）のテスト。窓は開かず、--show と不正な設定の扱いを確かめる。"""

import json

from mahjong.operation.settings_cli import build_parser, default_settings_path, main


def test_default_path_is_under_the_home_folder():
    # JSON-like comment
    # {
    #   "責務": { "test": "既定の設定ファイルは、利用者のホームの下の .mahjong-ai/operation.json" }
    # }
    assert default_settings_path().parts[-2:] == (".mahjong-ai", "operation.json")


def test_show_prints_the_defaults_without_opening_a_window(tmp_path, capsys):
    # JSON-like comment
    # {
    #   "責務": { "test": "--show は窓を開かず、ファイルが無ければ既定値を JSON で表示する" }
    # }
    assert main(["--show", "--file", str(tmp_path / "none.json")]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data == {"emergency_hotkey": "Control_L+Alt_L+Escape", "confirm": True, "confirm_batch": 1}


def test_show_prints_the_values_from_the_file(tmp_path, capsys):
    # JSON-like comment
    # {
    #   "責務": { "test": "--show は設定ファイルの値を表示する" }
    # }
    path = tmp_path / "operation.json"
    path.write_text(json.dumps({"confirm": False, "confirm_batch": 4}), encoding="utf-8")
    assert main(["--show", "--file", str(path)]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["confirm"] is False and data["confirm_batch"] == 4


def test_invalid_file_is_reported_with_status_2(tmp_path, capsys):
    # JSON-like comment
    # {
    #   "責務": { "test": "不正な設定ファイルは、理由を標準エラーに出して、終了コード2で止まる" }
    # }
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"confirm_batch": 0}), encoding="utf-8")
    assert main(["--show", "--file", str(path)]) == 2
    assert "設定ファイルを読めません" in capsys.readouterr().err


def test_parser_accepts_the_documented_options(tmp_path):
    # JSON-like comment
    # {
    #   "責務": { "test": "文書にある引数（--file、--show）を受け付ける" }
    # }
    args = build_parser().parse_args(["--file", str(tmp_path / "x.json"), "--show"])
    assert args.show is True and args.file == tmp_path / "x.json"
