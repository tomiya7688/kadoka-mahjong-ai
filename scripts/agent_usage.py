"""サブエージェントの起動記録（台帳）を読み、モデル別の割合を確認し、次の起動を判定するスクリプト。

役割:
    docs/process/agent-ledger.jsonl（1行1 JSON）を読み、モデル別の回数と割合を表示する。
    次に sonnet / opus を起動してよいかを、目標の割合と失敗の記録から判定する。
    起動の記録（1行追記）も行う。

使い方:
    python3 scripts/agent_usage.py report
    python3 scripts/agent_usage.py gate --model sonnet --task "段階4: 半荘をリーグへ接続"
    python3 scripts/agent_usage.py add --model haiku --type general-purpose --task "..." --outcome ok --reason "既定"
    python3 scripts/agent_usage.py --ledger /path/to/other.jsonl report

台帳の1行の形:
    {"date": "YYYY-MM-DD", "type": "...", "model": "haiku|sonnet|opus", "task": "...", "outcome": "ok|fail", "reason": "..."}
    不正な行は読み飛ばし、標準エラーに行番号を出す。
"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


# リポジトリの根（scripts/ の親）
ROOT = Path(__file__).resolve().parent.parent
# 既定の台帳の場所
DEFAULT_LEDGER = ROOT / "docs" / "process" / "agent-ledger.jsonl"
# 目標の割合（100回あたり）。opus は 0 なので常に目標を超える扱いになる。
TARGETS: dict[str, int] = {"haiku": 95, "sonnet": 5, "opus": 0}
# 表示と判定の対象にするモデルの並び
MODELS: tuple[str, ...] = ("haiku", "sonnet", "opus")
# 記録してよい結果の値
OUTCOMES: tuple[str, ...] = ("ok", "fail")
# 次の起動を、失敗の記録だけで許す件数
FAIL_THRESHOLD = 2


@dataclass(frozen=True)
class Record:
    """台帳の1行（起動1回分）を表す値。

    責務: 1回の起動の記録を、判定と集計に使える形で保持する。
    処理: 読み込み時に検証済みの値だけを入れる。
    フィールド:
        date: 起動日（YYYY-MM-DD の文字列）
        type: 起動の種類（例: general-purpose）
        model: モデル名（haiku, sonnet, opus など）
        task: 作業の名前（完全一致で比べる）
        outcome: 結果（ok または fail）
        reason: 理由の短い説明
    副作用: なし
    エラー: なし（検証は読み込み側で行う）
    補足: 値は読み取り専用。
    """

    date: str
    type: str
    model: str
    task: str
    outcome: str
    reason: str


# {"責務": "台帳1行のJSON文字列を検証して Record にする", "処理": "JSONを解析し、必須項目の型と結果の値を確かめる", "引数": {"line": "台帳の1行の文字列"}, "戻り値": "Record。不正なら ValueError", "副作用": "なし", "エラー": "JSONでない・項目が欠ける・型が違う・outcomeが ok/fail 以外の時 ValueError", "補足": "date と type は任意項目として空文字を許す"}
def parse_record(line: str) -> Record:
    # JSON として読めない行は、ここで ValueError になる
    data = json.loads(line)
    if not isinstance(data, dict):
        raise ValueError("JSONのオブジェクトではありません")
    for key in ("model", "task", "outcome"):
        if not isinstance(data.get(key), str) or not data[key]:
            raise ValueError(f"項目 {key} が文字列で無い、または空です")
    if data["outcome"] not in OUTCOMES:
        raise ValueError(f"outcome が ok か fail ではありません: {data['outcome']!r}")
    # 任意項目は、無い時は空文字にする
    return Record(
        date=str(data.get("date", "")),
        type=str(data.get("type", "")),
        model=data["model"],
        task=data["task"],
        outcome=data["outcome"],
        reason=str(data.get("reason", "")),
    )


# {"責務": "台帳ファイルを読み、正しい記録の一覧を返す", "処理": "ファイルが無ければ空として扱い、各行を検証する。不正な行は標準エラーに行番号を出して読み飛ばす", "引数": {"path": "台帳ファイルのパス"}, "戻り値": "Record のリスト（読めた行だけ）", "副作用": "不正な行があれば標準エラーに出力する", "エラー": "なし（不正行は読み飛ばす）", "補足": "空行は無視する"}
def load_ledger(path: Path) -> list[Record]:
    # 台帳が無い時は、記録が無いものとして扱う
    if not path.exists():
        return []
    records: list[Record] = []
    with path.open(encoding="utf-8") as f:
        for lineno, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line:
                continue
            try:
                records.append(parse_record(line))
            except ValueError as exc:
                # 不正な行は止めずに、行番号つきで知らせて読み飛ばす
                print(f"台帳 {path} の {lineno} 行目を読み飛ばしました: {exc}", file=sys.stderr)
    return records


# {"責務": "モデル別の回数と、目標との差を表示する", "処理": "総数とモデル別の回数を数え、割合（小数1桁の%）と目標との差を表示する", "引数": {"records": "台帳の記録のリスト"}, "戻り値": "なし（標準出力に表示）", "副作用": "標準出力へ表示する", "エラー": "なし", "補足": "総数が0の時は割合を 0.0% とする"}
def print_report(records: list[Record]) -> None:
    total = len(records)
    print(f"記録の総数: {total}")
    # 表示するモデルは、目標のモデルを先にし、台帳にだけある未知のモデルを後ろに足す
    counts: dict[str, int] = {m: 0 for m in MODELS}
    for rec in records:
        counts[rec.model] = counts.get(rec.model, 0) + 1
    for model, count in counts.items():
        pct = (count * 100 / total) if total else 0.0
        target = TARGETS.get(model)
        if target is None:
            diff_text = "目標なし"
        else:
            diff_text = f"目標 {target}% との差 {pct - target:+.1f}pt"
        print(f"  {model}: {count} 回 ({pct:.1f}%) {diff_text}")


# {"責務": "次の起動を許してよいか判定する結果を表す値", "処理": "許可かどうかと、不許可の時の理由を持つ", "引数": {"allowed": "許可なら True", "reason": "不許可の理由（許可の時は空）"}, "戻り値": "なし（値の保持のみ）", "副作用": "なし", "エラー": "なし", "補足": "reason は標準エラーに出すための文"}
@dataclass(frozen=True)
class GateResult:
    allowed: bool
    reason: str


# {"責務": "次の起動 1 回を許してよいかを判定する", "処理": "haiku は常に許可。sonnet/opus は、起動後の割合が目標以下か、同じ作業の haiku の失敗が2件以上ならば許可する", "引数": {"records": "台帳の記録のリスト", "model": "起動したいモデル名", "task": "作業の名前（完全一致で比べる）"}, "戻り値": "GateResult", "副作用": "なし", "エラー": "なし", "補足": "割合は (現在の回数+1)/(総数+1) を、整数の掛け算で比べる（誤差を避けるため）"}
def decide_gate(records: list[Record], model: str, task: str) -> GateResult:
    # haiku は既定のモデルなので、常に通す
    if model == "haiku":
        return GateResult(True, "")
    target = TARGETS[model]
    total = len(records)
    count = sum(1 for r in records if r.model == model)
    # 起動後の割合 (count+1)/(total+1) が目標 target% 以下か。
    # 両辺に 100 * (total+1) を掛けて整数で比べる。
    if (count + 1) * 100 <= target * (total + 1):
        return GateResult(True, "")
    # 同じ作業で haiku が2回以上失敗していれば、上位モデルを許す
    haiku_fails = sum(
        1 for r in records if r.task == task and r.outcome == "fail" and r.model == "haiku"
    )
    if haiku_fails >= FAIL_THRESHOLD:
        return GateResult(True, "")
    reason = (
        f"{model} の起動後の割合が目標 {target}% を超えます"
        f"（{count + 1}/{total + 1}）。"
        f"同じ作業 {task!r} で haiku の失敗が {haiku_fails} 件のため、"
        f"{FAIL_THRESHOLD} 件以上の時だけ許可されます。"
    )
    return GateResult(False, reason)


# {"責務": "台帳に起動の記録を1行追記する", "処理": "今日の日付を付けて JSON の1行にし、台帳の末尾に追記する。既存ファイルが空でなく末尾が改行でない時は、先に改行を1つ入れて行が連結されないようにする。台帳の親ディレクトリが無ければ作る", "引数": {"path": "台帳ファイルのパス", "model": "モデル名", "type": "起動の種類", "task": "作業の名前", "outcome": "ok または fail", "reason": "理由"}, "戻り値": "なし", "副作用": "台帳ファイルへ1行追記する（必要なら先頭に改行を1つ足す）", "エラー": "OSの書き込みエラーはそのまま送出する", "補足": "日本語を読めるように ensure_ascii は使わない。末尾改行の判定は最後の1バイトだけを読む"}
def append_record(path: Path, model: str, type_: str, task: str, outcome: str, reason: str) -> None:
    row = {
        "date": datetime.date.today().isoformat(),
        "type": type_,
        "model": model,
        "task": task,
        "outcome": outcome,
        "reason": reason,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    # 既存の末尾が改行でなければ、新しい行の前に改行を1つ入れる
    needs_newline = False
    if path.exists() and path.stat().st_size > 0:
        with path.open("rb") as rf:
            rf.seek(-1, 2)
            needs_newline = rf.read(1) != b"\n"
    with path.open("a", encoding="utf-8") as f:
        if needs_newline:
            f.write("\n")
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


# {"責務": "台帳の割合が目標を超えていないかを検査する", "処理": "sonnet の割合が目標を整数で比べて超えるか、opus が1回でもあれば、理由を標準エラーへ書いて1を返す。問題がなければ件数を表示して0を返す", "引数": {"records": "台帳の記録の一覧"}, "戻り値": "問題なしは0、問題ありは1", "副作用": "標準出力と標準エラーへ結果を書く", "エラー": "なし", "補足": "全体の検査からは警告として呼ぶ。AGENT_RATIO_STRICT=1 の時だけ失敗として扱う"}
def check_ratio(records: list[Record]) -> int:
    total = len(records)
    sonnet = sum(1 for r in records if r.model == "sonnet")
    opus = sum(1 for r in records if r.model == "opus")
    problems = []
    # 割合を掛け算で比べ、丸めの誤差で判定がずれないようにする
    if total and sonnet * 100 > TARGETS["sonnet"] * total:
        problems.append(f"sonnet が目標 {TARGETS['sonnet']}% を超えています（{sonnet}/{total}）")
    if opus:
        problems.append(f"opus が {opus} 回あります（目標 0）")
    for line in problems:
        print(line, file=sys.stderr)
    if problems:
        return 1
    print(f"割合の検査は通りました（合計 {total} 件）")
    return 0


# {"責務": "コマンドライン引数を組み立て、各サブコマンドへ振り分ける", "処理": "argparse で引数を読み、report / gate / add を実行する。add は task が空白だけの時、台帳を変更する前に止める", "引数": {"argv": "引数のリスト。None の時は sys.argv を使う"}, "戻り値": "終了コード（report と add は 0、gate は許可 0・不許可 1）", "副作用": "標準出力・標準エラーへ表示する。add は台帳へ追記する（不正な task の時は追記しない）", "エラー": "引数の不正は argparse が終了コード 2 で止める。add の task が空白だけの時も終了コード 2（SystemExit）", "補足": "テストから直接呼べるように関数にしている"}
def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="サブエージェントの起動記録を集計・判定する")
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER, help="台帳ファイルのパス")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("report", help="モデル別の回数と割合を表示する")

    p_gate = sub.add_parser("gate", help="次の起動を許してよいか判定する")
    p_gate.add_argument("--model", required=True, choices=MODELS)
    p_gate.add_argument("--task", required=True)

    sub.add_parser("check", help="sonnet が目標を超える、または opus がある時は1を返す（検査用）")

    p_add = sub.add_parser("add", help="起動の記録を1行追記する")
    p_add.add_argument("--model", required=True, choices=MODELS)
    p_add.add_argument("--type", dest="type_", required=True)
    p_add.add_argument("--task", required=True)
    p_add.add_argument("--outcome", required=True, choices=OUTCOMES)
    p_add.add_argument("--reason", required=True)

    args = parser.parse_args(argv)

    if args.command == "add":
        # 空白だけの task は、台帳に書くと次回の読み込みで捨てられるため、書く前に止める
        if not args.task.strip():
            parser.error("--task は空白だけにできません")
        append_record(args.ledger, args.model, args.type_, args.task, args.outcome, args.reason)
        return 0

    records = load_ledger(args.ledger)
    if args.command == "report":
        print_report(records)
        return 0

    if args.command == "check":
        return check_ratio(records)

    # gate
    result = decide_gate(records, args.model, args.task)
    if result.allowed:
        print("許可")
        return 0
    print("不許可")
    print(result.reason, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
