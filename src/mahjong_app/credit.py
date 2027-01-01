"""候補ごとの平均順位から、部品ごとの成績を線形回帰で求める純粋関数を置く。

候補（重みの組）は複数の部品を重み付けして 1 つの AI にしたものとする。
候補の平均順位を、候補の部品の重み（合計 1 に正規化）で説明する回帰を解き、
各部品の係数から部品の成績を作る。按分ではなく回帰にするのは、使っていない部品の成績を
等配分で作らないため（ADR-0022 の方針に合わせ、順位だけを材料にする）。
外部ライブラリは使わず、標準ライブラリだけで解く。
設計: docs/features/ai-league-training.md（駆動の入口）
"""

import math


# JSON-like comment
# {
#   "責務": { "_normalize_candidate": "候補の部品の重みを、合計 1 に正規化した新しい辞書にする" },
#   "処理": [
#     "重みが数値（bool を除く）でなければ ValueError にする（TypeError にしない）",
#     "重みが有限で負でないことを確かめ、違えば ValueError にする。float に変換できない巨大な int（例: 10**309）も有限でないものとして ValueError にする（OverflowError にしない）",
#     "検査の後、全重みを float に変換してから合計する（巨大な int の和で OverflowError を出さないため）",
#     "合計が 0 以下なら ValueError にする（候補の重みが空、または全部 0）",
#     "合計が inf になる場合（各値は有限でも和があふれる）は、最大値で各重みを割ってスケールを揃えてから合計し直す",
#     "各重みを合計で割る"
#   ],
#   "引数": {
#     "name": "候補名（エラーの文言に使う）",
#     "weights": "部品名から重みへの辞書"
#   },
#   "戻り値": { "normalized": "部品名から正規化した重みへの辞書（合計 1）" },
#   "エラー": { "ValueError": "重みが数値でない（bool を含む）、有限でない（巨大な int を含む）、負、または合計が 0 以下の場合" },
#   "副作用": "なし（入力の辞書を変更しない）",
#   "補足": [
#     "スケールを揃えても比率は変わらないため、同じ比率の重みは同じ正規化結果になる",
#     "例: {material: 1e308, safety: 1e308} は {material: 0.5, safety: 0.5} になる"
#   ]
# }
def _normalize_candidate(name: str, weights: dict[str, float]) -> dict[str, float]:
    for part, value in weights.items():
        if not _is_number(value):
            raise ValueError(
                f"候補 {name} の部品 {part} の重みは数値である必要があります: {value!r}"
            )
        if not _is_finite_number(value) or value < 0:
            raise ValueError(
                f"候補 {name} の部品 {part} の重みが有限で非負ではありません: {value}"
            )
    scaled = {part: float(value) for part, value in weights.items()}
    total = sum(scaled.values())
    if math.isinf(total):
        # 和があふれる時は、最大値で割って全体のスケールを揃えてから合計し直す
        peak = max(scaled.values())
        scaled = {part: value / peak for part, value in scaled.items()}
        total = sum(scaled.values())
    if total <= 0:
        raise ValueError(f"候補 {name} の重みの合計が 0 以下です（空、または全部 0）")
    return {part: value / total for part, value in scaled.items()}


# JSON-like comment
# {
#   "責務": { "_is_number": "値が数値（int または float、bool を除く）かを判定する" },
#   "引数": { "value": "判定する値" },
#   "戻り値": { "ok": "int または float で、bool でなければ True" },
#   "補足": ["文字列・None・bool は数値として扱わない（TypeError ではなく ValueError にするため）"]
# }
def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


# JSON-like comment
# {
#   "責務": { "_is_finite_number": "値が有限の数（int または float、bool を除く、float に変換できる）かを判定する" },
#   "処理": [
#     "_is_number で数値でなければ False を返す",
#     "math.isfinite を試す。float に変換できない巨大な int（例: 10**309）は OverflowError になるので、False を返す"
#   ],
#   "引数": { "value": "判定する値" },
#   "戻り値": { "ok": "数値で、かつ有限（inf・nan・巨大な int でない）なら True" },
#   "エラー": { "なし": "OverflowError は捕まえて False にする（呼び出し側で ValueError にするため）" },
#   "補足": ["inf・nan は math.isfinite で False になる"]
# }
def _is_finite_number(value: object) -> bool:
    if not _is_number(value):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


# 枢軸の絶対値がこの値未満なら、行列が特異として ValueError にする（極小だけを判定する）
_PIVOT_MIN = 1e-300


# JSON-like comment
# {
#   "責務": { "_solve": "正方行列の連立一次方程式を、部分ピボット付きガウス消去で解く" },
#   "処理": [
#     "各列で絶対値が最大の行を基準行に選び、上下の行を入れ替える",
#     "基準行の絶対値が _PIVOT_MIN（1e-300）未満なら、特異として ValueError にする",
#     "基準行より下の行から、その列を消す",
#     "最後に後退代入で解を求める"
#   ],
#   "引数": {
#     "matrix": "係数行列（n × n の二重リスト。書き換えられる）",
#     "rhs": "右辺（長さ n のリスト。書き換えられる）"
#   },
#   "戻り値": { "solution": "解（長さ n のリスト）" },
#   "エラー": { "ValueError": "枢軸が極小（_PIVOT_MIN 未満）で解けない場合" },
#   "副作用": "引数の matrix と rhs を書き換える",
#   "補足": [
#     "小さい ridge（例: 1e-13）で解ける行列を特異として拒否しないため、判定は極小の枢軸だけにする"
#   ]
# }
def _solve(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    size = len(rhs)
    for col in range(size):
        pivot_row = max(range(col, size), key=lambda r: abs(matrix[r][col]))
        if abs(matrix[pivot_row][col]) < _PIVOT_MIN:
            raise ValueError("回帰の行列が特異です")
        matrix[col], matrix[pivot_row] = matrix[pivot_row], matrix[col]
        rhs[col], rhs[pivot_row] = rhs[pivot_row], rhs[col]
        for row in range(col + 1, size):
            factor = matrix[row][col] / matrix[col][col]
            for k in range(col, size):
                matrix[row][k] -= factor * matrix[col][k]
            rhs[row] -= factor * rhs[col]
    solution = [0.0] * size
    for row in range(size - 1, -1, -1):
        tail = sum(matrix[row][k] * solution[k] for k in range(row + 1, size))
        solution[row] = (rhs[row] - tail) / matrix[row][row]
    return solution


# JSON-like comment
# {
#   "責務": { "learn_credits": "候補ごとの平均順位を、候補の部品の重みで説明するリッジ回帰を解き、部品ごとの成績を作る" },
#   "処理": [
#     "候補が空なら ValueError にする。ridge が数値（bool を除く）でない、0 以下、または有限でなければ ValueError にする（巨大な int も有限でないものとして ValueError）",
#     "候補名の集合と平均順位の名前の集合が一致しなければ、件数を含めて ValueError にする",
#     "平均順位が数値でない、または有限でない（巨大な int を含む）なら ValueError にする。OverflowError は出さない",
#     "各候補の重みを合計 1 に正規化し、行 = 候補、列 = 部品名（ソート順の全集合）の行列 X を作る（候補に無い部品は 0）",
#     "目的変数 y = 平均順位。X の列と y を平均で中心化する",
#     "b = (XᵀX + ridge·I)⁻¹ Xᵀy をガウス消去で解く",
#     "部品名から -b を返す（平均順位の係数の符号を反転し、高いほど良い成績にする）"
#   ],
#   "引数": {
#     "candidate_weights": "候補名から、その候補の部品ごとの重みへの辞書",
#     "average_ranks": "候補名から平均順位（小さいほど良い）への辞書",
#     "ridge": "リッジの係数（0 より大きい有限値）"
#   },
#   "戻り値": { "credits": "部品名から成績（float、高いほど良い）への辞書" },
#   "エラー": {
#     "ValueError": "候補が空、候補名の集合が一致しない（件数を含む）、ridge が数値でない・0 以下・有限でない、平均順位が数値でない・有限でない、重みが不正、または連立方程式の枢軸が極小で解けない場合"
#   },
#   "副作用": "なし（入力の辞書を変更しない）",
#   "補足": [
#     "係数は中心化の後に解くため、全部品に同じ値を足しても順位は変わらない（符号反転後の差だけが意味を持つ）",
#     "各候補の重みの和は 1 なので、中心化後の各行（候補）は部品の値の和が 0 になり、列どうしが一次従属である。よって XᵀX は必ず特異で、ridge は常に必要である",
#     "ridge が小さくても（例: 1e-13）特異として拒否せず、解けるかどうかは枢軸の大きさだけで判定する"
#   ]
# }
def learn_credits(
    candidate_weights: dict[str, dict[str, float]],
    average_ranks: dict[str, float],
    ridge: float = 1.0,
) -> dict[str, float]:
    if not candidate_weights:
        raise ValueError("候補が空です")
    if not _is_finite_number(ridge) or ridge <= 0:
        raise ValueError(f"ridge は 0 より大きい有限値である必要があります: {ridge!r}")
    if set(candidate_weights) != set(average_ranks):
        raise ValueError(
            "候補名と平均順位の名前が一致しません: "
            f"候補 {len(candidate_weights)} 件、平均順位 {len(average_ranks)} 件、"
            f"候補のみ={sorted(set(candidate_weights) - set(average_ranks))}, "
            f"平均順位のみ={sorted(set(average_ranks) - set(candidate_weights))}"
        )
    for name, rank in average_ranks.items():
        if not _is_number(rank):
            raise ValueError(f"平均順位は数値である必要があります: {name}={rank!r}")
        if not _is_finite_number(rank):
            raise ValueError(f"平均順位が有限の数ではありません: {name}={rank!r}")

    names = sorted(candidate_weights)
    parts = sorted({part for name in names for part in candidate_weights[name]})
    if not parts:
        raise ValueError("候補に部品がありません")
    rows = []
    for name in names:
        normalized = _normalize_candidate(name, candidate_weights[name])
        rows.append([normalized.get(part, 0.0) for part in parts])
    targets = [float(average_ranks[name]) for name in names]

    # 列と目的変数を平均で中心化する（切片の項を消すため）
    count = len(names)
    means = [sum(row[j] for row in rows) / count for j in range(len(parts))]
    centered = [[row[j] - means[j] for j in range(len(parts))] for row in rows]
    target_mean = sum(targets) / count
    centered_y = [y - target_mean for y in targets]

    # XᵀX + ridge·I と Xᵀy を作り、連立方程式を解く
    width = len(parts)
    gram = [[0.0] * width for _ in range(width)]
    moment = [0.0] * width
    for row, y in zip(centered, centered_y):
        for j in range(width):
            moment[j] += row[j] * y
            for k in range(width):
                gram[j][k] += row[j] * row[k]
    for j in range(width):
        gram[j][j] += ridge
    coefficients = _solve(gram, moment)

    # 平均順位の係数を符号反転し、高いほど良い成績にする
    return {part: -coefficients[j] for j, part in enumerate(parts)}
