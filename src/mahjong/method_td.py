"""TD学習（時間差学習）による状態の値の更新（学習の部品）。

状態の特徴（手牌の文字列などの単純な表現）を鍵にした値表を持ち、遷移ごとに値を更新する。
標準ライブラリだけを使い、レジストリや COMPONENTS には登録しない。
"""

import json
import math

# 学習率の既定値
DEFAULT_ALPHA = 0.1
# 割引率の既定値
DEFAULT_GAMMA = 0.9


# JSON-like comment
# {
#   "責務": { "TDValueTable": "状態の特徴を鍵にした値表を持ち、TD(0)の式で値を更新する" },
#   "処理": [
#     "学習率 alpha が 0 より大きく 1 以下、割引率 gamma が 0 以上 1 以下であることを確かめる",
#     "空の値表を作る（未知の状態の値は 0 とみなす）"
#   ],
#   "引数": {
#     "alpha": "学習率（0 より大きく 1 以下、既定 0.1）",
#     "gamma": "割引率（0 以上 1 以下、既定 0.9）"
#   },
#   "フィールド": {
#     "alpha": "学習率",
#     "gamma": "割引率",
#     "table": "状態の特徴（文字列）から値（float）への辞書"
#   },
#   "エラー": { "ValueError": "alpha が 0 以下か 1 より大きい、または gamma が 0 未満か 1 より大きい場合" },
#   "副作用": "なし"
# }
class TDValueTable:
    def __init__(self, alpha: float = DEFAULT_ALPHA, gamma: float = DEFAULT_GAMMA) -> None:
        if not (0.0 < alpha <= 1.0):
            raise ValueError("学習率は 0 より大きく 1 以下にしてください")
        if not (0.0 <= gamma <= 1.0):
            raise ValueError("割引率は 0 以上 1 以下にしてください")
        self.alpha = float(alpha)
        self.gamma = float(gamma)
        self.table: dict[str, float] = {}

    # JSON-like comment
    # {
    #   "責務": { "value": "状態の値を表から返す（未知の状態は 0）" },
    #   "処理": ["表に state があればその値を返し、無ければ 0.0 を返す"],
    #   "引数": { "state": "状態の特徴（文字列）" },
    #   "戻り値": { "value": "状態の値（float）" },
    #   "副作用": "なし（表は変更しない）"
    # }
    def value(self, state: str) -> float:
        return self.table.get(state, 0.0)

    # JSON-like comment
    # {
    #   "責務": { "update": "遷移 prev_state -> next_state の報酬から、prev_state の値を TD(0) の式で更新する" },
    #   "処理": [
    #     "報酬が有限でなければ ValueError にする",
    #     "target = reward + gamma * V(next_state) を求める（未知の状態の値は 0）",
    #     "V(prev_state) += alpha * (target - V(prev_state)) を表に書き込む",
    #     "更新後の V(prev_state) を返す"
    #   ],
    #   "引数": {
    #     "prev_state": "遷移元の状態の特徴（文字列）",
    #     "reward": "遷移で得た報酬（有限な実数）",
    #     "next_state": "遷移先の状態の特徴（文字列）"
    #   },
    #   "戻り値": { "value": "更新後の prev_state の値（float）" },
    #   "エラー": { "ValueError": "reward が有限でない場合（表は変更しない）" },
    #   "副作用": "表の prev_state の値を書き換える",
    #   "補足": ["next_state が prev_state と同じでも、更新前の値で target を計算する"]
    # }
    def update(self, prev_state: str, reward: float, next_state: str) -> float:
        if not math.isfinite(reward):
            raise ValueError("報酬は有限な値でなければなりません")
        # 更新前の値で目標を作る（同じ状態への遷移でも式どおりになる）
        target = reward + self.gamma * self.value(next_state)
        current = self.value(prev_state)
        new_value = current + self.alpha * (target - current)
        self.table[prev_state] = new_value
        return new_value


# JSON-like comment
# {
#   "責務": { "write_table": "値表を JSON ファイルとして書く" },
#   "処理": [
#     "学習率・割引率・表を {\"format\": 1, \"alpha\", \"gamma\", \"table\"} の形の JSON にする",
#     "指定したパスへ UTF-8 で書き出す"
#   ],
#   "引数": {
#     "path": "書き出す先のパス",
#     "table": "TDValueTable のインスタンス"
#   },
#   "戻り値": "なし",
#   "副作用": "パスのファイルを上書きする",
#   "補足": ["読み込みは read_table が行う"]
# }
def write_table(path: str, table: TDValueTable) -> None:
    data = {
        "format": 1,
        "alpha": table.alpha,
        "gamma": table.gamma,
        "table": table.table,
    }
    with open(path, "w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


# JSON-like comment
# {
#   "責務": { "read_table": "write_table で書いた JSON ファイルから値表を復元する" },
#   "処理": [
#     "JSON を読み、トップレベルが辞書で format が 1 であることを確かめる",
#     "alpha・gamma で TDValueTable を作る（範囲外なら ValueError）",
#     "table が辞書で、値がすべて有限な数（bool は除く）であることを確かめて復元する"
#   ],
#   "引数": { "path": "読み込むファイルのパス" },
#   "戻り値": { "table": "復元した TDValueTable" },
#   "エラー": { "ValueError": "形式が違う、format が 1 でない、値が不正な場合（JSON として読めない場合は json.JSONDecodeError）" },
#   "副作用": "ファイルを読む"
# }
def read_table(path: str) -> TDValueTable:
    with open(path, encoding="utf-8") as stream:
        data = json.load(stream)
    if not isinstance(data, dict):
        raise ValueError("値表のファイルは JSON の辞書でなければなりません")
    version = data.get("format")
    if isinstance(version, bool) or version != 1:
        raise ValueError(f"値表のファイルの format は 1 でなければなりません: {version!r}")
    table_data = data.get("table")
    if not isinstance(table_data, dict):
        raise ValueError("値表のファイルの table は辞書でなければなりません")
    table = TDValueTable(alpha=data.get("alpha", DEFAULT_ALPHA), gamma=data.get("gamma", DEFAULT_GAMMA))
    for state, value in table_data.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"値は数値でなければなりません: {state}={value!r}")
        if not math.isfinite(float(value)):
            raise ValueError(f"値は有限な数でなければなりません: {state}={value!r}")
        table.table[state] = float(value)
    return table
