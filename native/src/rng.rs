//! Python 側（src/mahjong/rng.py）と同じ結果になる乱数（SplitMix64）。
//!
//! 同じ定数・同じ手順にすること。差分検証（tests/test_native.py）で一致を確かめる。

/// 黄金比に由来する加算の定数
const GOLDEN_GAMMA: u64 = 0x9E37_79B9_7F4A_7C15;
/// 混ぜ合わせの定数 1
const MIX_1: u64 = 0xBF58_476D_1CE4_E5B9;
/// 混ぜ合わせの定数 2
const MIX_2: u64 = 0x94D0_49BB_1331_11EB;

/// 再現できる64ビットの乱数生成器。
///
/// フィールド:
/// - `state`: 内部の64ビットの状態（シードで初期化する）
///
/// 補足: 同じシードからは常に同じ列を返す。局ごとに1つ作って使う。
#[derive(Debug, Clone)]
pub struct SplitMix64 {
    state: u64,
}

impl SplitMix64 {
    /// シードから生成器を作る。
    pub fn new(seed: u64) -> Self {
        Self { state: seed }
    }

    /// 次の64ビットの乱数を返し、状態を進める。
    pub fn next_u64(&mut self) -> u64 {
        self.state = self.state.wrapping_add(GOLDEN_GAMMA);
        let mut z = self.state;
        z = (z ^ (z >> 30)).wrapping_mul(MIX_1);
        z = (z ^ (z >> 27)).wrapping_mul(MIX_2);
        z ^ (z >> 31)
    }

    /// 0 以上 `n` 未満の、偏りのない一様な整数を返す。
    ///
    /// 処理: 2^64 を n で割った余りを除いた上限（limit）を求め、生成値が limit 未満のときだけ
    /// n で割った余りを返す。そうでなければ引き直す。
    ///
    /// 引数: `n` は 1 以上の上限。0 を渡すと panic する（呼び出し側で防ぐ）。
    pub fn randbelow(&mut self, n: u64) -> u64 {
        assert!(n >= 1, "上限 n は 1 以上にする");
        let total: u128 = 1u128 << 64;
        let limit = total - (total % u128::from(n));
        loop {
            let value = u128::from(self.next_u64());
            if value < limit {
                return (value % u128::from(n)) as u64;
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::SplitMix64;

    /// Python の SplitMix64(0) の最初の3つの値（tests/test_native.py と同じ値）
    #[test]
    fn matches_python_reference_values() {
        let mut rng = SplitMix64::new(0);
        assert_eq!(rng.next_u64(), 0xE220_A839_7B1D_CDAF);
        assert_eq!(rng.next_u64(), 0x6E78_9E6A_A1B9_65F4);
        assert_eq!(rng.next_u64(), 0x06C4_5D18_8009_454F);
    }

    #[test]
    fn randbelow_stays_in_range() {
        let mut rng = SplitMix64::new(7);
        for n in 1..=200u64 {
            assert!(rng.randbelow(n) < n);
        }
    }
}
