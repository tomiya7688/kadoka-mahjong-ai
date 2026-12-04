"""小さな畳み込みネットワーク（CNN）で、デザインを変えた認識の正解率を測る。

前提: PyTorch が入っていること（この実験だけに必要。src/ の本体は使わない）。
評価は recognition_real.py と同じ: 片方のデザインで訓練し、もう一方で変形ありの絵を評価する。

比べる条件:
- 拡大なし: 訓練は変形だけ。
- 明暗と色の拡大: 訓練の画像を、確率で明暗の反転・色の入れ替え（RGBの順序）をする。
  riichi-black は riichi と明暗が反転しているため、この拡大で汎用性を上げられるかを見る。

使い方: python3 experiments/recognition_cnn.py <PNGのフォルダ>
"""

import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps
from torch import nn

import recognition_real as base

SIZE = 32
EPOCHS = 12
TRAIN_PER_KIND = 150
TEST_PER_KIND = 40
PERMS = [(0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)]


# JSON-like comment
# {
#   "責務": { "build_net": "34種を分類する小さな畳み込みネットワークを作る" },
#   "戻り値": { "net": "torch.nn.Module（入力は 3×32×32）" }
# }
def build_net() -> nn.Module:
    return nn.Sequential(
        nn.Conv2d(3, 32, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
        nn.Conv2d(32, 64, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
        nn.Conv2d(64, 128, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
        nn.Flatten(), nn.Linear(128 * 4 * 4, 128), nn.ReLU(), nn.Linear(128, 34),
    )


# JSON-like comment
# {
#   "責務": { "to_tensor": "PIL画像を 3×32×32 の配列にする（0〜1、平均0に近づける）" },
#   "引数": { "img": "PIL画像" },
#   "戻り値": { "arr": "float32 の配列" }
# }
def to_array(img) -> np.ndarray:
    arr = np.asarray(img.resize((SIZE, SIZE)), dtype=np.float32) / 255.0
    return arr.transpose(2, 0, 1) - 0.5


# JSON-like comment
# {
#   "責務": { "make_images": "変形つきの画像と正解の組を作る。拡大が真なら明暗と色を確率で変える" },
#   "引数": { "images": "種類 → 画像の辞書", "per_kind": "種類ごとの枚数", "seed": "乱数の種", "augment": "拡大をするか" },
#   "戻り値": { "X": "配列（枚数×3×32×32）", "y": "正解の配列" }
# }
def make_images(images: dict, per_kind: int, seed: int, augment: bool):
    rng = random.Random(seed)
    X, y = [], []
    for key, img in images.items():
        for _ in range(per_kind):
            out = base.perturb(img, rng)
            if augment:
                if rng.random() < 0.5:
                    out = ImageOps.invert(out)
                perm = PERMS[rng.randrange(len(PERMS))]
                out = out.split()
                out = [out[i] for i in perm]
                out = Image.merge("RGB", out)
            X.append(to_array(out))
            y.append(base.kind_of(key))
    return np.array(X, dtype=np.float32), np.array(y)


# JSON-like comment
# {
#   "責務": { "run": "訓練と評価を1回行い、変形ありの正解率と、訓練の時間を返す" },
#   "引数": { "train_images": "訓練の画像", "test_images": "評価の画像", "augment": "拡大をするか", "seed": "乱数の種" },
#   "戻り値": { "accuracy": "変形ありの正解率", "clean": "変形なしの正解率", "seconds": "訓練の時間" }
# }
def run(train_images: dict, test_images: dict, augment: bool, seed: int = 0) -> dict:
    torch.manual_seed(seed)
    X, y = make_images(train_images, TRAIN_PER_KIND, 11, augment)
    Xa, ya = make_images(test_images, TEST_PER_KIND, 23, False)
    Xc, yc = make_images(test_images, 1, 5, False)
    net = build_net()
    opt = torch.optim.Adam(net.parameters(), lr=1e-3)
    Xt, yt = torch.from_numpy(X), torch.from_numpy(y).long()
    start = time.perf_counter()
    for _ in range(EPOCHS):
        net.train()
        order = torch.randperm(len(yt))
        for i in range(0, len(order), 128):
            idx = order[i:i + 128]
            loss = nn.functional.cross_entropy(net(Xt[idx]), yt[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
    seconds = time.perf_counter() - start
    net.eval()
    with torch.no_grad():
        acc = float((net(torch.from_numpy(Xa)).argmax(1).numpy() == ya).mean())
        clean = float((net(torch.from_numpy(Xc)).argmax(1).numpy() == yc).mean())
    return {"accuracy": acc, "clean": clean, "seconds": seconds}


# JSON-like comment
# {
#   "責務": { "main": "拡大なし・拡大ありを、2つのデザインの組み合わせで比べて表示する" },
#   "引数": { "argv": "コマンドライン引数（PNGのフォルダ）" },
#   "戻り値": { "status": "正常なら0" }
# }
def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    designs = base.load_designs(Path(argv[1]))
    for augment in (False, True):
        label = "明暗と色の拡大あり" if augment else "拡大なし"
        for tr, te in [("riichi", "riichi-black"), ("riichi-black", "riichi")]:
            r = run(designs[tr], designs[te], augment)
            print(f"CNN / {label} / 訓練 {tr} → 評価 {te}: 変形あり {r['accuracy']:.3f}、"
                  f"そのまま {r['clean']:.3f}、訓練 {r['seconds']:.0f} 秒", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
