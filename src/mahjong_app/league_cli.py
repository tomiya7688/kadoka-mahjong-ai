"""AI のリーグを CLI で扱う（register・run・summary）。

`python -m mahjong_app league` の下に置く。対戦の中身（半荘）は make_play に任せ、
ここは引数の解析、台帳と記録のファイルの読み書き、表の表示、入力の誤りの終了コード（2）だけを担う。
設計: docs/features/ai-league.md の「CLI」「再現」
"""

import argparse
import json
import math
import sys
from collections.abc import Callable
from pathlib import Path

from mahjong.rule_presets import DEFAULT_PRESET as LEAGUE_DEFAULT_RULES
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
#     "ファイルをバイト列で読み、行ごとに UTF-8 にデコードして JSON として読む",
#     "record_from_json で MatchRecord にする",
#     "読めない行（UTF-8 の途中で切れた行を含む）は飛ばす（リーグの再実行と同じ扱い）"
#   ],
#   "引数": { "store": "記録の JSON Lines のパス" },
#   "戻り値": { "records": "読み直した対戦の記録の列（ファイルの順）" }
# }
def _read_records(store: Path) -> list[MatchRecord]:
    if not store.exists():
        return []
    records: list[MatchRecord] = []
    # 全体を一度にデコードすると、末尾の途中で切れた文字で全体が失敗するため、行ごとに扱う
    for raw_line in store.read_bytes().splitlines():
        try:
            line = raw_line.decode("utf-8")
            records.append(record_from_json(json.loads(line)))
        except (UnicodeDecodeError, ValueError, KeyError, TypeError):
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
#   "責務": { "_read_candidate_file": "候補ファイル（候補名 → 部品の重み の JSON）を読み、形式を検査して辞書にする" },
#   "処理": [
#     "ファイルを UTF-8 の JSON として読む（読めない・JSON の誤りは ValueError にまとめる）",
#     "トップレベルは候補名から重みの辞書への対応（JSON オブジェクト）であることを確かめる",
#     "候補名は空でない文字列、各候補の重みは空でない辞書で、値は有限の数（bool を除く int と float）であることを確かめる"
#   ],
#   "引数": { "path": "候補ファイルのパス" },
#   "戻り値": { "candidates": "候補名から部品の重みの辞書への対応" },
#   "エラー": { "ValueError": "読めない、JSON の誤り、形式の誤り（オブジェクトでない、名前が空、重みが数でない、重みが空）" },
#   "補足": ["JSON の NaN や無限大は有限の数ではないため拒否する"]
# }
def _read_candidate_file(path: Path) -> dict[str, dict[str, float]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:  # UnicodeDecodeError と JSONDecodeError は ValueError の子
        raise ValueError(f"候補ファイルを読めません: {path}: {error}") from error
    if not isinstance(data, dict):
        raise ValueError("候補ファイルは 候補名 → 重みの辞書 の JSON オブジェクトにしてください")
    candidates: dict[str, dict[str, float]] = {}
    for name, weights in data.items():
        if not name:
            raise ValueError("候補名が空です")
        if not isinstance(weights, dict) or not weights:
            raise ValueError(f"候補 {name!r} の重みは空でない辞書にしてください")
        for part, value in weights.items():
            # bool は int の部分型なので、先に拒否する
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"候補 {name!r} の部品 {part!r} の重みは有限の数にしてください: {value!r}")
        candidates[name] = dict(weights)
    return candidates


# JSON-like comment
# {
#   "責務": { "_cmd_register_candidates": "候補ファイルの候補を、候補ごとの AI として台帳にまとめて登録する" },
#   "処理": [
#     "台帳を読み、_read_candidate_file で候補の辞書を作る",
#     "候補名のどれかが既に台帳にあれば、何も登録せずに ValueError にする（途中まで登録しない）",
#     "候補ごとに、読み込みの指定の雛形の {name} を候補名に置き換えて AiEntry を作り、Registry.add で登録する"
#   ],
#   "引数": { "args": "register-candidates の引数（registry, candidates, spec_template, rules, version）" },
#   "戻り値": { "status": "終了コード（0 は正常）" },
#   "エラー": { "ValueError": "候補ファイルの形式の誤り、名前の重複、知らないルール（呼び出し元が終了コード 2 にする）" },
#   "副作用": { "台帳ファイル": "候補の数だけ追記する（エラーのときは追記しない）" }
# }
def _cmd_register_candidates(args: argparse.Namespace) -> int:
    path = Path(args.registry)
    registry = load_registry(path)
    candidates = _read_candidate_file(Path(args.candidates))
    # 1件でも重複があれば、1件も登録せずに失敗する
    duplicated = [name for name in candidates if name in registry.entries]
    if duplicated:
        raise ValueError(f"AI の名前が重複しています: {duplicated!r}")
    for name in candidates:
        spec = args.spec_template.replace("{name}", name)
        registry.add(AiEntry(name, args.version, spec, args.rules), store_path=path)
    return 0


# JSON-like comment
# {
#   "責務": { "_next_start_index": "記録の中で使われていない、次の対戦の番号を決める" },
#   "処理": [
#     "記録を読み直し、対戦の番号の最大値 + 1 を返す",
#     "記録が無ければ 0 を返す"
#   ],
#   "引数": { "store": "記録の JSON Lines のパス" },
#   "戻り値": { "start": "新しい対戦の最初の番号" },
#   "補足": ["別のシードで同じ記録に追記しても、番号が重ならないようにするため"]
# }
def _next_start_index(store: Path) -> int:
    records = _read_records(store)
    if not records:
        return 0
    return max(record.match.index for record in records) + 1


# JSON-like comment
# {
#   "責務": { "_RULE_CANONICAL_NAMES": "同値のルールの別名を、重複判定で使う正規名へ対応させる明示の表" },
#   "処理": ["別名（キー）から正規名（値）を引く。PRESETS の値の一致では求めない"],
#   "補足": [
#     "mahjongsoul_dan は jantama_ranked と同値（src/mahjong/rules.py の PRESETS）",
#     "新しい別名を増やすときは、この表に1行足す"
#   ]
# }
_RULE_CANONICAL_NAMES: dict[str, str] = {"mahjongsoul_dan": "jantama_ranked"}


# JSON-like comment
# {
#   "責務": { "_canonical_rules": "ルール名を、重複判定で使う正規名にする" },
#   "処理": ["_RULE_CANONICAL_NAMES に別名があれば正規名を返し、無ければ名前をそのまま返す"],
#   "引数": { "name": "ルールのプリセット名" },
#   "戻り値": { "canonical": "正規名（対応表に無ければ name そのもの）" }
# }
def _canonical_rules(name: str) -> str:
    return _RULE_CANONICAL_NAMES.get(name, name)


# JSON-like comment
# {
#   "責務": { "_content_key": "対戦の内容（シード・座席の組・ルール）を、重複判定用のキーにする" },
#   "処理": ["シード、座席の名前の列、正規名にしたルールの組を返す"],
#   "引数": { "match": "対戦の入力（MatchSpec）" },
#   "戻り値": { "key": "(seed, seats, 正規名のrules) の組" },
#   "補足": [
#     "番号は含めない。番号が変わっても同じ内容なら同じキーになるようにするため",
#     "ルールは _canonical_rules で正規名にする。同値の別名（mahjongsoul_dan など）を同じ内容と判定するため"
#   ]
# }
def _content_key(match: MatchSpec) -> tuple:
    return (match.seed, match.seats, _canonical_rules(match.rules))


# JSON-like comment
# {
#   "責務": { "_recorded_contents": "記録済みの対戦の内容のキーを集め、同じ内容の再実行を見分けられるようにする" },
#   "処理": [
#     "_read_records で記録を読み直す（壊れた行は読み飛ばされる）",
#     "各記録の対戦の内容を _content_key のキーにして集合にする"
#   ],
#   "引数": { "store": "記録の JSON Lines のパス" },
#   "戻り値": { "contents": "記録済みの対戦の内容のキーの集合" },
#   "補足": ["記録が無ければ空の集合を返す"]
# }
def _recorded_contents(store: Path) -> set[tuple]:
    return {_content_key(record.match) for record in _read_records(store)}


# JSON-like comment
# {
#   "責務": { "_cmd_run": "台帳の AI で対戦を組み、内容が未記録のものだけを回して記録する" },
#   "処理": [
#     "台帳を読み、mode に応じて座席の列を作る（roundrobin・random・specified）",
#     "既定の番号 0 から仮の番号で対戦を組み、_content_key が記録済みの対戦を除く（同じ内容は回さない）",
#     "残りの対戦の番号の開始値を決める（--start-index があればそれ、無ければ既存の記録の最大番号 + 1）",
#     "残りを build_matches で番号とシードを付け直し、版の対応を作る",
#     "run_league に store を渡して回す（記録の追記は run_league が行うので、ここでは追記しない）",
#     "記録した対戦数を1行で表示する"
#   ],
#   "引数": {
#     "args": "run の引数（--start-index が None なら既存の記録から開始番号を決める）",
#     "play_factory": "台帳から対戦の関数を作る関数（既定は make_play。テストでは固定点数の関数に差し替える）"
#   },
#   "戻り値": { "status": "終了コード（0 は正常）" },
#   "エラー": { "ValueError": "台帳にない名前、知らないルール、座席の重複、--combo の無い specified（呼び出し元が終了コード 2 にする）" },
#   "副作用": { "記録ファイル": "新しい対戦の結果を追記する（既に記録済みの内容は回さない）" },
#   "補足": ["シードは番号から決まるため、同じ内容と判定するには既定の番号 0 からの仮の番号で比べる"]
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
    # 同じ内容（シード・座席・ルール）の対戦が記録済みなら回さない。番号は仮の番号（既定は 0 から）で比べる
    provisional_start = args.start_index if args.start_index is not None else 0
    provisional = build_matches(groups, league_seed=args.seed, rules=args.rules, start_index=provisional_start)
    recorded = _recorded_contents(store)
    fresh_groups = [match.seats for match in provisional if _content_key(match) not in recorded]
    # 別のシードで同じ記録に追記しても番号が重ならないよう、既定は既存の最大番号の次から始める
    start_index = args.start_index if args.start_index is not None else _next_start_index(store)
    matches = build_matches(fresh_groups, league_seed=args.seed, rules=args.rules, start_index=start_index)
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
#   "責務": { "build_parser": "league サブコマンドの引数の解析器（register・register-candidates・run・summary）を作る" },
#   "処理": [
#     "register、register-candidates、run、summary の下位コマンドを登録する",
#     "--rules は省略可。省略時は雀魂の段位戦（mahjongsoul_dan）。明示した名前は従来どおり検査する",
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
    register.add_argument("--rules", default=LEAGUE_DEFAULT_RULES, help=f"ルールのプリセット名（省略時は {LEAGUE_DEFAULT_RULES}）")
    register.add_argument("--version", type=int, default=1, help="版の番号（既定は 1）")

    register_candidates = sub.add_parser("register-candidates", help="候補の AI を台帳にまとめて登録する")
    register_candidates.add_argument("--registry", metavar="FILE", required=True, help="台帳の JSON Lines")
    register_candidates.add_argument("--candidates", metavar="FILE", required=True, help="候補ファイル（候補名 → 部品の重み の JSON）")
    register_candidates.add_argument(
        "--spec-template", required=True, help="読み込みの指定の雛形（{name} を候補名に置き換える。例: candidates/{name}.py:decide）"
    )
    register_candidates.add_argument("--rules", default=LEAGUE_DEFAULT_RULES, help=f"ルールのプリセット名（省略時は {LEAGUE_DEFAULT_RULES}）")
    register_candidates.add_argument("--version", type=int, default=1, help="版の番号（既定は 1）")

    run = sub.add_parser("run", help="対戦を回して記録する")
    run.add_argument("--registry", metavar="FILE", required=True, help="台帳の JSON Lines")
    run.add_argument("--store", metavar="FILE", required=True, help="記録の JSON Lines（追記する）")
    run.add_argument("--mode", choices=["roundrobin", "random", "specified"], required=True)
    run.add_argument("--seed", type=int, default=0, help="リーグのシード")
    run.add_argument("--rules", default=LEAGUE_DEFAULT_RULES, help=f"ルールのプリセット名（省略時は {LEAGUE_DEFAULT_RULES}）")
    run.add_argument("--count", type=int, default=10, help="random の対戦の数")
    run.add_argument("--games-per-combo", type=int, default=1, help="specified の組ごとの対戦の数")
    run.add_argument("--combo", action="append", metavar="A,B,C,D", help="specified の4人の組（複数回指定可）")
    run.add_argument("--timeout", type=float, default=None, help="1対戦の制限時間の秒（省略で無制限）")
    run.add_argument("--start-index", type=int, default=None, help="最初の対戦の番号（省略時は既存の記録の最大番号 + 1、記録が無ければ 0）")

    summary = sub.add_parser("summary", help="記録から成績を表示する")
    summary.add_argument("--store", metavar="FILE", required=True, help="記録の JSON Lines")
    return parser


# JSON-like comment
# {
#   "責務": { "_dispatch": "解析した引数の操作（register・register-candidates・run・summary）を実行する" },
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
    if args.action == "register-candidates":
        return _cmd_register_candidates(args)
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
        # run の --timeout（無ければ None）を、対戦全体の制限時間として make_play に渡す
        timeout = getattr(args, "timeout", None)
        return _dispatch(args, lambda registry: make_play(registry, timeout))
    except ValueError as error:
        print(f"エラー: {error}", file=sys.stderr)
        return 2
