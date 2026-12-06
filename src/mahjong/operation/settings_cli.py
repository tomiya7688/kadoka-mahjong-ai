"""操作の設定の入口。引数なしで設定の窓を開き、--show で現在の設定を表示する。

設定ファイルの既定の場所は、利用者のホームの下の .mahjong-ai/operation.json。--file で別の場所を指定できる。
窓は tkinter を使う（tkinter が無い環境では、--show を使う）。
"""

import argparse
import json
import sys
from pathlib import Path

from mahjong.operation.settings import OperationSettings, load_settings, settings_to_json_dict


# JSON-like comment
# {
#   "責務": { "default_settings_path": "設定ファイルの既定の場所（利用者のホームの下）を返す" },
#   "戻り値": { "path": "既定の設定ファイルの場所" }
# }
def default_settings_path() -> Path:
    return Path.home() / ".mahjong-ai" / "operation.json"


# JSON-like comment
# {
#   "責務": { "build_parser": "コマンドの引数を読む定義を作る" },
#   "戻り値": { "parser": "argparse の定義" }
# }
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mahjong-operation-settings", description="操作の設定を編集する。")
    parser.add_argument("--file", type=Path, default=None, help="設定ファイルの場所（既定は ~/.mahjong-ai/operation.json）")
    parser.add_argument("--show", action="store_true", help="窓を開かず、現在の設定を JSON で表示する")
    return parser


# JSON-like comment
# {
#   "責務": { "main": "引数に従って、設定を表示するか、設定の窓を開く" },
#   "引数": { "argv": "コマンドラインの引数（None なら実際の引数）" },
#   "戻り値": { "status": "正常なら0、設定ファイルが不正なら2" }
# }
def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    path = args.file if args.file is not None else default_settings_path()
    try:
        settings = load_settings(path) if path.exists() else OperationSettings()
    except (ValueError, OSError) as error:
        print(f"設定ファイルを読めません（{path}）: {error}", file=sys.stderr)
        return 2
    if args.show:
        print(json.dumps(settings_to_json_dict(settings), ensure_ascii=False, indent=2))
        return 0
    from mahjong.operation.settings_gui import run_settings_window

    run_settings_window(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
