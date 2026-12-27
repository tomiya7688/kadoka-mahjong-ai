"""対局記録と現在の重みから、重みを 1 世代進めて書き出す CLI。

対応づけ: 候補（重みの組）ごとの平均順位を、候補の部品の重みで説明する線形回帰（mahjong_app.credit）で
部品ごとの成績にする。記録の AI 名は候補名（例: gen001-c002）と完全に一致させる。
成績は高いほど良い。相手の手牌は読まない（ADR-0022）。
起動: `python3 -m mahjong_app.learn_step --weights W --candidates C --records R --out O --seed N`
設計: docs/features/ai-league-training.md（駆動の入口）
"""

import argparse
import json
import math
import sys

from mahjong.learning_drive import step_generation
from mahjong.weighted_ai import read_weights, write_weights
from mahjong_app.credit import learn_credits
from mahjong_app.league import MatchRecord
from mahjong_app.league_cli import record_from_json
from mahjong_app.rank_average import average_ranks


# JSON-like comment
# {
#   "責務": { "_read_match_records": "対局記録の JSON Lines を読み、MatchRecord の列にする" },
#   "処理": [
#     "ファイルを UTF-8 で開き、空行は飛ばす",
#     "各行を json.loads し、ranks が null でなければ長さ 4 の整数の列であることを確かめる（違えば行番号つきの ValueError）",
#     "ranks が null でなければ、seats が列で ranks と件数が一致することを確かめる（一致しなければ行番号つきの ValueError。黙って捨てない）",
#     "record_from_json で MatchRecord にする",
#     "読めない行は飛ばさず、行番号つきの ValueError にする（学習の入力の欠落を隠さないため）"
#   ],
#   "引数": { "path": "対局記録（JSON Lines）のパス" },
#   "戻り値": { "records": "ファイルの順の MatchRecord の列" },
#   "エラー": { "ValueError": "JSON として読めない行、必要な項目が無い・型が違う行、ranks が長さ 4 の整数の列でない行、または seats と ranks の件数が一致しない行" },
#   "副作用": "ファイルを読む",
#   "補足": [
#     "ranks が null の記録（失敗した対局）は正当な入力なので、そのまま通す（average_ranks が無視する）",
#     "bool は整数として扱わない"
#   ]
# }
def _read_match_records(path: str) -> list[MatchRecord]:
    records: list[MatchRecord] = []
    with open(path, encoding="utf-8") as stream:
        for number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"対局記録の {number} 行目を読めません: {error}"
                ) from error
            ranks = row.get("ranks") if isinstance(row, dict) else None
            if ranks is not None and not _is_four_int_list(ranks):
                raise ValueError(
                    f"対局記録の {number} 行目の ranks は長さ 4 の整数の列（または null）である必要があります: {ranks!r}"
                )
            if ranks is not None:
                # 件数が違う行は、順位を対応づけられないので黙って捨てず ValueError にする
                seats = row.get("seats")
                if not isinstance(seats, list) or len(seats) != len(ranks):
                    raise ValueError(
                        f"対局記録の {number} 行目の seats と ranks の件数が一致しません: "
                        f"seats={seats!r}, ranks={ranks!r}"
                    )
            try:
                records.append(record_from_json(row))
            except (KeyError, TypeError) as error:
                raise ValueError(
                    f"対局記録の {number} 行目を読めません: {error}"
                ) from error
    return records


# JSON-like comment
# {
#   "責務": { "_is_four_int_list": "値が長さ 4 の整数の列（bool を除く）かを判定する" },
#   "引数": { "value": "判定する値（JSON から読んだもの）" },
#   "戻り値": { "ok": "長さ 4 のリストで、全ての要素が int（bool を除く）なら True" }
# }
def _is_four_int_list(value: object) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 4
        and all(isinstance(item, int) and not isinstance(item, bool) for item in value)
    )


# JSON-like comment
# {
#   "責務": { "read_candidates": "候補ファイル（JSON）を読み、候補名から部品ごとの重みへの辞書にする" },
#   "処理": [
#     "ファイルを UTF-8 の JSON として読む",
#     "最上位が {\"candidates\": 辞書} の形でなければ ValueError にする",
#     "各候補の値が部品名から数値への辞書で、重みが有限でなければ ValueError にする（bool は数値として扱わない）",
#     "JSON 整数が float にできない大きさ（例: 10**309）なら、OverflowError ではなく ValueError にする",
#     "空の候補集合は ValueError にする"
#   ],
#   "引数": { "path": "候補ファイル（JSON）のパス" },
#   "戻り値": { "candidates": "候補名から、部品名から重みへの辞書への辞書" },
#   "エラー": { "ValueError": "JSON として読めない、形が違う、値が数値でない、有限でない（float にできない巨大値を含む）、または空の場合" },
#   "副作用": "ファイルを読む"
# }
def read_candidates(path: str) -> dict[str, dict[str, float]]:
    with open(path, encoding="utf-8") as stream:
        try:
            data = json.load(stream)
        except json.JSONDecodeError as error:
            raise ValueError(
                f"候補ファイルを JSON として読めません: {error}"
            ) from error
    if not isinstance(data, dict) or not isinstance(data.get("candidates"), dict):
        # 依頼どおり形式の誤りは ValueError にする（TypeError にすると CLI の終了コード 2 に乗らない）
        raise ValueError(  # noqa: TRY004
            '候補ファイルは {"candidates": {候補名: {部品名: 重み}}} の形である必要があります'
        )
    candidates = data["candidates"]
    if not candidates:
        raise ValueError("候補ファイルの candidates が空です")
    result: dict[str, dict[str, float]] = {}
    for name, weights in candidates.items():
        if not isinstance(weights, dict) or not weights:
            raise ValueError(f"候補 {name} の重みは空でない辞書である必要があります")
        checked: dict[str, float] = {}
        for part, value in weights.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                # 数値でない重みも ValueError にし、CLI の終了コード 2 に乗せる
                raise ValueError(  # noqa: TRY004
                    f"候補 {name} の部品 {part} の重みは数値である必要があります: {value!r}"
                )
            try:
                number = float(value)
            except OverflowError as error:
                # JSON の整数が float の範囲を超える場合（math.isfinite の前に変換して弾く）
                raise ValueError(
                    f"候補 {name} の部品 {part} の重みが大きすぎます: {value!r}"
                ) from error
            if not math.isfinite(number):
                raise ValueError(
                    f"候補 {name} の部品 {part} の重みが有限ではありません: {value!r}"
                )
            checked[part] = number
        result[name] = checked
    return result


# JSON-like comment
# {
#   "責務": { "learn_step": "候補ごとの成績から部品ごとの成績を回帰で作り、1 世代進めた重みを書き出す" },
#   "処理": [
#     "現在の重みを read_weights で読む",
#     "候補ファイルを read_candidates で読み、対局記録を _read_match_records で読む",
#     "記録が空なら ValueError にする",
#     "average_ranks で AI の名前（候補名）ごとの平均順位を求め、候補名の集合と一致しなければ ValueError にする（ファイルは書かない）",
#     "learn_credits で部品ごとの成績を作る",
#     "step_generation で 1 世代進めた重みを作る（部品名が現在の重みと一致しなければ ValueError）",
#     "write_weights で出力のファイルに書く（検査に通らなければ書かない）"
#   ],
#   "引数": {
#     "weights_path": "現在の重みファイルのパス",
#     "candidates_path": "候補ファイル（候補名から部品ごとの重み）のパス",
#     "records_path": "対局記録（JSON Lines）のパス",
#     "out_path": "書き出す重みファイルのパス",
#     "seed": "乱数の種（同じ入力と種なら同じ結果）"
#   },
#   "戻り値": { "weights": "書き出した新しい重み" },
#   "エラー": { "ValueError": "入力の検査に失敗した場合（ファイルは書かない）" },
#   "副作用": "out_path のファイルを上書きする（write_weights の方式に従う）",
#   "補足": ["相手の手牌は使わない（ADR-0022）。順位だけを材料にする"]
# }
def learn_step(
    weights_path: str, candidates_path: str, records_path: str, out_path: str, seed: int
) -> dict[str, float]:
    current = read_weights(weights_path)
    candidates = read_candidates(candidates_path)
    records = _read_match_records(records_path)
    if not records:
        raise ValueError("対局記録が空です")
    averages = average_ranks(records)
    if set(averages) != set(candidates):
        raise ValueError(
            "記録の AI 名と候補名が一致しません: "
            f"記録のみ={sorted(set(averages) - set(candidates))}, "
            f"候補のみ={sorted(set(candidates) - set(averages))}"
        )
    credits = learn_credits(candidates, averages)
    weights = step_generation(current, credits, seed)
    write_weights(out_path, weights)
    return weights


# JSON-like comment
# {
#   "責務": { "main": "コマンドライン引数を読み、learn_step を 1 回実行する" },
#   "処理": [
#     "--weights、--candidates、--records、--out、--seed を読む",
#     "learn_step を呼ぶ",
#     "ValueError は標準エラーに出して終了コード 2 にする"
#   ],
#   "引数": { "argv": "コマンドライン引数（sys.argv[1:] の形）" },
#   "戻り値": { "code": "終了コード（成功 0、入力の誤り 2）" },
#   "副作用": "重みファイルを書く（成功時のみ）"
# }
def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="対局記録から重みを 1 世代進める")
    parser.add_argument("--weights", required=True, help="現在の重みファイル")
    parser.add_argument(
        "--candidates", required=True, help="候補ファイル（候補名から部品ごとの重み）"
    )
    parser.add_argument("--records", required=True, help="対局記録（JSON Lines）")
    parser.add_argument("--out", required=True, help="書き出す重みファイル")
    parser.add_argument("--seed", required=True, type=int, help="乱数の種（整数）")
    args = parser.parse_args(argv)
    try:
        learn_step(args.weights, args.candidates, args.records, args.out, args.seed)
    except ValueError as error:
        print(f"learn_step: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
