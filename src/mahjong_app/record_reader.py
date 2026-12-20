"""リーグの対局記録（JSON Lines）を、MatchRecord に戻して読む。

league.py の append_records が書いた1行を正とし、MatchSpec.to_json 相当の逆変換を行う。
設計: docs/features/ai-league.md
"""

import json
from pathlib import Path

from mahjong_app.league import MatchRecord, MatchSpec

# 記録の1行に必ずあるキー（to_json は、値が None でもキーを書く）
_RECORD_KEYS = (
    "index",
    "seed",
    "seats",
    "rules",
    "status",
    "points",
    "ranks",
    "error",
    "versions",
)
# 対戦の入力に必要なキー（seats と rules を含む）
_SPEC_KEYS = ("index", "seed", "seats", "rules")


# JSON-like comment
# {
#   "責務": { "_is_int": "値が int で、bool でないかを確かめる" },
#   "処理": ["isinstance で int かを見て、bool を除く"],
#   "引数": { "value": "確かめる値" },
#   "戻り値": { "ok": "int なら真" }
# }
def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


# JSON-like comment
# {
#   "責務": { "_int_tuple": "JSON の配列を、指定の長さの int の tuple にする（None はそのまま None）" },
#   "処理": [
#     "None なら None を返す",
#     "list でなく、長さが違い、または int でない要素があれば ValueError にする",
#     "tuple にして返す"
#   ],
#   "引数": {
#     "value": "JSON の値（配列または null）",
#     "key": "エラー表示に使うキー名",
#     "length": "要求する要素数"
#   },
#   "戻り値": { "values": "int の tuple（null なら None）" },
#   "エラー": { "ValueError": "配列でない、長さが違う、int でない要素がある" }
# }
def _int_tuple(value: object, key: str, length: int) -> tuple[int, ...] | None:
    if value is None:
        return None
    if not isinstance(value, list) or len(value) != length:
        raise ValueError(f"{key} は長さ {length} の配列が必要です: {value!r}")
    if not all(_is_int(v) for v in value):
        raise ValueError(f"{key} は整数の配列が必要です: {value!r}")
    return tuple(value)


# JSON-like comment
# {
#   "責務": { "match_spec_from_json": "JSON の辞書から、対戦の入力（MatchSpec）を作る（MatchSpec の辞書化の逆）" },
#   "処理": [
#     "index, seed, seats, rules の全てがあるかを確かめる",
#     "index と seed が int、seats が4つの文字列、rules が文字列かを確かめる",
#     "seats を tuple にして MatchSpec を作る"
#   ],
#   "引数": { "data": "1行を読んだ辞書（記録の行でも、対戦の入力だけの辞書でもよい）" },
#   "戻り値": { "spec": "対戦の入力" },
#   "エラー": { "ValueError": "キーが欠けている、または型が違う" }
# }
def match_spec_from_json(data: dict) -> MatchSpec:
    for key in _SPEC_KEYS:
        if key not in data:
            raise ValueError(f"対戦の入力のキーがありません: {key!r}")
    index, seed, rules = data["index"], data["seed"], data["rules"]
    if not _is_int(index):
        raise ValueError(f"index は整数が必要です: {index!r}")
    if not _is_int(seed):
        raise ValueError(f"seed は整数が必要です: {seed!r}")
    if not isinstance(rules, str):
        raise ValueError(f"rules は文字列が必要です: {rules!r}")  # noqa: TRY004  仕様どおり型の誤りも ValueError にする
    seats = data["seats"]
    if (
        not isinstance(seats, list)
        or len(seats) != 4
        or not all(isinstance(s, str) for s in seats)
    ):
        raise ValueError(f"seats は4つの文字列の配列が必要です: {seats!r}")
    return MatchSpec(index=index, seed=seed, seats=tuple(seats), rules=rules)


# JSON-like comment
# {
#   "責務": { "match_record_from_json": "JSON の辞書から、対戦の記録（MatchRecord）を作る（MatchRecord.to_json の逆）" },
#   "処理": [
#     "記録の全てのキーがあるかを確かめる",
#     "対戦の入力の部分を match_spec_from_json で作る",
#     "status が文字列、points と ranks と versions が4つの整数の配列か null かを確かめる",
#     "error が文字列か null かを確かめ、MatchRecord を作る"
#   ],
#   "引数": { "data": "記録の1行を読んだ辞書" },
#   "戻り値": { "record": "対戦の記録" },
#   "エラー": { "ValueError": "キーが欠けている、または型が違う" }
# }
def match_record_from_json(data: dict) -> MatchRecord:
    for key in _RECORD_KEYS:
        if key not in data:
            raise ValueError(f"記録のキーがありません: {key!r}")
    match = match_spec_from_json(data)
    status = data["status"]
    if not isinstance(status, str):
        raise ValueError(f"status は文字列が必要です: {status!r}")  # noqa: TRY004  仕様どおり型の誤りも ValueError にする
    error = data["error"]
    if error is not None and not isinstance(error, str):
        raise ValueError(f"error は文字列か null が必要です: {error!r}")
    return MatchRecord(
        match=match,
        status=status,
        points=_int_tuple(data["points"], "points", 4),
        ranks=_int_tuple(data["ranks"], "ranks", 4),
        error=error,
        versions=_int_tuple(data["versions"], "versions", 4),
    )


# JSON-like comment
# {
#   "責務": { "read_records": "JSON Lines の対局記録を、1行ずつ MatchRecord に戻して読む" },
#   "処理": [
#     "ファイルを UTF-8 で読み、行ごとに空行を無視する",
#     "各行を json.loads して、辞書を match_record_from_json で変換する",
#     "壊れた行、または変換できない行は、行番号を付けて ValueError にする"
#   ],
#   "引数": { "path": "記録のファイル（JSON Lines）" },
#   "戻り値": { "records": "記録の列（ファイルの行順）" },
#   "エラー": { "ValueError": "行が JSON でない、または記録の形でない（行番号を含む）" },
#   "補足": ["ファイルが空なら空のリストを返す"]
# }
def read_records(path: Path) -> list[MatchRecord]:
    records: list[MatchRecord] = []
    for number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        if not line.strip():
            continue
        try:
            data = json.loads(line)
            if not isinstance(data, dict):
                raise ValueError(f"辞書ではありません: {type(data).__name__}")  # noqa: TRY004  仕様どおり型の誤りも ValueError にする
            records.append(match_record_from_json(data))
        except ValueError as error:  # json の不正も含め、行番号を付けて送り出す
            raise ValueError(f"記録の {number} 行目が読めません: {error}") from error
    return records
