"""Python と Rust（native/）で同じ結果になる乱数。

方式: SplitMix64（64ビットの状態を1つ持つ）と、棄却法による一様な整数。
剰余だけで割ると偏るため、生成値が上限未満になるまで引き直す。
Rust 側の native/src/rng.rs と、同じ定数・同じ手順にすること（差分検証で確かめる）。
"""

# 64ビットの mask
MASK64 = (1 << 64) - 1
# SplitMix64 の加算の定数（黄金比に由来する）
GOLDEN_GAMMA = 0x9E3779B97F4A7C15
# SplitMix64 の混ぜ合わせの定数
MIX_1 = 0xBF58476D1CE4E5B9
MIX_2 = 0x94D049BB133111EB


class SplitMix64:
    # JSON-like comment
    # {
    #   "責務": { "SplitMix64": "シードから作る、再現できる64ビットの乱数生成器" },
    #   "フィールド": { "state": "内部の64ビットの状態（シードで初期化する）" },
    #   "補足": ["同じシードからは、常に同じ列を返す", "生成器は、局ごとに1つ作って使う"]
    # }
    def __init__(self, seed: int) -> None:
        self.state = seed & MASK64

    # JSON-like comment
    # {
    #   "責務": { "next_u64": "次の64ビットの乱数を返し、状態を進める" },
    #   "処理": ["状態に黄金比の定数を足す", "混ぜ合わせて返す"],
    #   "戻り値": { "value": "0 以上 2^64 未満の整数" }
    # }
    def next_u64(self) -> int:
        self.state = (self.state + GOLDEN_GAMMA) & MASK64
        z = self.state
        z = ((z ^ (z >> 30)) * MIX_1) & MASK64
        z = ((z ^ (z >> 27)) * MIX_2) & MASK64
        return z ^ (z >> 31)

    # JSON-like comment
    # {
    #   "責務": { "randbelow": "0 以上 n 未満の、偏りのない一様な整数を返す" },
    #   "処理": [
    #     "2^64 を n で割った余りを取り、上限（limit）を求める",
    #     "生成値が limit 未満なら、n で割った余りを返す",
    #     "そうでなければ引き直す（剰余だけだと小さい値に偏るため）"
    #   ],
    #   "引数": { "n": "1 以上の上限" },
    #   "戻り値": { "value": "0 以上 n 未満の整数" },
    #   "エラー": { "ValueError": "n が 1 未満" }
    # }
    def randbelow(self, n: int) -> int:
        if n < 1:
            raise ValueError("上限 n は 1 以上にする")
        limit = (1 << 64) - ((1 << 64) % n)
        while True:
            value = self.next_u64()
            if value < limit:
                return value % n
