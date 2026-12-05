"""色相を変えた訓練の効果が、乱数の種を変えても残るかを確かめる。

注意: 評価のゲームの絵は、前の実験で結果を見ている（開発用）。
前提: PyTorch と numpy と Pillow が入っていること（この実験だけに必要）。

やり方: 乱数の種のずらし（0、100、200）ごとに、データの乱数・モデルの初期値を変えて、通常と色相変化の幾何平均の正解率を測る。
構成は幾何平均（MLP は1つの種、softmax、CNN）。

使い方: python3 experiments/recognition_color_seeds.py <PNGのフォルダ> <ゲームの絵のフォルダ>
"""

import statistics
import sys
from pathlib import Path

import recognition_calibration as calib
import recognition_color as color
import recognition_combo as combo
import recognition_real as base

OFFSETS = (0, 100, 200)


# JSON-like comment
# {
#   "責務": { "accuracy_for": "1つの訓練の組・変形・乱数の種のずらしで、幾何平均の正解率を求める" },
#   "引数": { "train_dicts": "訓練のデザインの画像の辞書の並び", "game": "評価の画像", "perturb": "使う変形", "offset": "乱数の種のずらし" },
#   "戻り値": { "acc": "幾何平均の正解率" }
# }
def accuracy_for(train_dicts: list, game: dict, perturb, offset: int) -> float:
    base.perturb = perturb
    try:
        test, y_test, _, _ = combo.member_probs(train_dicts, game, offset=offset)
    finally:
        base.perturb = color.ORIGINAL_PERTURB
    probs = combo.geometric_mean([test["mlp"], test["softmax"], test["cnn"]])
    return calib.calibration_report(probs, y_test)["正解率"]


# JSON-like comment
# {
#   "責務": { "main": "3つの訓練の組、3つの乱数の種のずらしで、通常と色相変化の平均と差を表示する" },
#   "引数": { "argv": "コマンドライン引数（[1] 2つのデザインのフォルダ、[2] ゲームの絵のフォルダ）" },
#   "戻り値": { "status": "正常なら0" }
# }
def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    designs = base.load_designs(Path(argv[1]))
    game = combo.load_game(Path(argv[2]))
    combo.MLP_SEEDS = (0,)
    groups = [
        ("riichi", [designs["riichi"]]),
        ("riichi-black", [designs["riichi-black"]]),
        ("両方", [designs["riichi"], designs["riichi-black"]]),
    ]
    for name, train_dicts in groups:
        normal = [accuracy_for(train_dicts, game, color.ORIGINAL_PERTURB, o) for o in OFFSETS]
        hued = [accuracy_for(train_dicts, game, color.hue_perturb, o) for o in OFFSETS]
        diffs = [h - n for h, n in zip(hued, normal)]
        print(f"訓練 {name}: 通常 {[round(v, 3) for v in normal]} 平均 {statistics.mean(normal):.3f}", flush=True)
        print(f"訓練 {name}: 色相 {[round(v, 3) for v in hued]} 平均 {statistics.mean(hued):.3f}", flush=True)
        print(f"訓練 {name}: 差 {[round(v, 3) for v in diffs]} 平均 {statistics.mean(diffs):+.3f} "
              f"標準偏差 {statistics.pstdev(diffs):.3f}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
