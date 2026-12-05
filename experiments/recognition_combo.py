"""認識手法を組み合わせた場合の正解率を、デザインを変えた評価で比べる。

前提: PyTorch と numpy と Pillow が入っていること（この実験だけに必要）。

構成員（それぞれ、評価の画像の予測確率を出す）:
- MLP（HOG）を乱数の種を変えて3回学習したもの（平均する）
- 線形の softmax（HOG）
- CNN（画素、明暗と色の拡大あり、30回、種類ごとに300枚）

組み合わせ:
- 全部の部分集合を、同じ重みの平均で比べる
- 重み付き平均の CNN の重みを、訓練のデザインの中だけの検証データで選ぶ（評価のデザインは選びに使わない）

使い方: python3 experiments/recognition_combo.py <PNGのフォルダ>
"""

import itertools
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

import recognition_cnn as cnn
import recognition_real as base

CNN_EPOCHS = 30
CNN_PER_KIND = 300
MLP_PER_KIND = 100
MLP_SEEDS = (0, 1, 2)
VALID_PER_KIND = 40
TEST_PER_KIND = 40
CNN_WEIGHTS = (0.0, 0.25, 0.5, 0.75, 1.0)


# JSON-like comment
# {
#   "責務": { "softmax_head": "HOG の特徴に線形の softmax を学習し、画像の予測確率を求める" },
#   "引数": { "X": "訓練の特徴（枚数×次元）", "y": "正解（枚数）", "Xa": "予測する特徴" },
#   "戻り値": { "probs": "予測確率（枚数×34）" }
# }
def softmax_head(X: np.ndarray, y: np.ndarray, Xa: np.ndarray) -> np.ndarray:
    W = base.train_softmax(X, y)
    Xb = np.hstack([Xa, np.ones((Xa.shape[0], 1))])
    return softmax_rows(Xb @ W)


# JSON-like comment
# {
#   "責務": { "softmax_rows": "行ごとの値を softmax で確率にする" },
#   "引数": { "logits": "スコア（枚数×34）" },
#   "戻り値": { "probs": "確率（枚数×34、各行の和は1）" }
# }
def softmax_rows(logits: np.ndarray) -> np.ndarray:
    z = logits - logits.max(axis=1, keepdims=True)
    p = np.exp(z)
    return p / p.sum(axis=1, keepdims=True)


# JSON-like comment
# {
#   "責務": { "mlp_head": "HOG の特徴に MLP を学習し、乱数の種ごとの予測確率の平均を求める" },
#   "引数": { "X": "訓練の特徴", "y": "正解", "Xa": "予測する特徴" },
#   "戻り値": { "probs": "予測確率の平均（枚数×34）" }
# }
def mlp_head(X: np.ndarray, y: np.ndarray, Xa: np.ndarray) -> np.ndarray:
    total = np.zeros((len(Xa), 34))
    for seed in MLP_SEEDS:
        W1, b1, W2, b2 = base.train_mlp(X, y, seed=seed)
        logits = np.maximum(Xa @ W1 + b1, 0.0) @ W2 + b2
        total += softmax_rows(logits)
    return total / len(MLP_SEEDS)


# JSON-like comment
# {
#   "責務": { "cnn_head": "画素の CNN を学習し、予測確率を求める（明暗と色の拡大あり）" },
#   "引数": { "train_images": "訓練の画像", "test_images": "予測する画像の辞書", "seed": "乱数の種" },
#   "戻り値": { "probs": "予測確率（枚数×34）", "y": "正解の配列" }
# }
def cnn_head(train_images: dict, test_images: dict, seed: int = 0):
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
#   "責務": { "member_probs": "1つの方向（訓練のデザイン → 評価のデザイン）で、構成員ごとの予測確率を求める" },
#   "引数": {
#     "train_images": "訓練のデザインの画像",
#     "eval_images": "評価のデザインの画像",
#     "seed_valid": "検証データの乱数の種（訓練のデザインの中だけで作る）"
#   },
#   "戻り値": {
#     "test": "評価の構成員ごとの予測確率の辞書（キーは名前）",
#     "y_test": "評価の正解",
#     "valid": "検証の構成員ごとの予測確率の辞書",
#     "y_valid": "検証の正解"
#   }
# }
def member_probs(train_images: dict, eval_images: dict):
    X, y = base.make_set(train_images, MLP_PER_KIND, 11, "hog")
    Xt, yt = base.make_set(eval_images, TEST_PER_KIND, 23, "hog")
    Xv, yv = base.make_set(train_images, VALID_PER_KIND, 37, "hog")
    test = {"mlp": mlp_head(X, y, Xt), "softmax": softmax_head(X, y, Xt)}
    valid = {"mlp": mlp_head(X, y, Xv), "softmax": softmax_head(X, y, Xv)}
    test["cnn"], y_test = cnn_head(train_images, eval_images)
    valid["cnn"], y_valid = cnn_head(train_images, train_images, seed=1)
    return test, y_test, valid, y_valid


# JSON-like comment
# {
#   "責務": { "accuracy": "予測確率の平均の正解率を求める" },
#   "引数": { "probs": "予測確率の配列（枚数×34）", "y": "正解の配列" },
#   "戻り値": { "acc": "正解率（0〜1）" }
# }
def accuracy(probs: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean(probs.argmax(1) == y))


# JSON-like comment
# {
#   "責務": { "subsets_table": "構成員の全部の部分集合を、同じ重みの平均で評価し、正解率の表を返す" },
#   "引数": { "probs": "構成員名から予測確率への辞書", "y": "正解" },
#   "戻り値": { "rows": "（構成員の名前の並び, 正解率）の一覧（正解率の高い順）" }
# }
def subsets_table(probs: dict, y: np.ndarray) -> list:
    names = list(probs)
    rows = []
    for size in range(1, len(names) + 1):
        for combo in itertools.combinations(names, size):
            mean = sum(probs[n] for n in combo) / len(combo)
            rows.append(("+".join(combo), accuracy(mean, y)))
    return sorted(rows, key=lambda r: -r[1])


# JSON-like comment
# {
#   "責務": { "geometric_mean": "構成員の予測確率の幾何平均（対数の平均）を、正規化して返す" },
#   "引数": { "members": "予測確率の配列の並び" },
#   "戻り値": { "probs": "幾何平均の確率（枚数×34、各行の和は1）" }
# }
def geometric_mean(members: list) -> np.ndarray:
    logp = sum(np.log(np.clip(m, 1e-12, 1.0)) for m in members) / len(members)
    return softmax_rows(logp)


# JSON-like comment
# {
#   "責務": { "confidence_gate": "各画像で、最も確信の高い構成員の予測確率をそのまま使う" },
#   "引数": { "members": "予測確率の配列の並び" },
#   "戻り値": { "probs": "選んだ予測確率（枚数×34）" }
# }
def confidence_gate(members: list) -> np.ndarray:
    stack = np.stack(members)
    best = stack.max(axis=2).argmax(axis=0)
    return stack[best, np.arange(stack.shape[1])]


# JSON-like comment
# {
#   "責務": { "pick_weight": "検証データで、CNN の重み（残りは MLP と softmax の平均）を選ぶ" },
#   "引数": { "valid": "検証の構成員の予測確率", "y": "検証の正解" },
#   "戻り値": { "weight": "検証の正解率が最も高い CNN の重み" }
# }
def pick_weight(valid: dict, y: np.ndarray) -> float:
    base_mix = (valid["mlp"] + valid["softmax"]) / 2
    scores = {w: accuracy(w * valid["cnn"] + (1 - w) * base_mix, y) for w in CNN_WEIGHTS}
    return max(scores, key=lambda w: (scores[w], -abs(w - 0.5)))


# JSON-like comment
# {
#   "責務": { "main": "2つの方向で構成員の正解率と組み合わせを表示し、検証で選んだ重みの結果も出す" },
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
        test, y_test, valid, y_valid = member_probs(designs[tr], designs[te])
        print(f"訓練 {tr} → 評価 {te}（{time.perf_counter() - start:.0f} 秒）", flush=True)
        for name, acc in subsets_table(test, y_test):
            print(f"  同じ重み {name:<22} {acc:.3f}", flush=True)
        members = [test["mlp"], test["softmax"], test["cnn"]]
        print(f"  幾何平均 mlp+softmax+cnn       {accuracy(geometric_mean(members), y_test):.3f}", flush=True)
        print(f"  確信度で選ぶ mlp+softmax+cnn    {accuracy(confidence_gate(members), y_test):.3f}", flush=True)
        np.savez(Path(argv[1]).parent / f"combo_{tr}_to_{te}.npz", y=y_test, **test)
        w = pick_weight(valid, y_valid)
        mix = w * test["cnn"] + (1 - w) * (test["mlp"] + test["softmax"]) / 2
        print(f"  検証で選んだCNNの重み {w:.2f} → 評価 {accuracy(mix, y_test):.3f}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
