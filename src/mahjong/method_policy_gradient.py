"""方策勾配（softmax 方策と REINFORCE の更新）による行動の選択（学習の部品）。

行動（打牌の文字列）ごとの選好値 θ を持ち、softmax で確率を作って行動を選ぶ。
報酬を受け取ると REINFORCE で θ を更新する。標準ライブラリだけを使い、登録（レジストリ・COMPONENTS）はしない。
"""

import math
import random

# 既定の学習率（REINFORCE の更新の大きさ）
DEFAULT_LEARNING_RATE = 0.05


# JSON-like comment
# {
#   "責務": { "SoftmaxPolicy": "行動ごとの選好値 θ を持ち、softmax 方策で行動を選び、REINFORCE で θ を更新する" },
#   "処理": [
#     "probs で θ から softmax の確率を作る（最大値を引いて数値を安定させる）",
#     "sample で確率に従って行動を一つ選ぶ（乱数は引数の rng から取る）",
#     "update で REINFORCE により θ[a] += 学習率 × 報酬 × (1[a == 選んだ行動] − π(a)) を行う"
#   ],
#   "フィールド": {
#     "learning_rate": "学習率（0 以上の有限な実数）",
#     "_theta": "行動の識別子から選好値 θ への辞書（未登録の行動は 0 とみなす）"
#   },
#   "副作用": "update は _theta を変更する。probs と sample は変更しない",
#   "エラー": { "ValueError": "学習率が負または有限でない場合（生成時）" },
#   "補足": ["同じ乱数の種・同じ操作の列なら、結果は同じになる"]
# }
class SoftmaxPolicy:
    # JSON-like comment
    # {
    #   "責務": { "__init__": "学習率を検査して、選好値の辞書を空で作る" },
    #   "処理": [
    #     "学習率が有限で 0 以上であることを確かめる",
    #     "選好値の辞書を空で作る"
    #   ],
    #   "引数": { "learning_rate": "学習率（既定は DEFAULT_LEARNING_RATE）" },
    #   "エラー": { "ValueError": "学習率が負、または有限でない場合" }
    # }
    def __init__(self, learning_rate: float = DEFAULT_LEARNING_RATE) -> None:
        # 学習率が負や有限でない値だと、更新の向きや大きさが意味を失うためエラーにする
        if not math.isfinite(learning_rate) or learning_rate < 0:
            raise ValueError("学習率は 0 以上の有限な値にしてください")
        self.learning_rate = learning_rate
        self._theta: dict[str, float] = {}

    # JSON-like comment
    # {
    #   "責務": { "probs": "合法な行動の集合から、softmax の確率の辞書を作る" },
    #   "処理": [
    #     "行動が空、または重複していれば ValueError にする",
    #     "各行動の θ（未登録は 0）の最大値を求め、差を取って exp を計算する（数値を安定させる）",
    #     "exp の値を合計で割り、確率の辞書にする（合計は 1）"
    #   ],
    #   "引数": { "actions": "行動の文字列のリスト（並びは問わない）" },
    #   "戻り値": { "probs": "行動の文字列から確率への辞書（確率の合計は 1）" },
    #   "副作用": "なし（θ を変更しない）",
    #   "エラー": { "ValueError": "行動が空、または重複している場合" }
    # }
    def probs(self, actions: list[str]) -> dict[str, float]:
        self._check_actions(actions)
        # 最大値を引いてから exp にすると、大きな θ でも溢れない
        peak = max(self._theta.get(action, 0.0) for action in actions)
        exps = {
            action: math.exp(self._theta.get(action, 0.0) - peak) for action in actions
        }
        total = sum(exps.values())
        return {action: value / total for action, value in exps.items()}

    # JSON-like comment
    # {
    #   "責務": { "sample": "確率に従って行動を一つ選ぶ" },
    #   "処理": [
    #     "probs で確率を作る",
    #     "rng.random() の値を使い、行動の並び順に確率を累積して、その値を超えた最初の行動を返す",
    #     "浮動小数の誤差で累積が 1 に届かない場合は、最後の行動を返す"
    #   ],
    #   "引数": {
    #     "actions": "行動の文字列のリスト",
    #     "rng": "乱数生成器（呼び出し側が種を決める）"
    #   },
    #   "戻り値": { "action": "選ばれた行動の文字列" },
    #   "副作用": "rng の状態が一つ進む（θ は変更しない）",
    #   "エラー": { "ValueError": "行動が空、または重複している場合" }
    # }
    def sample(self, actions: list[str], rng: random.Random) -> str:
        probs = self.probs(actions)
        draw = rng.random()
        cumulative = 0.0
        for action in actions:
            cumulative += probs[action]
            if draw < cumulative:
                return action
        # 浮動小数の誤差で累積が 1 に届かないことがあるため、最後の行動を返す
        return actions[-1]

    # JSON-like comment
    # {
    #   "責務": { "update": "報酬と選んだ行動から、REINFORCE により選好値 θ を更新する" },
    #   "処理": [
    #     "probs で現在の確率 π を作る",
    #     "各行動 a について θ[a] += 学習率 × 報酬 × (1[a == 選んだ行動] − π(a)) を行う（未登録の θ は 0 から始める）"
    #   ],
    #   "引数": {
    #     "actions": "選択肢の行動のリスト（選んだ時の選択肢と同じもの）",
    #     "chosen": "実際に選んだ行動（actions に含まれること）",
    #     "ret": "その行動の報酬（大きいほど良い値）"
    #   },
    #   "戻り値": "なし",
    #   "副作用": "_theta を更新する",
    #   "エラー": { "ValueError": "行動が空・重複、chosen が actions に無い、報酬が有限でない場合" },
    #   "補足": ["更新は選択の前に作った確率 π で行うため、呼び出し前の θ を基準にする"]
    # }
    def update(self, actions: list[str], chosen: str, ret: float) -> None:
        self._check_actions(actions)
        if chosen not in actions:
            raise ValueError("選んだ行動は選択肢に含まれていなければなりません")
        if not math.isfinite(ret):
            raise ValueError("報酬は有限な値にしてください")
        probs = self.probs(actions)
        for action in actions:
            indicator = 1.0 if action == chosen else 0.0
            current = self._theta.get(action, 0.0)
            self._theta[action] = current + self.learning_rate * ret * (
                indicator - probs[action]
            )

    # JSON-like comment
    # {
    #   "責務": { "_check_actions": "選択肢が空や重複していないかを確かめる" },
    #   "処理": [
    #     "行動が空なら ValueError にする",
    #     "行動の重複があれば ValueError にする"
    #   ],
    #   "引数": { "actions": "行動の文字列のリスト" },
    #   "戻り値": "なし",
    #   "副作用": "なし",
    #   "エラー": { "ValueError": "行動が空、または重複している場合" }
    # }
    @staticmethod
    def _check_actions(actions: list[str]) -> None:
        if not actions:
            raise ValueError("行動が空です")
        if len(set(actions)) != len(actions):
            raise ValueError("行動に重複があります")
