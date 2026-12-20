"""学習の候補（重みの組）にリーグ登録用の AI 名を付ける。

候補の世代と番号から、`gen{generation:03d}-c{index:03d}` の形式の名前だけを作る純粋関数を置く。
ファイルや台帳は読まず、副作用はない。
"""


# JSON-like comment
# {
#   "責務": { "candidate_name": "学習の候補（世代と番号）からリーグ登録用の AI 名を作る" },
#   "処理": [
#     "generation と index が bool ではない 0 以上の整数か確かめる",
#     "条件を満たさなければ ValueError を出す",
#     "gen{generation:03d}-c{index:03d} の形式の文字列を返す"
#   ],
#   "引数": {
#     "generation": "学習の世代（0 以上の整数）",
#     "index": "世代内の候補の番号（0 以上の整数）"
#   },
#   "戻り値": { "name": "例: generation=2, index=7 なら \"gen002-c007\"" },
#   "エラー": {
#     "ValueError": "generation または index が 0 以上の整数でない（bool、負数、文字列を含む）"
#   },
#   "補足": "3桁を超える値は桁数が増えるだけで、切り詰めはしない"
# }
def candidate_name(generation: int, index: int) -> str:
    # bool は int の部分型なので、先に明示的に拒否する。
    for label, value in (("generation", generation), ("index", index)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} は整数である必要があります: {value!r}")
        if value < 0:
            raise ValueError(f"{label} は 0 以上である必要があります: {value!r}")
    return f"gen{generation:03d}-c{index:03d}"
