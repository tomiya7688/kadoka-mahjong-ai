"""AI のリーグを CLI で扱う（register・run・summary）。

`python -m mahjong_app league` の下に置く。対戦の中身（半荘）は make_play に任せ、
ここは引数の解析、台帳と記録のファイルの読み書き、表の表示、入力の誤りの終了コード（2）だけを担う。
設計: docs/features/ai-league.md の「CLI」「再現」
"""

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path

from mahjong_app.league import (
    AiEntry,
    MatchRecord,
    MatchSpec,
    Registry,
    Summary,
    build_matches,
    load_registry,
    run_league,
    schedule_random,
    schedule_round_robin,
    schedule_specified,
    summarize,
)
from mahjong_app.league_play import make_play


# JSON-like comment
# {
#   "責務": { "record_from_json": "記録の JSON Lines の1行（MatchRecord.to_json の形）から MatchRecord を作る" },
#   "処理": [
#     "対戦の入力（番号・シード・座席・ルール）を MatchSpec にする",
#     "結果（状態・点数・順位・失敗の理由・版）を MatchRecord に入れる",
#     "リストは元のタプルに直す（無いものは None のまま）"
#   ],
#   "引数": { "row": "JSON を読んだ辞書（to_json の形）" },
#   "戻り値": { "record": "集計に使える MatchRecord" },
#   "エラー": { "KeyError": "必要なキーが無い", "TypeError": "値の型が違う" }
# }
def record_from_json(row: dict) -> MatchRecord:
    match = MatchSpec(
        index=int(row["index"]),
        seed=int(row["seed"]),
        seats=tuple(row["seats"]),
        rules=row["rules"],
    )

    def as_tuple(value):
        # 無い値（None）は None のまま返す
        return tuple(value) if value is not None else None

    return MatchRecord(
        match=match,
        status=row["status"],
        points=as_tuple(row.get("points")),
        ranks=as_tuple(row.get("ranks")),
        error=row.get("error"),
        versions=as_tuple(row.get("versions")),
    )


# JSON-like comment
# {
#   "責務": { "_read_records": "記録のファイルを読み、集計に使える MatchRecord の列にする" },
#   "処理": [
#     "ファイルが無ければ空の列を返す",
#     "各行を JSON として読み、record_from_json で MatchRecord にする",
#     "読めない行は飛ばす（リーグの再実行と同じ扱い）"
#   ],
#   "引数": { "store": "記録の JSON Lines のパス" },
#   "戻り値": { "records": "読み直した対戦の記録の列（ファイルの順）" }
# }
def _read_records(store: Path) -> list[MatchRecord]:
    if not store.exists():
        return []
    records: list[MatchRecord] = []
    for line in store.read_text(encoding="utf-8").splitlines():
        try:
            records.append(record_from_json(json.loads(line)))
        except (ValueError, KeyError, TypeError):
            continue  # 書き込みの途中で切れた行などは読み飛ばす
    return records


# JSON-like comment
# {
#   "責務": { "_format_table": "AI ごとの集計を、表の文字列にする" },
#   "処理": [
#     "見出し（名前、対戦数、平均順位、1位率、平均点）を書く",
#     "名前の順に、1行ずつ値を書く（対戦が無い値は - にする）"
#   ],
#   "引数": { "summary": "AI の名前から Summary への辞書" },
#   "戻り値": { "table": "改行で区切った表の文字列" }
# }
def _format_table(summary: dict[str, Summary]) -> str:
    lines = [f"{'名前':<16}{'対戦数':>8}{'平均順位':>10}{'1位率':>9}{'平均点':>10}"]
    for name in sorted(summary):
        s = summary[name]
        mean_rank = f"{s.mean_rank:.2f}" if s.mean_rank is not None else "-"
        top_rate = f"{s.top_rate * 100:.1f}%" if s.top_rate is not None else "-"
        mean_points = f"{s.mean_points:.0f}" if s.mean_points is not None else "-"
        lines.append(f"{name:<16}{s.games:>8}{mean_rank:>10}{top_rate:>9}{mean_points:>10}")
    return "\n".join(lines)


# JSON-like comment
# {
#   "責務": { "_parse_combos": "--combo の値（A,B,C,D の形）を、名前の4つ組の列にする" },
#   "処理": ["各値をコンマで分け、前後の空白を取る", "空の名前は含めたまま、組の列にする（検査は schedule_specified が行う）"],
#   "引数": { "values": "--combo の値の列" },
#   "戻り値": { "combos": "名前の組の列" }
# }
def _parse_combos(values: list[str]) -> list[tuple[str, ...]]:
    return [tuple(part.strip() for part in value.split(",")) for value in values]


# JSON-like comment
# {
#   "責務": { "_cmd_register": "AI を1件台帳に登録し、台帳のファイルに追記する" },
#   "処理": [
#     "台帳を読み、AiEntry を作って Registry.add で登録する（追記も Registry.add が行う）"
#   ],
#   "引数": { "args": "register の引数（registry, name, spec, rules, version）" },
#   "戻り値": { "status": "終了コード（0 は正常）" },
#   "エラー": { "ValueError": "名前の重複、空の名前、知らないルール（呼び出し元が終了コード 2 にする）" },
#   "副作用": { "台帳ファイル": "1行追記する" }
# }
def _cmd_register(args: argparse.Namespace) -> int:
    path = Path(args.registry)
    registry = load_registry(path)
    registry.add(AiEntry(args.name, args.version, args.spec, args.rules), store_path=path)
    return 0


# JSON-like comment
# {
#   "責務": { "_cmd_run": "台帳の AI で対戦を組み、回して記録する" },
#   "処理": [
#     "台帳を読み、mode に応じて座席の列を作る（roundrobin・random・specified）",
#     "build_matches で番号とシードを付け、版の対応を作る",
#     "run_league に store を渡して回す（記録の追記は run_league が行うので、ここでは追記しない）",
#     "記録した対戦数を1行で表示する"
#   ],
#   "引数": {
#     "args": "run の引数",
#     "play_factory": "台帳から対戦の関数を作る関数（既定は make_play。テストでは固定点数の関数に差し替える）"
#   },
#   "戻り値": { "status": "終了コード（0 は正常）" },
#   "エラー": { "ValueError": "台帳にない名前、知らないルール、座席の重複、--combo の無い specified（呼び出し元が終了コード 2 にする）" },
#   "副作用": { "記録ファイル": "新しい対戦の結果を追記する（既に記録済みの番号は回さない）" }
# }
def _cmd_run(args: argparse.Namespace, play_factory: Callable[[Registry], Callable]) -> int:
    store = Path(args.store)
    registry = load_registry(Path(args.registry))
    if args.mode == "roundrobin":
        groups = schedule_round_robin(registry)
    elif args.mode == "random":
        groups = schedule_random(registry, args.count, args.seed)
    else:
        if not args.combo:
            raise ValueError("specified には --combo が1つ以上必要です")
        groups = schedule_specified(registry, _parse_combos(args.combo), args.games_per_combo)
    matches = build_matches(groups, league_seed=args.seed, rules=args.rules)
    versions = {name: entry.version for name, entry in registry.entries.items()}
    records = run_league(
        matches,
        play_factory(registry),
        store_path=store,
        timeout_seconds=args.timeout,
        versions=versions,
    )
    print(f"記録した対戦: {len(records)} 件")
    return 0


# JSON-like comment
# {
#   "責務": { "_cmd_summary": "記録のファイルから AI ごとの成績を集計し、表で表示する" },
#   "処理": [
#     "記録を読み直して MatchRecord の列にする（無ければ空）",
#     "summarize で集計し、表の文字列にして標準出力に書く"
#   ],
#   "引数": { "args": "summary の引数（store）" },
#   "戻り値": { "status": "終了コード（0 は正常）" }
# }
def _cmd_summary(args: argparse.Namespace) -> int:
    records = _read_records(Path(args.store))
    print(_format_table(summarize(records)))
    return 0


# JSON-like comment
# {
#   "責務": { "build_parser": "league サブコマンドの引数の解析器（register・run・summary）を作る" },
#   "処理": [
#     "register、run、summary の下位コマンドを登録する",
#     "run の --mode は roundrobin・random・specified に限る"
#   ],
#   "引数": {},
#   "戻り値": { "parser": "引数の解析器" }
# }
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mahjong_app league", description="AI のリーグ（登録・対戦・集計）")
    sub = parser.add_subparsers(dest="action", required=True)

    register = sub.add_parser("register", help="AI を台帳に登録する")
    register.add_argument("--registry", metavar="FILE", required=True, help="台帳の JSON Lines")
    register.add_argument("--name", required=True, help="リーグ内で一意な名前")
    register.add_argument("--spec", required=True, help="読み込みの指定（ファイルのパス:関数名）")
    register.add_argument("--rules", required=True, help="ルールのプリセット名")
    register.add_argument("--version", type=int, default=1, help="版の番号（既定は 1）")

    run = sub.add_parser("run", help="対戦を回して記録する")
    run.add_argument("--registry", metavar="FILE", required=True, help="台帳の JSON Lines")
    run.add_argument("--store", metavar="FILE", required=True, help="記録の JSON Lines（追記する）")
    run.add_argument("--mode", choices=["roundrobin", "random", "specified"], required=True)
    run.add_argument("--seed", type=int, default=0, help="リーグのシード")
    run.add_argument("--rules", required=True, help="ルールのプリセット名")
    run.add_argument("--count", type=int, default=10, help="random の対戦の数")
    run.add_argument("--games-per-combo", type=int, default=1, help="specified の組ごとの対戦の数")
    run.add_argument("--combo", action="append", metavar="A,B,C,D", help="specified の4人の組（複数回指定可）")
    run.add_argument("--timeout", type=float, default=None, help="1対戦の制限時間の秒（省略で無制限）")

    summary = sub.add_parser("summary", help="記録から成績を表示する")
    summary.add_argument("--store", metavar="FILE", required=True, help="記録の JSON Lines")
    return parser


# JSON-like comment
# {
#   "責務": { "_dispatch": "解析した引数の操作（register・run・summary）を実行する" },
#   "処理": ["action に応じて _cmd_* を呼ぶ"],
#   "引数": {
#     "args": "解析済みの引数",
#     "play_factory": "台帳から対戦の関数を作る関数（run だけで使う）"
#   },
#   "戻り値": { "status": "終了コード" }
# }
def _dispatch(args: argparse.Namespace, play_factory: Callable[[Registry], Callable]) -> int:
    if args.action == "register":
        return _cmd_register(args)
    if args.action == "run":
        return _cmd_run(args, play_factory)
    return _cmd_summary(args)


# JSON-like comment
# {
#   "責務": { "main_league": "league サブコマンドの引数を解析し、操作を実行する。入力の誤りは終了コード 2 にする" },
#   "処理": [
#     "引数を解析する（解析の誤りと --help は argparse の終了コードをそのまま返す）",
#     "_dispatch を make_play で呼ぶ",
#     "ValueError は標準エラーにメッセージを出し、終了コード 2 にする"
#   ],
#   "引数": { "argv": "league の後ろの引数の列（例: [\"run\", \"--registry\", \"r.jsonl\", ...]）" },
#   "戻り値": { "status": "終了コード（0 は正常、2 は入力の誤り）" },
#   "エラー": { "ValueError": "台帳にない名前、不正なルール、座席の重複などは終了コード 2 として返す" }
# }
def main_league(argv: list[str]) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exit_request:  # argparse は誤りと --help で終わるため、その終了コードを返す
        return int(exit_request.code or 0)
    try:
        return _dispatch(args, make_play)
    except ValueError as error:
        print(f"エラー: {error}", file=sys.stderr)
        return 2
