"""画面認識の方式の試作: 照合（テンプレート）と、学習した分類器（ソフトマックス回帰）を比べる。

注意: 日本語の牌の字を描けるフォントがこの環境には無いため、牌の表示は英数字の代用（例: 5m）で描く。
そのため結果は方式の比較の参考にとどまる。実際の牌の絵での評価が、方式の最終判断には必要。

使い方: python3 experiments/recognition_trial.py
出力: 正解率と1枚あたりの処理時間を標準出力に表示する。
"""

import random
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from mahjong.tiles import kind_name

SIZE = 32
KINDS = list(range(34))
# 訓練用の字体（A）と、評価用の字体（B・C。訓練には使わない）
FONT_A = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_B = "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf"
FONT_C = "/usr/share/fonts/opentype/inter/Inter-Bold.otf"


# JSON-like comment
# {
#   "責務": { "render": "1種類の牌の絵を、字体・大きさ・傾き・雑音を変えて32×32の画像にする" },
#   "引数": {
#     "kind": "牌の種類",
#     "font_path": "字体のファイル",
#     "font_size": "字の大きさ",
#     "angle": "傾き（度）",
#     "rng": "乱数生成器（変化を決める）"
#   },
#   "戻り値": { "image": "0〜1の値の 32×32 の配列" }
# }
def render(kind: int, font_path: str, font_size: int, angle: float, rng: random.Random) -> np.ndarray:
    canvas = Image.new("L", (48, 48), 235)
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.truetype(font_path, font_size)
    text = kind_name(kind)
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    draw.text((24 - (right - left) / 2 - left, 24 - (bottom - top) / 2 - top), text, fill=rng.randint(0, 60), font=font)
    canvas = canvas.rotate(angle, fillcolor=235)
    canvas = canvas.filter(ImageFilter.GaussianBlur(rng.uniform(0, 0.8)))
    canvas = canvas.resize((SIZE, SIZE), Image.BILINEAR)
    pixels = np.asarray(canvas, dtype=np.float64) / 255.0
    return pixels + np.random.default_rng(rng.randint(0, 10**9)).normal(0, 0.03, pixels.shape)


# JSON-like comment
# {
#   "責務": { "make_set": "字体ごとに、全種類の訓練・評価用の画像と正解の組を作る" },
#   "引数": { "font_path": "字体", "per_kind": "種類ごとの枚数", "seed": "乱数の種" },
#   "戻り値": { "X": "画像を並べた配列（枚数×1024）", "y": "正解の種類の配列" }
# }
def make_set(font_path: str, per_kind: int, seed: int):
    rng = random.Random(seed)
    images, labels = [], []
    for kind in KINDS:
        for _ in range(per_kind):
            size = rng.randint(22, 30)
            images.append(render(kind, font_path, size, rng.uniform(-6, 6), rng).reshape(-1))
            labels.append(kind)
    return np.array(images), np.array(labels)


# JSON-like comment
# {
#   "責務": { "template_predict": "照合: 種類ごとの手本との相関が最大の種類を返す" },
#   "引数": { "templates": "種類ごとの手本（34×1024、平均0・長さ1に正規化済み）", "X": "判定する画像（枚数×1024）" },
#   "戻り値": { "pred": "予測の種類" }
# }
def template_predict(templates: np.ndarray, X: np.ndarray) -> np.ndarray:
    Xn = X - X.mean(axis=1, keepdims=True)
    Xn = Xn / (np.linalg.norm(Xn, axis=1, keepdims=True) + 1e-9)
    return np.argmax(Xn @ templates.T, axis=1)


# JSON-like comment
# {
#   "責務": { "train_softmax": "ソフトマックス回帰（線形の分類器）を勾配降下で訓練する" },
#   "引数": { "X": "訓練の画像", "y": "正解", "epochs": "回数", "lr": "学習率" },
#   "戻り値": { "W": "重み（1025×34。最後の行は偏り）" }
# }
def train_softmax(X: np.ndarray, y: np.ndarray, epochs: int = 300, lr: float = 0.5) -> np.ndarray:
    Xb = np.hstack([X, np.ones((X.shape[0], 1))])
    W = np.zeros((Xb.shape[1], len(KINDS)))
    onehot = np.eye(len(KINDS))[y]
    for _ in range(epochs):
        logits = Xb @ W
        logits -= logits.max(axis=1, keepdims=True)
        probs = np.exp(logits)
        probs /= probs.sum(axis=1, keepdims=True)
        W -= lr * Xb.T @ (probs - onehot) / len(y)
    return W


# JSON-like comment
# {
#   "責務": { "softmax_predict": "訓練した分類器で、画像の種類を予測する" },
#   "引数": { "W": "重み", "X": "判定する画像" },
#   "戻り値": { "pred": "予測の種類" }
# }
def softmax_predict(W: np.ndarray, X: np.ndarray) -> np.ndarray:
    Xb = np.hstack([X, np.ones((X.shape[0], 1))])
    return np.argmax(Xb @ W, axis=1)


# JSON-like comment
# {
#   "責務": { "main": "照合と分類器を、訓練用の字体と評価用の字体で比べ、教示を1枚足したときの効果も調べる" },
#   "処理": [
#     "字体Aで訓練し、字体Bの画像で評価する（字体は訓練に使わない）",
#     "字体Bの教示を種類ごとに1枚足すと、字体Cの正解率がどう変わるかを調べる",
#     "1枚あたりの判定時間を計る"
#   ]
# }
def main() -> None:
    X_a, y_a = make_set(FONT_A, per_kind=20, seed=1)
    X_b, y_b = make_set(FONT_B, per_kind=10, seed=2)
    X_c, y_c = make_set(FONT_C, per_kind=10, seed=3)

    # 照合の手本: 字体Aの平均画像を、種類ごとに正規化して使う
    templates = np.array([X_a[y_a == k].mean(axis=0) for k in KINDS])
    templates = templates - templates.mean(axis=1, keepdims=True)
    templates = templates / np.linalg.norm(templates, axis=1, keepdims=True)

    W = train_softmax(X_a, y_a)

    start = time.perf_counter()
    acc_template_b = np.mean(template_predict(templates, X_b) == y_b)
    t_template = (time.perf_counter() - start) / len(X_b)
    start = time.perf_counter()
    acc_model_b = np.mean(softmax_predict(W, X_b) == y_b)
    t_model = (time.perf_counter() - start) / len(X_b)

    # 教示を1枚足す: 字体Bの1枚目を、照合の手本と分類器の訓練に加える
    pick = np.array([np.where(y_b == k)[0][0] for k in KINDS])
    X_taught = np.vstack([X_a, X_b[pick]])
    y_taught = np.concatenate([y_a, y_b[pick]])
    W2 = train_softmax(X_taught, y_taught)
    templates2 = np.array([X_taught[y_taught == k].mean(axis=0) for k in KINDS])
    templates2 = templates2 - templates2.mean(axis=1, keepdims=True)
    templates2 = templates2 / np.linalg.norm(templates2, axis=1, keepdims=True)
    acc_template_c_before = np.mean(template_predict(templates, X_c) == y_c)
    acc_template_c_after = np.mean(template_predict(templates2, X_c) == y_c)
    acc_model_c_before = np.mean(softmax_predict(W, X_c) == y_c)
    acc_model_c_after = np.mean(softmax_predict(W2, X_c) == y_c)

    print(f"照合: 字体Bの正解率 {acc_template_b:.3f}、1枚 {t_template * 1000:.3f} ms")
    print(f"分類器: 字体Bの正解率 {acc_model_b:.3f}、1枚 {t_model * 1000:.3f} ms")
    print(f"教示1枚の効果（字体C）: 照合 {acc_template_c_before:.3f} → {acc_template_c_after:.3f}、"
          f"分類器 {acc_model_c_before:.3f} → {acc_model_c_after:.3f}")


if __name__ == "__main__":
    main()
