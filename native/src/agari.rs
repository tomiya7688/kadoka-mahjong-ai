//! 和了形（4面子1雀頭、または七対子）の判定（Python 側 src/mahjong/agari.py と同じ規則）。
//!
//! 手牌は、牌の種類ごとの枚数の列（長さ34）で受け取る。副露は含めない。

use crate::wall::KIND_COUNT;

/// 和了に必要な手牌の枚数
pub const AGARI_TILE_COUNT: u32 = 14;

/// 和了形かを判定する。
///
/// 処理: 枚数が14枚でなければ偽。七対子なら真。雀頭を1つずつ試し、残りが面子だけなら真。
///
/// 引数: `counts` は種類ごとの枚数（長さ34）。
/// 戻り値: 和了形なら真。
pub fn is_agari(counts: &[u8]) -> bool {
    if counts.len() != KIND_COUNT as usize {
        return false;
    }
    let total: u32 = counts.iter().map(|&count| u32::from(count)).sum();
    if total != AGARI_TILE_COUNT {
        return false;
    }
    if is_chiitoi(counts) {
        return true;
    }
    let mut work = counts.to_vec();
    for kind in 0..work.len() {
        if work[kind] >= 2 {
            work[kind] -= 2;
            let ok = melds_only(&mut work);
            work[kind] += 2;
            if ok {
                return true;
            }
        }
    }
    false
}

/// 七対子の形か（異なる7種類が、それぞれちょうど2枚）。
fn is_chiitoi(counts: &[u8]) -> bool {
    let pairs = counts.iter().filter(|&&count| count == 2).count();
    let others = counts
        .iter()
        .filter(|&&count| count != 0 && count != 2)
        .count();
    pairs == 7 && others == 0
}

/// 残りの牌が、刻子と順子だけで全て作れるかを調べる（作業用の配列を一時的に変える）。
fn melds_only(work: &mut [u8]) -> bool {
    let first = match work.iter().position(|&count| count > 0) {
        Some(kind) => kind,
        None => return true,
    };
    if work[first] >= 3 {
        work[first] -= 3;
        let ok = melds_only(work);
        work[first] += 3;
        if ok {
            return true;
        }
    }
    let kind = first as u8;
    let is_suit = first < 27;
    if is_suit && kind % 9 <= 6 && work[first + 1] > 0 && work[first + 2] > 0 {
        work[first] -= 1;
        work[first + 1] -= 1;
        work[first + 2] -= 1;
        let ok = melds_only(work);
        work[first] += 1;
        work[first + 1] += 1;
        work[first + 2] += 1;
        if ok {
            return true;
        }
    }
    false
}

#[cfg(test)]
mod tests {
    use super::is_agari;

    fn counts_of(tiles: &[usize]) -> Vec<u8> {
        let mut counts = vec![0u8; 34];
        for &kind in tiles {
            counts[kind] += 1;
        }
        counts
    }

    #[test]
    fn standard_hand_is_agari() {
        // 123m 456m 789m 111p 22p
        let counts = counts_of(&[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 9, 10, 10]);
        assert!(is_agari(&counts));
    }

    #[test]
    fn seven_pairs_is_agari() {
        // 11m 22m 33m 44m 55m 66m 77m
        let counts = counts_of(&[0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6]);
        assert!(is_agari(&counts));
    }

    #[test]
    fn wrong_count_is_not_agari() {
        let counts = counts_of(&[0, 1, 2]);
        assert!(!is_agari(&counts));
    }

    #[test]
    fn near_miss_is_not_agari() {
        // 1m1m 3m 5m 7m 9m 1p 3p 5p 7p 9p 1s 3s 5s（14枚）は、面子が作れないので和了でない
        let counts = counts_of(&[0, 0, 2, 4, 6, 8, 9, 11, 13, 15, 17, 18, 20, 22]);
        assert!(!is_agari(&counts));
    }
}
