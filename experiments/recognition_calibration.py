"""認識の確信度が正しいかを測り、線の太さを変えた訓練画像で誤りが減るかを比べる。

前提: PyTorch と numpy と Pillow が入っていること（この実験だけに必要）。

測るもの（評価はゲームの牌の絵。訓練は riichi、riichi-black、両方）:
- 正解率、正解のときと誤りのときの平均確信度
- 誤りのうち、確信度が 0.9 を超えた割合（自信をもって誤った割合）
- 較正の誤差（ECE、10区間）
- 閾値（0.5、0.7、0.9）で「不明」を返したときの、採用率と採用分の正解率

比べるもの:
- 通常の訓練（既存の変形）
- 線の太さの変化を加えた訓練（最小・最大のフィルタを確率的に当てる）

使い方: python3 experiments/recognition_calibration.py <PNGのフォルダ> <ゲームの絵のフォルダ>
"""

import random
import sys
from pathlib import Path

import numpy as np
from PIL import ImageFilter

import recognition_combo as combo
import recognition_real as base

ORIGINAL_PERTURB = base.perturb
THRESHOLDS = (0.5, 0.7, 0.9)
BINS = 10


# JSON-like comment
# {
#   "責務": { "stroke_perturb": "既存の変形のあとに、確率的に線を太くまたは細くする（絵の線の太さの違いに備える）" },
#   "引数": { "img": "元の画像", "rng": "乱数の源" },
#   "戻り値": { "out": "変形後の画像" }
# }
def stroke_perturb(img, rng: random.Random):
    out = ORIGINAL_PERTURB(img, rng)
    roll = rng.random()
    if roll < 0.25:
        out = out.filter(ImageFilter.MaxFilter(3))
    elif roll < 0.5:
        out = out.filter(ImageFilter.MinFilter(3))
    return out


# JSON-like comment
# {
#   "責務": { "calibration_report": "予測確率と正解から、正解率、確信度、ECE、閾値ごとの採用率と採用分の正解率を表示用の辞書にする" },
#   "引数": { "probs": "予測確率（枚数×34）", "y": "正解" },
#   "戻り値": { "stats": "測定値の辞書" }
# }
def calibration_report(probs: np.ndarray, y: np.ndarray) -> dict:
    pred = probs.argmax(1)
    conf = probs.max(1)
    correct = pred == y
    edges = np.linspace(0.0, 1.0, BINS + 1)
    ece = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (conf > lo) & (conf <= hi)
        if m.any():
            ece += m.mean() * abs(correct[m].mean() - conf[m].mean())
    wrong = ~correct
    stats = {
        "正解率": float(correct.mean()),
        "正解時の確信度": float(conf[correct].mean()) if correct.any() else 0.0,
        "誤り時の確信度": float(conf[wrong].mean()) if wrong.any() else 0.0,
        "誤りのうち確信度0.9超": float((conf[wrong] > 0.9).mean()) if wrong.any() else 0.0,
        "ECE": float(ece),
    }
    for t in THRESHOLDS:
        accepted = conf >= t
        stats[f"閾値{t}の採用率"] = float(accepted.mean())
        stats[f"閾値{t}の採用分の正解率"] = float(correct[accepted].mean()) if accepted.any() else 0.0
    return stats


# JSON-like comment
# {
#   "責務": { "run_group": "1つの訓練の組で、通常の訓練と線の太さを変えた訓練のそれぞれの測定を表示する" },
#   "引数": { "name": "訓練の組の名前", "train_dicts": "訓練のデザインの画像の辞書の並び", "game": "評価の画像（ゲームの絵）" },
#   "戻り値": { "none": "表示だけを行う" }
# }
def run_group(name: str, train_dicts: list, game: dict) -> None:
    for label, perturb in (("通常", ORIGINAL_PERTURB), ("線の太さ変化あり", stroke_perturb)):
        base.perturb = perturb
        test, y_test, _, _ = combo.member_probs(train_dicts, game)
        base.perturb = ORIGINAL_PERTURB
        members = [test["mlp"], test["softmax"], test["cnn"]]
        probs = combo.geometric_mean(members)
        stats = calibration_report(probs, y_test)
        print(f"訓練 {name}（{label}）、幾何平均:", flush=True)
        for key, value in stats.items():
            print(f"  {key:<24} {value:.3f}", flush=True)
        for member in ("mlp", "cnn"):
            print(f"  （{member} 単独の正解率 {float(np.mean(test[member].argmax(1) == y_test)):.3f}）", flush=True)


# JSON-like comment
# {
#   "責務": { "main": "3つの訓練の組で、通常と線の太さ変化の測定を表示する" },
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
