"""重み付けした部品の組み合わせを、1 つの AI として動かす（標準入出力で接続する）。

起動: `python3 -m mahjong.weighted_ai --weights PATH`
標準入力から1行の JSON（StateView.to_dict() と同じ形）を読み、1行の行動の JSON を標準出力へ書く。EOF で終わる。
入出力の形式は sample_ai.py・external_ai.py と同じ。
設計: docs/features/ai-weighting.md
"""

import argparse
import json
import math
import os
import sys
import tempfile
from typing import Callable, IO

from mahjong.components import combine
from mahjong.registry import EXTENDED_COMPONENTS
from mahjong.state_view import StateView
from mahjong.weighting import normalize_weights

# 重みファイルの形式の版（この版の形式だけを読む）
WEIGHTS_FORMAT = 1


# JSON-like comment
# {
#   "責務": { "_check_weights": "重みの辞書の部品名と値を検査し、値を float にした新しい辞書を返す" },
#   "処理": [
#     "部品名が EXTENDED_COMPONENTS に無ければ ValueError にする",
#     "値が数値（bool は除く）でなければ ValueError にする",
#     "値を float にする（float 変換で溢れる巨大な整数は ValueError にする）",
#     "値が有限（math.isfinite）でなければ ValueError にする",
#     "値が負なら ValueError にする",
#     "空の辞書、または合計が 0 以下（全部 0 を含む）なら ValueError にする"
#   ],
#   "引数": { "weights": "部品の名前から重みへの辞書" },
#   "戻り値": { "weights": "部品の名前から、float にした重みへの新しい辞書" },
#   "エラー": { "ValueError": "未知の部品名、数値でない値、溢れる値、有限でない値、負の値、空や合計 0 の重みのいずれかの場合" },
#   "副作用": "なし（入力の辞書を変更しない）",
#   "補足": ["read_weights と write_weights の受理条件を揃えるため、両方がこの関数を使う"]
# }
def _check_weights(weights: dict) -> dict[str, float]:
    checked: dict[str, float] = {}
    for name, value in weights.items():
        if name not in EXTENDED_COMPONENTS:
            raise ValueError(f"未知の部品名です: {name}")
        # JSON の true は数値として扱わない（Python では int の一種になるため）
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"重みは数値でなければなりません: {name}={value!r}")
        # 10**309 のような巨大な整数は float にできないため、ここで ValueError にする
        try:
            number = float(value)
        except OverflowError as error:
            raise ValueError(f"重みが大きすぎます: {name}={value}") from error
        if not math.isfinite(number):
            raise ValueError(f"重みは有限な値でなければなりません: {name}={value}")
        if number < 0:
            raise ValueError(f"重みは負にできません: {name}={value}")
        checked[name] = number
    # 空や全部 0 の重みは、make_weighted_policy（normalize_weights）が正規化できないため受け付けない
    if not checked or sum(checked.values()) <= 0:
        raise ValueError("重みは 1 つ以上の正の値を含まなければなりません")
    return checked


# JSON-like comment
# {
#   "責務": { "read_weights": "重みファイル（JSON）を読み、部品の名前から重みへの辞書を返す" },
#   "処理": [
#     "JSON を読み、トップレベルが辞書であることを確かめる",
#     "format が WEIGHTS_FORMAT（1）と一致することを確かめる（bool は不一致とする）",
#     "weights が辞書であることを確かめ、_check_weights で部品名と値を検査する"
#   ],
#   "引数": { "path": "重みファイルのパス" },
#   "戻り値": { "weights": "部品の名前から重みへの辞書（float）" },
#   "エラー": {
#     "ValueError": "形式が違う、format が 1 でない、部品名が未知、重みが数値でない・溢れる・有限でない・負のいずれか、空または合計 0 の場合（JSON として読めない場合は json.JSONDecodeError、これも ValueError の一種）"
#   },
#   "副作用": "ファイルを読む"
# }
def read_weights(path: str) -> dict[str, float]:
    with open(path, encoding="utf-8") as stream:
        data = json.load(stream)
    if not isinstance(data, dict):
        raise ValueError("重みファイルは JSON の辞書でなければなりません")
    version = data.get("format")
    if isinstance(version, bool) or version != WEIGHTS_FORMAT:
        raise ValueError(
            f"重みファイルの format は {WEIGHTS_FORMAT} でなければなりません: {version!r}"
        )
    weights = data.get("weights")
    if not isinstance(weights, dict):
        raise ValueError("重みファイルの weights は辞書でなければなりません")
    return _check_weights(weights)


# JSON-like comment
# {
#   "責務": { "write_weights": "部品の重みを、重みファイル（JSON）として書く" },
#   "処理": [
#     "_check_weights で検査してから、{\"format\": 1, \"weights\": 重み} の形の文字列にする",
#     "同じディレクトリに一時ファイルを作って書き、os.replace で目的のパスへ置き換える（書き込み途中で旧ファイルを壊さない）",
#     "置き換えに失敗したら一時ファイルを消し、例外をそのまま伝える",
#     "検査に通らない重みは書かない（一時ファイルも作らない）"
#   ],
#   "引数": {
#     "path": "書き出す先のパス",
#     "weights": "部品の名前から重みへの辞書"
#   },
#   "エラー": { "ValueError": "_check_weights の検査に通らない場合（ファイルは書かない）" },
#   "副作用": "一時ファイルを経由して、パスのファイルを上書きする（既存の内容は置き換えが成功するまで残る）",
#   "補足": ["一時ファイルは mkstemp で作るため、権限は 0600 になる"]
# }
def write_weights(path: str, weights: dict) -> None:
    checked = _check_weights(weights)
    text = (
        json.dumps({"format": WEIGHTS_FORMAT, "weights": checked}, ensure_ascii=False, indent=2)
        + "\n"
    )
    # 置き換えを同じファイルシステム内で行うため、一時ファイルは目的のファイルと同じディレクトリに作る
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".weights-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        # 置き換えられなかった一時ファイルは残さない（消せなくても元の例外を優先する）
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


# JSON-like comment
# {
#   "責務": { "_view_from_dict": "StateView.to_dict() の形の辞書から、状態ビューを作り直す" },
#   "処理": [
#     "列を、部品が使う形のタプルに戻す（own_hand、own_melds、discards、riichi、dora_indicators、visible、remaining、ukeire、legal）",
#     "discard_shanten と discard_ukeire の文字列のキーを整数に戻す（JSON では整数のキーが文字列になるため）",
#     "残りの値（座席、向聴数など）はそのまま入れる"
#   ],
#   "引数": { "data": "to_dict の形の辞書（JSON を読んだ結果）" },
#   "戻り値": { "view": "部品と combine で使える状態ビュー" },
#   "補足": ["to_dict の逆の変換。to_dict で作られた形以外の入力は想定しない"]
# }
def _view_from_dict(data: dict) -> StateView:
    return StateView(
        seat=data["seat"],
        turn=data["turn"],
        dealer=data["dealer"],
        round_wind=data["round_wind"],
        seat_wind=data["seat_wind"],
        own_hand=tuple(data["own_hand"]),
        own_melds=tuple(tuple(meld) for meld in data["own_melds"]),
        discards=tuple(tuple(discards) for discards in data["discards"]),
        riichi=tuple(data["riichi"]),
        dora_indicators=tuple(data["dora_indicators"]),
        visible=tuple(data["visible"]),
        remaining=tuple(data["remaining"]),
        wall_left=data["wall_left"],
        shanten=data["shanten"],
        ukeire=tuple(dict(item) for item in data["ukeire"]),
        discard_shanten={
            int(kind): value for kind, value in data["discard_shanten"].items()
        },
        discard_ukeire={
            int(kind): value for kind, value in data["discard_ukeire"].items()
        },
        furiten=data["furiten"],
        legal=tuple(dict(action) for action in data["legal"]),
    )


# JSON-like comment
# {
#   "責務": { "make_weighted_policy": "重みの辞書から、状態ビューを受け取って行動を返す方針を作る" },
#   "処理": [
#     "重みを normalize_weights で正規化する",
#     "拡張の部品の登録（EXTENDED_COMPONENTS）を使い、combine で行動を選ぶ関数を返す",
#     "合法な行動が無い場合は見送り（pass）を返す（sample_ai.py と同じ扱い）"
#   ],
#   "引数": { "weights": "部品の名前から重みへの辞書（read_weights の戻り値など）" },
#   "戻り値": { "policy": "状態ビューを受け取り、合法な行動の辞書を返す関数" },
#   "エラー": { "ValueError": "正規化できない重み（空、全部 0 など）の場合" },
#   "補足": [
#     "make_policy は既定の部品（COMPONENTS）しか受け付けないため、material・diversity・safety を使えるように combine を直接使う",
#     "make_policy と同じになるのは、非空の合法手に対して同じ正規化済み重みを make_policy に渡した場合（既定の部品だけの重みに限る）"
#   ]
# }
def make_weighted_policy(weights: dict[str, float]) -> Callable[[StateView], dict]:
    normalized = normalize_weights(weights)

    def policy(view: StateView) -> dict:
        # 合法な行動が無い場合は見送り（sample_ai.py と同じ）
        if not view.legal:
            return {"type": "pass"}
        return combine(EXTENDED_COMPONENTS, normalized, view)

    return policy


# JSON-like comment
# {
#   "責務": { "serve": "標準入力の1行ごとに状態を読み、行動の1行を標準出力へ書く（EOF で終わる）" },
#   "処理": [
#     "入力を1行ずつ読む（空行は読み飛ばす）",
#     "行を JSON として読み、_view_from_dict で状態ビューにする",
#     "policy で行動を決め、1行の JSON にして書き、すぐ flush する"
#   ],
#   "引数": {
#     "policy": "状態ビューから行動を返す関数（make_weighted_policy の戻り値）",
#     "stdin": "状態ビューの JSON を1行ずつ読む入力",
#     "stdout": "行動の JSON を1行ずつ書く出力"
#   },
#   "副作用": "入力を読み、出力へ書く",
#   "エラー": { "json.JSONDecodeError": "入力の行が JSON として読めない場合（そのまま伝える）" }
# }
def serve(policy: Callable[[StateView], dict], stdin: IO[str], stdout: IO[str]) -> None:
    for line in stdin:
        # 空行は入力の区切りとみなし、判断を返さない
        if not line.strip():
            continue
        view = _view_from_dict(json.loads(line))
        action = policy(view)
        stdout.write(
            json.dumps(action, ensure_ascii=False, separators=(",", ":")) + "\n"
        )
        stdout.flush()


# JSON-like comment
# {
#   "責務": { "main": "コマンドラインの --weights で重みファイルを読み、標準入出力で AI を動かす" },
#   "処理": [
#     "--weights の重みファイルを read_weights で読む",
#     "make_weighted_policy で方針を作る",
#     "serve で標準入力から標準出力へ判断を返す（EOF まで）"
#   ],
#   "引数": { "argv": "コマンドライン引数（None なら sys.argv[1:]）" },
#   "戻り値": { "status": "終了コード（正常に終わったら 0）" },
#   "エラー": { "ValueError": "重みファイルが不正な場合（そのまま伝える）" },
#   "副作用": "重みファイルを読み、標準入力を読んで標準出力へ書く"
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="重み付けした部品の組み合わせの AI（標準入出力）"
    )
    parser.add_argument("--weights", required=True, help="重みファイル（JSON）のパス")
    args = parser.parse_args(argv)
    weights = read_weights(args.weights)
    policy = make_weighted_policy(weights)
    serve(policy, sys.stdin, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
