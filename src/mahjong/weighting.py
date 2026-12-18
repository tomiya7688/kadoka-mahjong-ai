"""部品の重み付けの純関数（重みの正規化と、部品ごとの点数の重み付き合計）。

設計: docs/features/ai-weighting.md
combine（mahjong.components）は、重み付き合計から行動を選ぶ。この関数群は、選ぶ前段の計算だけを行う。
"""

import math


# JSON-like comment
# {
#   "責務": { "_check_finite": "重みの値が有限な数であることを確かめる" },
#   "処理": [
#     "値が math.isfinite で有限でなければ ValueError にする（NaN と無限大を含む）"
#   ],
#   "引数": { "name": "部品の名前（エラーメッセージに使う）", "value": "確かめる重みの値" },
#   "戻り値": { "result": "確かめた後の値（有限の float）" },
#   "エラー": { "ValueError": "値が有限でない場合" },
#   "副作用": "なし"
# }
def _check_finite(name: str, value: float) -> float:
    # NaN や無限大の重みは計算結果を壊すので、最初に弾く
    if not math.isfinite(value):
        raise ValueError(f"重みは有限な値でなければなりません: {name}={value}")
    return float(value)


# JSON-like comment
# {
#   "責務": { "normalize_weights": "部品の重みを、合計が 1 になるように割り直す" },
#   "処理": [
#     "辞書が空なら ValueError にする",
#     "各重みが有限な値（math.isfinite）であることを確かめる",
#     "負の重みがあれば ValueError にする",
#     "最大の重みが 0 以下（全部 0）なら ValueError にする",
#     "各重みを最大の重みで割ってから合計し、その合計で割った新しい辞書を返す（入力の辞書は変えない）",
#     "最大の重みで先に割るので、重みの合計がオーバーフローする大きさでも結果は有限になる"
#   ],
#   "引数": { "weights": "部品の名前から重みへの辞書" },
#   "戻り値": { "weights": "部品の名前から正規化した重みへの新しい辞書（合計は 1）" },
#   "エラー": {
#     "ValueError": "空、有限でない値、負の重み、合計が 0 以下のいずれかの場合"
#   },
#   "副作用": "なし（入力の辞書を変更しない）",
#   "補足": ["重み 0 の部品は、正規化後も 0 のまま残る"]
# }
def normalize_weights(weights: dict[str, float]) -> dict[str, float]:
    if not weights:
        raise ValueError("重みが空です")
    checked: dict[str, float] = {}
    for name, value in weights.items():
        checked[name] = _check_finite(name, value)
    for name, value in checked.items():
        if value < 0:
            raise ValueError(f"重みは負にできません: {name}={value}")
    # 合計が無限大にならないよう、先に最大の重みで割ってから合計する
    largest = max(checked.values())
    if largest <= 0:
        raise ValueError("重みの合計が 0 以下です")
    scaled = {name: value / largest for name, value in checked.items()}
    total = sum(scaled.values())
    return {name: value / total for name, value in scaled.items()}


# JSON-like comment
# {
#   "責務": { "weighted_scores": "部品ごとの点数を重みで足し合わせ、行動ごとの合計点を求める" },
#   "処理": [
#     "重みが負、または有限でない部品があれば ValueError にする",
#     "重みの辞書に無い部品は無視する",
#     "重みが 0 の部品は計算に入れない",
#     "残った部品の点数に重みを掛け、行動の識別子ごとに足し合わせる",
#     "ある行動がどれか一つの部品の点数にあれば、結果に入れる（他の部品に無い分は 0 扱いで足す）",
#     "入力の辞書は変更せず、新しい辞書を返す"
#   ],
#   "引数": {
#     "component_scores": "部品の名前から、行動の識別子→点数の辞書への辞書",
#     "weights": "部品の名前から重みへの辞書（正規化は不要）"
#   },
#   "戻り値": { "totals": "行動の識別子から、重み付きの合計点への新しい辞書" },
#   "エラー": { "ValueError": "負の重み、または有限でない重みがある場合" },
#   "副作用": "なし（入力の辞書を変更しない）",
#   "補足": [
#     "combine と同じく、欠けた行動の点数は 0 として足す",
#     "合計の大きさの比較は呼び出し側で行う（この関数は選ばない）"
#   ]
# }
def weighted_scores(
    component_scores: dict[str, dict[str, float]], weights: dict[str, float]
) -> dict[str, float]:
    # 先に全ての重みを確かめ、負や有限でない値は部品の有無に関係なく弾く
    checked: dict[str, float] = {}
    for name, weight in weights.items():
        value = _check_finite(name, weight)
        if value < 0:
            raise ValueError(f"重みは負にできません: {name}={value}")
        checked[name] = value
    totals: dict[str, float] = {}
    for name, weight in checked.items():
        # 重みに無い部品は無視し、重みが 0 の部品は計算に入れない
        if name not in component_scores or weight == 0:
            continue
        for key, score in component_scores[name].items():
            # 欠けた行動は 0 扱いとし、ある行動は、その部品の点数で足す
            totals[key] = totals.get(key, 0.0) + weight * float(score)
    return totals
