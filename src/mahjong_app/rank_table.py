"""AI の名前ごとの平均順位（average_ranks の結果）を、人が読める表の文字列にする純粋関数を置く。

表は平均順位の小さい順に並べ、同点は名前の昇順で並べる。
設計: docs/features/ai-league.md
"""


# JSON-like comment
# {
#   "責務": { "format_rank_table": "名前ごとの平均順位の辞書を、表示用の複数行の文字列にする" },
#   "処理": [
#     "辞書が空なら『（記録がありません）』の1行を返す",
#     "平均順位の小さい順、同点は名前の昇順に並べる",
#     "先頭行にヘッダ『順位  名前  平均』を置き、続けて1件1行『名前  平均（小数2桁）』を並べる",
#     "行は改行で連結し、末尾に改行は付けない"
#   ],
#   "引数": { "averages": "AI の名前から平均順位（float、1が1位）への辞書" },
#   "戻り値": { "table": "表示用の文字列。空の辞書なら『（記録がありません）』" },
#   "補足": [
#     "純粋関数で、入力の辞書を書き換えない",
#     "平均順位は小数2桁で丸めて表示する（内部の値は変えない）"
#   ]
# }
def format_rank_table(averages: dict[str, float]) -> str:
    # 記録が無ければ、その旨の1行だけを返す
    if not averages:
        return "（記録がありません）"

    # 平均順位の小さい順、同点は名前の昇順に並べる
    ordered = sorted(averages.items(), key=lambda item: (item[1], item[0]))

    # ヘッダの後に、名前と平均（小数2桁）の行を1件ずつ並べる
    lines = ["順位  名前  平均"]
    for name, average in ordered:
        lines.append(f"{name}  {average:.2f}")
    return "\n".join(lines)
