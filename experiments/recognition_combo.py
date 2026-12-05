"""認識手法を組み合わせた場合の正解率を、第三のデザイン（ゲームの牌の絵）で評価する。

前提: PyTorch と numpy と Pillow が入っていること（この実験だけに必要）。

評価の画像: ゲームの牌の絵（白は無い。赤い5も無い。33種）。
  作者と出典は docs/features/recognition-trial.md を参照（CC BY 3.0）。
  画像は作業用のフォルダだけに置き、リポジトリには入れない。

訓練の組み合わせ（どのデザインで学習するか）:
- riichi だけ
- riichi-black だけ
- riichi と riichi-black の両方（作業は、種類ごとの枚数を同じにして、両方の画像を混ぜる）

構成員（それぞれ、評価の画像の予測確率を出す）:
- MLP（HOG）を乱数の種を変えて3回学習したもの（平均する）
- 線形の softmax（HOG）
- CNN（画素、明暗と色の拡大あり、30回）

組み合わせ:
- 全部の部分集合を、同じ重みの平均で比べる
- 幾何平均、確信度で選ぶ
- CNN の重みを、訓練のデザインの中の検証データで選ぶ（評価の画像は選びに使わない）

使い方: python3 experiments/recognition_combo.py <PNGのフォルダ（riichi、riichi-black の2つ）> <ゲームの絵のフォルダ>
"""

import itertools
import sys
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image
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
GAME_KINDS = [k for k in range(34) if k != 31]


# JSON-like comment
# {
#   "責務": { "load_game": "ゲームの牌の絵（種類ごとの PNG）を読む。白（31）は無いので含めない" },
#   "引数": { "root": "PNG のフォルダ（<種類>.png が並ぶ）" },
#   "戻り値": { "images": "種類（整数）から画像への辞書" }
# }
def load_game(root: Path) -> dict:
    return {k: Image.open(root / f"{k}.png").convert("RGB") for k in GAME_KINDS}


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
#   "責務": { "hog_sets": "訓練のデザインごとに HOG の特徴を作り、1つにまとめる（検証の特徴も同じように作る）" },
#   "引数": { "train_dicts": "訓練のデザインの画像の辞書の並び", "per_kind": "種類ごとの枚数", "seed": "乱数の種の基準" },
#   "戻り値": { "X": "特徴", "y": "正解" }
# }
def hog_sets(train_dicts: list, per_kind: int, seed: int):
    parts = [base.make_set(d, per_kind, seed + i, "hog") for i, d in enumerate(train_dicts)]
    return np.vstack([p[0] for p in parts]), np.concatenate([p[1] for p in parts])


# JSON-like comment
# {
#   "責務": { "image_sets": "訓練のデザインごとに CNN 用の画像を作り、1つにまとめる" },
#   "引数": { "train_dicts": "訓練のデザインの画像の辞書の並び", "per_kind": "種類ごとの枚数", "seed": "乱数の種の基準", "augment": "明暗と色の拡大をするか" },
#   "戻り値": { "X": "画像の配列", "y": "正解" }
# }
def image_sets(train_dicts: list, per_kind: int, seed: int, augment: bool):
    parts = [cnn.make_images(d, per_kind, seed + i, augment) for i, d in enumerate(train_dicts)]
    return np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])


# JSON-like comment
# {
#   "責務": { "mlp_head": "HOG の特徴に MLP を学習し、乱数の種ごとの予測確率の平均を求める" },
#   "引数": { "X": "訓練の特徴", "y": "正解", "Xa": "予測する特徴の並び" },
#   "戻り値": { "probs": "予測確率の平均（枚数×34）" }
# }
def mlp_head(X: np.ndarray, y: np.ndarray, Xa_list: list) -> list:
    outs = [np.zeros((len(Xa), 34)) for Xa in Xa_list]
    for seed in MLP_SEEDS:
        W1, b1, W2, b2 = base.train_mlp(X, y, seed=seed)
        for out, Xa in zip(outs, Xa_list):
            out += softmax_rows(np.maximum(Xa @ W1 + b1, 0.0) @ W2 + b2)
    return [out / len(MLP_SEEDS) for out in outs]


# JSON-like comment
# {
#   "責務": { "softmax_head": "HOG の特徴に線形の softmax を学習し、予測確率を求める" },
#   "引数": { "X": "訓練の特徴", "y": "正解", "Xa_list": "予測する特徴の並び" },
#   "戻り値": { "probs": "予測確率の並び（枚数×34）" }
# }
def softmax_head(X: np.ndarray, y: np.ndarray, Xa_list: list) -> list:
    W = base.train_softmax(X, y)
    out = []
    for Xa in Xa_list:
        Xb = np.hstack([Xa, np.ones((Xa.shape[0], 1))])
        out.append(softmax_rows(Xb @ W))
    return out


# JSON-like comment
# {
#   "責務": { "cnn_head": "画素の CNN を学習し、予測確率を求める（明暗と色の拡大あり）" },
#   "引数": { "X": "訓練の画像", "y": "正解", "Xa_list": "予測する画像の並び", "seed": "乱数の種" },
#   "戻り値": { "probs": "予測確率の並び（枚数×34）" }
# }
def cnn_head(X: np.ndarray, y: np.ndarray, Xa_list: list, seed: int = 0) -> list:
    torch.manual_seed(seed)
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
        return [torch.softmax(net(torch.from_numpy(Xa)), dim=1).numpy() for Xa in Xa_list]


# JSON-like comment
# {
#   "責務": { "member_probs": "訓練のデザインの組で学習し、評価と検証の画像の構成員ごとの予測確率を求める" },
#   "引数": {
#     "train_dicts": "訓練のデザインの画像の辞書の並び",
#     "eval_images": "評価の画像（ゲームの牌の絵）",
#     "seed_valid": "検証の画像の乱数の種（訓練のデザインの中だけで作る）"
#   },
#   "戻り値": {
#     "test": "評価の構成員ごとの予測確率の辞書",
#     "y_test": "評価の正解",
#     "valid": "検証の構成員ごとの予測確率の辞書",
#     "y_valid": "検証の正解"
#   }
# }
def member_probs(train_dicts: list, eval_images: dict, offset: int = 0):
    X, y = hog_sets(train_dicts, MLP_PER_KIND, 11 + offset)
    Xt, yt = base.make_set(eval_images, TEST_PER_KIND, 23 + offset, "hog")
    Xv, yv = hog_sets(train_dicts, VALID_PER_KIND, 37 + offset)
    mlp_t, mlp_v = mlp_head(X, y, [Xt, Xv])
    soft_t, soft_v = softmax_head(X, y, [Xt, Xv])
    Ic, yc = image_sets(train_dicts, CNN_PER_KIND, 11 + offset, True)
    Ict, yct = cnn.make_images(eval_images, TEST_PER_KIND, 23 + offset, False)
    Icv, ycv = image_sets(train_dicts, VALID_PER_KIND, 37 + offset, False)
    cnn_t, cnn_v = cnn_head(Ic, yc, [Ict, Icv], seed=offset)
    test = {"mlp": mlp_t, "softmax": soft_t, "cnn": cnn_t}
    valid = {"mlp": mlp_v, "softmax": soft_v, "cnn": cnn_v}
    return test, yt, valid, ycv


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
#   "戻り値": { "rows": "（構成員の名前, 正解率）の一覧（正解率の高い順）" }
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
#   "責務": { "report": "1つの訓練の組で、構成員の正解率、組み合わせ、検証で選んだ重みの結果を表示する" },
#   "引数": { "name": "訓練の組の名前", "test": "評価の予測確率", "y_test": "評価の正解", "valid": "検証の予測確率", "y_valid": "検証の正解" },
#   "戻り値": { "none": "表示だけを行う" }
# }
def report(name: str, test: dict, y_test: np.ndarray, valid: dict, y_valid: np.ndarray) -> None:
    print(f"訓練 {name} → ゲームの絵", flush=True)
    for label, acc in subsets_table(test, y_test):
        print(f"  同じ重み {label:<22} {acc:.3f}", flush=True)
    members = [test["mlp"], test["softmax"], test["cnn"]]
    print(f"  幾何平均 mlp+softmax+cnn       {accuracy(geometric_mean(members), y_test):.3f}", flush=True)
    print(f"  確信度で選ぶ mlp+softmax+cnn    {accuracy(confidence_gate(members), y_test):.3f}", flush=True)
    w = pick_weight(valid, y_valid)
    mix = w * test["cnn"] + (1 - w) * (test["mlp"] + test["softmax"]) / 2
    print(f"  検証で選んだCNNの重み {w:.2f} → 評価 {accuracy(mix, y_test):.3f}", flush=True)


# JSON-like comment
# {
#   "責務": { "main": "riichi、riichi-black、両方で学習し、ゲームの牌の絵で組み合わせの正解率を表示する" },
#   "引数": { "argv": "コマンドライン引数（[1] 2つのデザインのフォルダ、[2] ゲームの絵のフォルダ）" },
#   "戻り値": { "status": "正常なら0" }
# }
def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    designs = base.load_designs(Path(argv[1]))
    game = load_game(Path(argv[2]))
    groups = [
        ("riichi", [designs["riichi"]]),
        ("riichi-black", [designs["riichi-black"]]),
        ("両方", [designs["riichi"], designs["riichi-black"]]),
    ]
    for name, train_dicts in groups:
        start = time.perf_counter()
        test, y_test, valid, y_valid = member_probs(train_dicts, game)
        report(name, test, y_test, valid, y_valid)
        print(f"  （{time.perf_counter() - start:.0f} 秒）", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
