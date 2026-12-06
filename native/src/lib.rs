//! 麻雀AIの対局の核（Rust）。
//!
//! 設計: docs/features/native-core.md、ADR-0014。
//! Python からは `mahjong_native` として呼ぶ（feature `python` を有効にしてビルドする）。

pub mod agari;
pub mod rng;
pub mod wall;

#[cfg(feature = "python")]
mod py {
    use pyo3::prelude::*;

    /// 牌山を作る（Python から）。
    #[pyfunction]
    #[pyo3(signature = (seed, red_fives=true))]
    fn build_wall(seed: u64, red_fives: bool) -> Vec<u8> {
        crate::wall::build_wall(seed, red_fives)
    }

    /// 和了形かを判定する（Python から）。
    #[pyfunction]
    fn is_agari(counts: Vec<u8>) -> bool {
        crate::agari::is_agari(&counts)
    }

    /// Python に公開するモジュール `mahjong_native`。
    #[pymodule]
    fn mahjong_native(m: &Bound<'_, PyModule>) -> PyResult<()> {
        m.add_function(wrap_pyfunction!(build_wall, m)?)?;
        m.add_function(wrap_pyfunction!(is_agari, m)?)?;
        Ok(())
    }
}
