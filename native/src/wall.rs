//! 牌の番号と牌山（Python 側 src/mahjong/wall.py と同じ規則）。
//!
//! 牌の番号は 0〜33 が種類、34〜36 が赤い5（5m・5p・5s）。

use crate::rng::SplitMix64;

/// 牌の種類の数（萬子・筒子・索子の9種ずつと字牌7種）
pub const KIND_COUNT: u8 = 34;
/// 同じ種類の枚数
pub const COPIES_PER_KIND: usize = 4;
/// 山の枚数（136枚）
pub const WALL_SIZE: usize = KIND_COUNT as usize * COPIES_PER_KIND;
/// 赤い5の種類（5m・5p・5s の番号）
pub const RED_FIVE_KINDS: [u8; 3] = [4, 13, 22];
/// 赤い牌の番号の先頭（34 から 36）
pub const RED_TILE_BASE: u8 = 34;

/// 牌山を作る。
///
/// 処理: 34種類を4枚ずつ並べ、`red_fives` なら各種類の1枚目を赤い牌にする。
/// 次に、後ろから Fisher-Yates で並べ替える（乱数はシードから作る）。
///
/// 引数: `seed` は牌山を決めるシード、`red_fives` は赤い5を使うか。
/// 戻り値: 先頭から順に引く牌の番号の列（136枚）。
pub fn build_wall(seed: u64, red_fives: bool) -> Vec<u8> {
    let mut tiles: Vec<u8> = (0..KIND_COUNT)
        .flat_map(|kind| std::iter::repeat(kind).take(COPIES_PER_KIND))
        .collect();
    if red_fives {
        for (index, &kind) in RED_FIVE_KINDS.iter().enumerate() {
            // 種類の1枚目を赤い牌にする
            if let Some(position) = tiles.iter().position(|&tile| tile == kind) {
                tiles[position] = RED_TILE_BASE + index as u8;
            }
        }
    }
    let mut rng = SplitMix64::new(seed);
    for index in (1..tiles.len()).rev() {
        let other = rng.randbelow(index as u64 + 1) as usize;
        tiles.swap(index, other);
    }
    tiles
}

/// 赤い牌の番号を、牌の種類に戻す。
pub fn tile_kind(tile: u8) -> u8 {
    match tile {
        34 => 4,
        35 => 13,
        36 => 22,
        other => other,
    }
}

#[cfg(test)]
mod tests {
    use super::{build_wall, tile_kind, WALL_SIZE};

    #[test]
    fn wall_has_136_tiles_and_three_reds_when_enabled() {
        let wall = build_wall(1, true);
        assert_eq!(wall.len(), WALL_SIZE);
        assert_eq!(
            wall.iter()
                .filter(|&&tile| (34..37).contains(&tile))
                .count(),
            3
        );
    }

    #[test]
    fn no_reds_when_disabled() {
        let wall = build_wall(1, false);
        assert!(wall.iter().all(|&tile| tile < 34));
    }

    #[test]
    fn red_tile_maps_back_to_its_kind() {
        assert_eq!(tile_kind(34), 4);
        assert_eq!(tile_kind(36), 22);
        assert_eq!(tile_kind(10), 10);
    }
}
