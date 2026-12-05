"""訓練の絵の色（色相）を変えると、別のデザインの絵での正解率が上がるかを比べる。

注意: 評価のゲームの絵は、前の実験で結果を見ている（開発用）。ここでの改善は、未知の絵への一般化として割り引いて読む。
前提: PyTorch と numpy と Pillow が入っていること（この実験だけに必要）。

比べるもの（構成は幾何平均: MLP（1つの種）、softmax、CNN）:
- 通常の訓練（既存の変形）
- 色相を変えた訓練（既存の変形のあとに、確率的に色相を回す）

使い方: python3 experiments/recognition_color.py <PNGのフォルダ> <ゲームの絵のフォルダ>
"""

import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image

import recognition_calibration as calib
import recognition_combo as combo
import recognition_real as base

ORIGINAL_PERTURB = base.perturb


# JSON-like comment
# {
#   "責務": { "hue_perturb": "既存の変形のあとに、確率的に色相を回す（絵の色の違いに備える）" },
#   "引数": { "img": "元の画像", "rng": "乱数の源" },
#   "戻り値": { "out": "変形後の画像" }
# }
def hue_perturb(img, rng: random.Random):
    out = ORIGINAL_PERTURB(img, rng)
    if rng.random() < 0.5:
        return out
    shift = int(rng.uniform(-40, 40)) % 256
    hsv = np.array(out.convert("HSV"), dtype=np.uint8)
    hsv[..., 0] = (hsv[..., 0].astype(np.int32) + shift) % 256
    return Image.fromarray(hsv, "HSV").convert("RGB")


# JSON-like comment
# {
#   "責務": { "run_group": "1つの訓練の組で、通常と色相変化の幾何平均の正解率を表示する" },
#   "引数": { "name": "訓練の組の名前", "train_dicts": "訓練のデザインの画像の辞書の並び", "game": "評価の画像（ゲームの絵）" },
#   "戻り値": { "none": "表示だけを行う" }
# }
def run_group(name: str, train_dicts: list, game: dict) -> None:
    for label, perturb in (("通常", ORIGINAL_PERTURB), ("色相変化あり", hue_perturb)):
        base.perturb = perturb
        test, y_test, _, _ = combo.member_probs(train_dicts, game)
        base.perturb = ORIGINAL_PERTURB
        probs = combo.geometric_mean([test["mlp"], test["softmax"], test["cnn"]])
        print(f"訓練 {name}（{label}）: 幾何平均 {calib.calibration_report(probs, y_test)['正解率']:.3f}", flush=True)


# JSON-like comment
# {
#   "責務": { "main": "3つの訓練の組で、通常と色相変化の結果を表示する" },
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
        run_group(name, train_dicts, game)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
