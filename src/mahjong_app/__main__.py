"""`python -m mahjong_app serve` で、MJAI の AI を標準入出力・TCP・HTTP で動かす。

例:
  python -m mahjong_app serve --stdio
  python -m mahjong_app serve --tcp 127.0.0.1:7777
  python -m mahjong_app serve --http 127.0.0.1:8080
"""

import argparse
import logging
import sys
from pathlib import Path

from mahjong.ai_api import load_policy
from mahjong_app.serve import make_http_server, make_tcp_server, serve_stdio


# JSON-like comment
# {
#   "責務": { "check_serve_ai": "serve の --ai の指定を、読み込みの前に検査する" },
#   "処理": ["指定が「exec:」で始まれば、標準エラーに説明を出して False を返す"],
#   "引数": { "ai": "--ai の値（None なら指定なし）" },
#   "戻り値": { "ok": "serve で使える指定なら True、exec: なら False" },
#   "副作用": "誤りのとき標準エラーへ書く",
#   "補足": ["serve は子プロセスを閉じる処理を持たないため、exec: はリーグだけで使う"]
# }
def check_serve_ai(ai) -> bool:
    if ai and ai.startswith("exec:"):
        print("エラー: serve の --ai では exec: を使えません（外部プロセスを閉じられないため）。exec: はリーグ専用です。", file=sys.stderr)
        return False
    return True


# JSON-like comment
# {
#   "責務": { "main": "コマンドラインの引数を読み、指定の経路で AI を動かす" },
#   "処理": ["serve の --ai が exec: なら終了コード 2 にする", "先頭が league なら、残りの引数をそのまま league_cli.main_league に渡す（--help も転送する）", "serve の下で --stdio、--tcp、--http のどれか1つを選ぶ", "指定の経路で待ち受けを始める"],
#   "引数": { "argv": "コマンドラインの引数（省略時は実際の引数）" },
#   "戻り値": { "status": "終了コード（0 は正常）" }
# }
def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="mahjong_app")
    sub = parser.add_subparsers(dest="command", required=True)
    botzone = sub.add_parser("botzone", help="Botzone の入出力で1手を答える（標準入力から読み、標準出力へ書く）")
    botzone.set_defaults(command="botzone")
    serve = sub.add_parser("serve", help="AI を外部に提供する")
    group = serve.add_mutually_exclusive_group(required=True)
    group.add_argument("--stdio", action="store_true", help="MJAI の標準入出力")
    group.add_argument("--tcp", metavar="HOST:PORT", help="MJAI の TCP（ループバックだけ）")
    group.add_argument("--http", metavar="HOST:PORT", help="HTTP の JSON API")
    serve.add_argument("--token-file", metavar="FILE", help="HTTP の認証トークンを書いたファイル（外部に開くとき必須）")
    serve.add_argument("--ai", metavar="PATH:FUNC", help="打牌の方針（関数は 手牌の枚数の列, 副露の数 を受け取り、打牌の種類を返す）")
    # 表示のためだけに登録する。実際の解析は main の先頭で league_cli へ渡す
    sub.add_parser("league", help="AI のリーグ（register・run・summary）", add_help=False)
    raw_args = sys.argv[1:] if argv is None else list(argv)
    if raw_args and raw_args[0] == "league":
        # --help を含む残りの引数を、そのまま league_cli の解析器へ渡す
        from mahjong_app.league_cli import main_league
        return main_league(raw_args[1:])
    args = parser.parse_args(argv)
    if args.command == "botzone":
        from mahjong_app.botzone import run_botzone
        print(run_botzone(sys.stdin.read()))
        return 0
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(asctime)s %(message)s")
    if not check_serve_ai(args.ai):
        return 2
    policy = load_policy(args.ai) if args.ai else None

    if args.stdio:
        serve_stdio(sys.stdin, sys.stdout, policy)
        return 0
    host, _, port_text = (args.tcp or args.http).rpartition(":")
    host = host or "127.0.0.1"
    if args.tcp:
        server = make_tcp_server(host, int(port_text), policy)
    else:
        token = Path(args.token_file).read_text(encoding="utf-8").strip() if args.token_file else None
        server = make_http_server(host, int(port_text), policy, token=token)
    print(f"listening on {server.server_address[0]}:{server.server_address[1]}", file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
