"""CNN（学習量を増やした版）と、MLP（HOG）の予測確率の平均（アンサンブル）を、デザインを変えた評価で比べる。

前提: PyTorch が入っていること（この実験だけに必要）。
評価の画像は recognition_real.py と recognition_cnn.py と同じ（同じ乱数の使い方で作るので、正解の列も一致する）。

比べるもの（変形ありの正解率）:
- MLP（HOG、訓練は種類ごとに100枚）
- CNN（画素、明暗と色の拡大あり、12回から30回へ増やし、訓練は種類ごとに300枚）
- アンサンブル（2つの予測確率の平均）

使い方: python3 experiments/recognition_ensemble.py <PNGのフォルダ>
"""

import sys
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps
from torch import nn

import recognition_cnn as cnn
import recognition_real as base

CNN_EPOCHS = 30
CNN_PER_KIND = 300
MLP_PER_KIND = 100
TEST_PER_KIND = 40


# JSON-like comment
# {
#   "責務": { "cnn_probs": "学習したCNNで、評価の画像の予測確率（枚数×34）を求める" },
#   "引数": { "train_images": "訓練の画像", "test_images": "評価の画像", "seed": "乱数の種" },
#   "戻り値": { "probs": "予測確率の配列", "y": "正解の配列" }
# }
def cnn_probs(train_images: dict, test_images: dict, seed: int = 0):
    torch.manual_seed(seed)
    X, y = cnn.make_images(train_images, CNN_PER_KIND, 11, True)
    Xa, ya = cnn.make_images(test_images, TEST_PER_KIND, 23, False)
    net = cnn.build_net()
    opt = torch.optim.Adam(net.parameters(), lr=1e-3)
    Xt, yt = torch.from_numpy(X), torch.from_numpy(y).long()
    for _ in range(CNN_EPOCHS):
        net.train()
        order = torch.randperm(len(yt))
        for i in range(0, len(order), 128):
            idx = order[i:i + 128]
            loss = nn.functional.cross_entropy(net(Xt[idx]), yt[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
    net.eval()
    with torch.no_grad():
        probs = torch.softmax(net(torch.from_numpy(Xa)), dim=1).numpy()
    return probs, ya


# JSON-like comment
# {
#   "責務": { "mlp_probs": "学習したMLP（HOG）で、評価の画像の予測確率（枚数×34）を求める" },
#   "引数": { "train_images": "訓練の画像", "test_images": "評価の画像" },
#   "戻り値": { "probs": "予測確率の配列", "y": "正解の配列" }
# }
def mlp_probs(train_images: dict, test_images: dict):
    X, y = base.make_set(train_images, MLP_PER_KIND, 11, "hog")
    Xa, ya = base.make_set(test_images, TEST_PER_KIND, 23, "hog")
    W1, b1, W2, b2 = base.train_mlp(X, y)
    logits = np.maximum(Xa @ W1 + b1, 0.0) @ W2 + b2
    logits -= logits.max(axis=1, keepdims=True)
    probs = np.exp(logits)
    probs /= probs.sum(axis=1, keepdims=True)
    return probs, ya


# JSON-like comment
# {
#   "責務": { "main": "2つのデザインの組み合わせで、MLP・CNN・アンサンブルの正解率を表示する" },
#   "引数": { "argv": "コマンドライン引数（PNGのフォルダ）" },
#   "戻り値": { "status": "正常なら0" }
# }
def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    designs = base.load_designs(Path(argv[1]))
    for tr, te in [("riichi", "riichi-black"), ("riichi-black", "riichi")]:
        start = time.perf_counter()
        p_mlp, y_mlp = mlp_probs(designs[tr], designs[te])
        p_cnn, y_cnn = cnn_probs(designs[tr], designs[te])
        assert np.array_equal(y_mlp, y_cnn), "評価の画像の正解がそろっていない"
        acc_mlp = float(np.mean(p_mlp.argmax(1) == y_mlp))
        acc_cnn = float(np.mean(p_cnn.argmax(1) == y_cnn))
        acc_ens = float(np.mean(((p_mlp + p_cnn) / 2).argmax(1) == y_cnn))
        print(f"訓練 {tr} → 評価 {te}: MLP {acc_mlp:.3f}、CNN（30回）{acc_cnn:.3f}、"
              f"アンサンブル {acc_ens:.3f}（{time.perf_counter() - start:.0f} 秒）", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
