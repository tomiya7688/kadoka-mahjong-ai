"""実際の牌の絵（riichi、riichi-black の2デザイン）で、照合と分類器の正解率を比べる。

評価の方法:
- 片方のデザインで手本と分類器を訓練し、もう一方のデザインで評価する（デザインを変えた汎用性）。
- 評価は2種類: そのままの絵（clean）と、画面に映ったときを想定した変形（augmented）。
  変形は、大きさ・位置・傾き・明るさ・コントラスト・ぼかし・JPEG圧縮。
- 特徴は2種類: 画素（32×32の明るさ）と、勾配の向きの分布（HOG、4×4画素のセル）。
  HOG は勾配の向きだけを使うため、背景が明るい絵と暗い絵の差（明るさの反転）に強い。
- 赤い5（red-4、red-13、red-22）は、同じ種類の追加の見本として訓練に使う（種類の数は34のまま）。
- 教示の効果: 評価するデザインの絵を、種類ごとに1枚だけ手本に足したときの正解率の変化を測る。

前提: 先に次を実行して、PNG を作っておく。
    python3 experiments/render_tile_faces.py <PNGの出力フォルダ>

使い方: python3 experiments/recognition_real.py <PNGの出力フォルダ>
出力: 条件ごとの正解率と、1枚あたりの判定時間を表示する。
"""

import io
import random
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

SIZE = 32
CELL = 4
BINS = 8
KINDS = list(range(34))
DESIGNS = ["riichi", "riichi-black"]
RED_KINDS = (4, 13, 22)
TRAIN_PER_KIND = 40
TEST_PER_KIND = 20


# JSON-like comment
# {
#   "責務": { "load_designs": "PNGを読み、デザインごとに種類の画像（PIL）の辞書を作る" },
#   "引数": { "root": "PNGのフォルダ" },
#   "戻り値": { "designs": "デザイン名 → {種類の番号 → PIL画像} の辞書（赤い5は 'red-番号'）" }
# }
def load_designs(root: Path) -> dict:
    designs = {}
    for design in DESIGNS:
        images = {kind: Image.open(root / design / f"{kind}.png").convert("RGB") for kind in KINDS}
        for kind in RED_KINDS:
            images[f"red-{kind}"] = Image.open(root / design / f"red-{kind}.png").convert("RGB")
        designs[design] = images
    return designs


# JSON-like comment
# {
#   "責務": { "kind_of": "辞書のキー（番号または 'red-番号'）から、牌の種類を求める" },
#   "引数": { "key": "辞書のキー" },
#   "戻り値": { "kind": "牌の種類（0〜33）" }
# }
def kind_of(key) -> int:
    return int(str(key)[4:]) if str(key).startswith("red-") else int(key)


# JSON-like comment
# {
#   "責務": { "hog": "勾配の向きの分布（HOG）を、セルごとに作って長さ1に正規化する" },
#   "処理": ["横と縦の勾配を求める", "向きを0〜180度に折りたたみ（符号を無視）、8方向に振り分ける", "セルごとに大きさを足し、全体を正規化する"],
#   "引数": { "arr": "32×32の0〜1の配列" },
#   "戻り値": { "vec": "特徴量（8×8セル×8方向 = 512次元）" }
# }
def hog(arr: np.ndarray) -> np.ndarray:
    gx = np.zeros_like(arr)
    gy = np.zeros_like(arr)
    gx[:, 1:-1] = arr[:, 2:] - arr[:, :-2]
    gy[1:-1, :] = arr[2:, :] - arr[:-2, :]
    mag = np.hypot(gx, gy)
    ang = np.mod(np.arctan2(gy, gx), np.pi)
    bins = np.minimum((ang / np.pi * BINS).astype(int), BINS - 1)
    cells = []
    n = SIZE // CELL
    for r in range(n):
        for c in range(n):
            block = (slice(r * CELL, (r + 1) * CELL), slice(c * CELL, (c + 1) * CELL))
            cells.append(np.bincount(bins[block].ravel(), weights=mag[block].ravel(), minlength=BINS))
    vec = np.concatenate(cells)
    return vec / (np.linalg.norm(vec) + 1e-6)


# JSON-like comment
# {
#   "責務": { "features": "PIL画像を、特徴の種類に応じた1次元の特徴量にする" },
#   "引数": { "img": "PIL画像", "kind": "'pixels'（画素）か 'hog'（勾配の向き）" },
#   "戻り値": { "vec": "1次元の特徴量" }
# }
def features(img: Image.Image, kind: str) -> np.ndarray:
    arr = np.asarray(img.convert("L").resize((SIZE, SIZE), Image.BILINEAR), dtype=np.float64) / 255.0
    if kind == "hog":
        return hog(arr)
    vec = arr.reshape(-1)
    return (vec - vec.mean()) / (vec.std() + 1e-6)


# JSON-like comment
# {
#   "責務": { "perturb": "画面に映ったときを想定して、牌の絵を変形する（大きさ・位置・傾き・明るさ・ぼかし・圧縮）" },
#   "引数": { "img": "牌の絵（PIL画像、150×200）", "rng": "乱数生成器" },
#   "戻り値": { "out": "変形後の画像（PIL画像、64×80）" }
# }
def perturb(img: Image.Image, rng: random.Random) -> Image.Image:
    bg = rng.randint(150, 250)
    canvas = Image.new("RGB", (64, 80), (bg, bg, bg))
    height = int(80 * rng.uniform(0.6, 1.0))
    tile = img.resize((int(height * 0.75), height), Image.BILINEAR)
    x = (64 - tile.width) // 2 + rng.randint(-3, 3)
    y = (80 - tile.height) // 2 + rng.randint(-3, 3)
    canvas.paste(tile, (x, y))
    canvas = canvas.rotate(rng.uniform(-4, 4), resample=Image.BILINEAR, fillcolor=(bg, bg, bg))
    canvas = ImageEnhance.Brightness(canvas).enhance(rng.uniform(0.75, 1.25))
    canvas = ImageEnhance.Contrast(canvas).enhance(rng.uniform(0.75, 1.25))
    canvas = canvas.filter(ImageFilter.GaussianBlur(rng.uniform(0, 1.0)))
    buf = io.BytesIO()
    canvas.save(buf, format="JPEG", quality=rng.randint(40, 90))
    buf.seek(0)
    return Image.open(buf).convert("RGB")


# JSON-like comment
# {
#   "責務": { "make_set": "デザインの画像から、変形つきの特徴量と正解の組を作る" },
#   "引数": {
#     "images": "種類 → PIL画像の辞書",
#     "per_kind": "種類ごとの枚数（変形の回数）",
#     "seed": "乱数の種",
#     "kind": "特徴の種類"
#   },
#   "戻り値": { "X": "特徴量の配列（枚数×特徴の数）", "y": "正解の種類の配列" }
# }
def make_set(images: dict, per_kind: int, seed: int, kind: str):
    rng = random.Random(seed)
    X, y = [], []
    for key, img in images.items():
        for _ in range(per_kind):
            X.append(features(perturb(img, rng), kind))
            y.append(kind_of(key))
    return np.array(X), np.array(y)


# JSON-like comment
# {
#   "責務": { "clean_set": "変形なしの画像から、特徴量と正解の組を作る" },
#   "引数": { "images": "種類 → PIL画像の辞書", "kind": "特徴の種類" },
#   "戻り値": { "X": "特徴量の配列", "y": "正解の種類の配列" }
# }
def clean_set(images: dict, kind: str):
    X = [features(img, kind) for img in images.values()]
    y = [kind_of(key) for key in images]
    return np.array(X), np.array(y)


# JSON-like comment
# {
#   "責務": { "template_bank": "種類ごとの手本（平均）を、相関で比べられるように正規化して作る" },
#   "引数": { "X": "訓練の特徴量", "y": "正解" },
#   "戻り値": { "templates": "34×特徴数の配列（平均0、長さ1）" }
# }
def template_bank(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    T = np.array([X[y == k].mean(axis=0) for k in KINDS])
    T = T - T.mean(axis=1, keepdims=True)
    return T / (np.linalg.norm(T, axis=1, keepdims=True) + 1e-9)


# JSON-like comment
# {
#   "責務": { "template_predict": "手本との相関が最大の種類を返す（照合）" },
#   "引数": { "templates": "手本", "X": "判定する特徴量" },
#   "戻り値": { "pred": "予測の種類の配列" }
# }
def template_predict(templates: np.ndarray, X: np.ndarray) -> np.ndarray:
    Xn = X - X.mean(axis=1, keepdims=True)
    Xn = Xn / (np.linalg.norm(Xn, axis=1, keepdims=True) + 1e-9)
    return np.argmax(Xn @ templates.T, axis=1)


# JSON-like comment
# {
#   "責務": { "train_softmax": "ソフトマックス回帰（線形の分類器）を勾配降下で訓練する" },
#   "引数": { "X": "訓練の特徴量", "y": "正解", "epochs": "回数", "lr": "学習率" },
#   "戻り値": { "W": "重み（特徴数+1 × 34。最後の行は偏り）" }
# }
def train_softmax(X: np.ndarray, y: np.ndarray, epochs: int = 400, lr: float = 0.5) -> np.ndarray:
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
#   "責務": { "softmax_predict": "訓練した分類器で、種類を予測する" },
#   "引数": { "W": "重み", "X": "判定する特徴量" },
#   "戻り値": { "pred": "予測の種類の配列" }
# }
def softmax_predict(W: np.ndarray, X: np.ndarray) -> np.ndarray:
    Xb = np.hstack([X, np.ones((X.shape[0], 1))])
    return np.argmax(Xb @ W, axis=1)


# JSON-like comment
# {
#   "責務": { "train_mlp": "1つの隠れ層を持つ多層パーセプトロン（非線形）を、勾配降下で訓練する" },
#   "引数": { "X": "訓練の特徴量", "y": "正解", "hidden": "隠れ層の大きさ", "epochs": "回数", "lr": "学習率", "seed": "乱数の種" },
#   "戻り値": { "params": "(W1, b1, W2, b2) の組" }
# }
def train_mlp(X, y, hidden: int = 128, epochs: int = 400, lr: float = 2.0, seed: int = 0):
    rng = np.random.default_rng(seed)
    W1 = rng.normal(0, np.sqrt(2 / X.shape[1]), (X.shape[1], hidden))
    b1 = np.zeros(hidden)
    W2 = rng.normal(0, np.sqrt(2 / hidden), (hidden, len(KINDS)))
    b2 = np.zeros(len(KINDS))
    onehot = np.eye(len(KINDS))[y]
    for _ in range(epochs):
        h = np.maximum(X @ W1 + b1, 0.0)
        logits = h @ W2 + b2
        logits -= logits.max(axis=1, keepdims=True)
        probs = np.exp(logits)
        probs /= probs.sum(axis=1, keepdims=True)
        d_logits = (probs - onehot) / len(y)
        dW2 = h.T @ d_logits
        db2 = d_logits.sum(axis=0)
        dh = (d_logits @ W2.T) * (h > 0)
        W1 -= lr * (X.T @ dh)
        b1 -= lr * dh.sum(axis=0)
        W2 -= lr * dW2
        b2 -= lr * db2
    return W1, b1, W2, b2


# JSON-like comment
# {
#   "責務": { "mlp_predict": "訓練した多層パーセプトロンで、種類を予測する" },
#   "引数": { "params": "train_mlp の結果", "X": "判定する特徴量" },
#   "戻り値": { "pred": "予測の種類の配列" }
# }
def mlp_predict(params, X) -> np.ndarray:
    W1, b1, W2, b2 = params
    h = np.maximum(X @ W1 + b1, 0.0)
    return np.argmax(h @ W2 + b2, axis=1)


# JSON-like comment
# {
#   "責務": { "evaluate": "訓練と評価のデザインを決めて、照合と分類器の正解率と判定時間を求める" },
#   "引数": { "train_images": "訓練に使う画像", "test_images": "評価に使う画像", "kind": "特徴の種類" },
#   "戻り値": { "result": "方式ごとの {clean, augmented, ms} の辞書" }
# }
def evaluate(train_images: dict, test_images: dict, kind: str) -> dict:
    X_train, y_train = make_set(train_images, TRAIN_PER_KIND, 11, kind)
    X_clean, y_clean = clean_set(test_images, kind)
    X_aug, y_aug = make_set(test_images, TEST_PER_KIND, 23, kind)
    templates = template_bank(X_train, y_train)
    W = train_softmax(X_train, y_train)
    methods = {
        "照合": lambda X: template_predict(templates, X),
        "分類器（線形）": lambda X: softmax_predict(W, X),
    }
    if kind == "hog":
        mlp = train_mlp(X_train, y_train)
        methods["分類器（非線形、MLP）"] = lambda X: mlp_predict(mlp, X)
    result = {}
    for name, predict in methods.items():
        start = time.perf_counter()
        pred_aug = predict(X_aug)
        ms = (time.perf_counter() - start) / len(X_aug) * 1000
        result[name] = {
            "clean": float(np.mean(predict(X_clean) == y_clean)),
            "augmented": float(np.mean(pred_aug == y_aug)),
            "ms": ms,
        }
    return result


# JSON-like comment
# {
#   "責務": { "teach_effect": "評価するデザインの絵を種類ごとに1枚手本に足したときの、照合の正解率の変化を求める" },
#   "処理": ["訓練のデザインだけで手本を作り、評価の正解率を求める", "評価のデザインの1枚目を種類ごとに足して、同じ評価をする"],
#   "引数": { "train_images": "訓練に使う画像", "test_images": "評価に使う画像", "kind": "特徴の種類" },
#   "戻り値": { "before": "教示の前の正解率", "after": "教示の後の正解率" }
# }
def teach_effect(train_images: dict, test_images: dict, kind: str) -> dict:
    X_train, y_train = make_set(train_images, TRAIN_PER_KIND, 11, kind)
    X_aug, y_aug = make_set(test_images, TEST_PER_KIND, 23, kind)
    before = np.mean(template_predict(template_bank(X_train, y_train), X_aug) == y_aug)
    X_taught, y_taught = clean_set(test_images, kind)
    X_all = np.vstack([X_train, X_taught])
    y_all = np.concatenate([y_train, y_taught])
    after = np.mean(template_predict(template_bank(X_all, y_all), X_aug) == y_aug)
    return {"before": float(before), "after": float(after)}


# JSON-like comment
# {
#   "責務": { "main": "特徴ごとに、訓練と評価のデザインの組み合わせの正解率と、教示の効果を表示する" },
#   "引数": { "argv": "コマンドライン引数（PNGのフォルダ）" },
#   "戻り値": { "status": "正常なら0" }
# }
def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    designs = load_designs(Path(argv[1]))
    pairs = [("riichi", "riichi-black"), ("riichi-black", "riichi"), ("riichi", "riichi")]
    for kind in ("pixels", "hog"):
        print(f"特徴: {kind}")
        for train_name, test_name in pairs:
            result = evaluate(designs[train_name], designs[test_name], kind)
            for method, v in result.items():
                print(f"  訓練 {train_name} → 評価 {test_name} / {method}: "
                      f"そのまま {v['clean']:.3f}、変形あり {v['augmented']:.3f}、1枚 {v['ms']:.3f} ms")
    print("教示の効果（照合・特徴 hog）:")
    for train_name, test_name in pairs[:2]:
        t = teach_effect(designs[train_name], designs[test_name], "hog")
        print(f"  訓練 {train_name} → 評価 {test_name}（評価の絵を1枚ずつ教示）: "
              f"変形あり {t['before']:.3f} → {t['after']:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
