"""Q学習（行動価値の更新）による学習部品。

状態（文字列の鍵）と行動（打牌の文字列）の組の価値 Q(s, a) を表で持ち、報酬から更新する。
標準ライブラリだけを使う。表は JSON で読み書きできる。
レジストリや COMPONENTS には登録しない。
"""

import json
import math
import os
import tempfile

# 既定の学習率（α）と割引率（γ）
DEFAULT_ALPHA = 0.1
DEFAULT_GAMMA = 0.9

# 表の保存形式の版（この版の形式だけを読む）
QTABLE_FORMAT = 1


# JSON-like comment
# {
#   "責務": { "_check_rate": "学習率や割引率など、0以上1以下の有限な実数かを検査する" },
#   "処理": [
#     "bool・数値でない値は ValueError にする",
#     "有限でない値、0未満、1を超える値は ValueError にする"
#   ],
#   "引数": { "name": "検査する値の名前（エラー文に使う）", "value": "検査する値" },
#   "戻り値": { "value": "float にした値" },
#   "エラー": { "ValueError": "数値でない、有限でない、0未満、1を超える場合" },
#   "副作用": "なし"
# }
def _check_rate(name: str, value: object) -> float:
    # JSON の true などを数値として扱わないため、bool は除く
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数値でなければなりません: {value!r}")
    number = float(value)
    if not math.isfinite(number) or number < 0 or number > 1:
        raise ValueError(f"{name} は 0 以上 1 以下の有限な値にしてください: {value!r}")
    return number


# JSON-like comment
# {
#   "責務": { "QTable": "状態と行動の組の価値 Q(s, a) を表で持ち、Q学習の更新と行動の選択を行う" },
#   "処理": [
#     "学習率 alpha と割引率 gamma を検査して保持する",
#     "表は {状態: {行動: 価値}} の辞書で持ち、未登録の組の価値は 0 とみなす"
#   ],
#   "フィールド": {
#     "alpha": "学習率（0以上1以下）",
#     "gamma": "割引率（0以上1以下）",
#     "values": "状態から、行動と価値の辞書への入れ子の辞書"
#   },
#   "エラー": { "ValueError": "alpha や gamma が 0以上1以下の有限な数でない場合" },
#   "副作用": "なし（表は呼び出し側が update で更新する）",
#   "補足": ["既定は alpha=0.1、gamma=0.9"]
# }
class QTable:
    # JSON-like comment
    # {
    #   "責務": { "__init__": "学習率と割引率を検査して、空の表を作る" },
    #   "処理": ["alpha と gamma を _check_rate で検査し、values を空の辞書にする"],
    #   "引数": {
    #     "alpha": "学習率（既定 0.1）",
    #     "gamma": "割引率（既定 0.9）"
    #   },
    #   "戻り値": { "self": "空の表" },
    #   "エラー": { "ValueError": "alpha や gamma が 0以上1以下の有限な数でない場合" },
    #   "副作用": "なし"
    # }
    def __init__(self, alpha: float = DEFAULT_ALPHA, gamma: float = DEFAULT_GAMMA) -> None:
        self.alpha = _check_rate("alpha", alpha)
        self.gamma = _check_rate("gamma", gamma)
        self.values: dict[str, dict[str, float]] = {}

    # JSON-like comment
    # {
    #   "責務": { "get": "状態と行動の組の価値を返す（未登録なら 0.0）" },
    #   "処理": ["表に (state, action) があればその価値を返し、無ければ 0.0 を返す（表は変更しない）"],
    #   "引数": { "state": "状態の鍵", "action": "打牌などの行動の文字列" },
    #   "戻り値": { "value": "Q(s, a)" },
    #   "副作用": "なし"
    # }
    def get(self, state: str, action: str) -> float:
        return self.values.get(state, {}).get(action, 0.0)

    # JSON-like comment
    # {
    #   "責務": { "update": "1回の遷移から Q(s, a) を Q学習の式で更新する" },
    #   "処理": [
    #     "next_actions が空なら、次の状態の最大価値 max は 0 とする",
    #     "空でなければ、next_actions の中の a' の Q(s', a') の最大値を max とする",
    #     "Q(s, a) を Q(s, a) + alpha * (reward + gamma * max - Q(s, a)) に置き換える"
    #   ],
    #   "引数": {
    #     "state": "更新前の状態 s",
    #     "action": "選んだ行動 a",
    #     "reward": "得た報酬 r（有限な実数）",
    #     "next_state": "次の状態 s'",
    #     "next_actions": "次の状態で取れる行動の一覧"
    #   },
    #   "戻り値": { "value": "更新後の Q(s, a)" },
    #   "エラー": { "ValueError": "reward が数値でない、または有限でない場合" },
    #   "副作用": "表の (state, action) の値を書き換える"
    # }
    def update(
        self,
        state: str,
        action: str,
        reward: float,
        next_state: str,
        next_actions: list[str],
    ) -> float:
        if isinstance(reward, bool) or not isinstance(reward, (int, float)):
            raise ValueError(f"報酬は数値でなければなりません: {reward!r}")
        if not math.isfinite(float(reward)):
            raise ValueError(f"報酬は有限な値でなければなりません: {reward!r}")
        # 次の状態で取れる行動がなければ、将来の価値は 0 とみなす
        if next_actions:
            best_next = max(self.get(next_state, a) for a in next_actions)
        else:
            best_next = 0.0
        current = self.get(state, action)
        new_value = current + self.alpha * (float(reward) + self.gamma * best_next - current)
        self.values.setdefault(state, {})[action] = new_value
        return new_value

    # JSON-like comment
    # {
    #   "責務": { "best_action": "状態で最も価値の高い行動を一つ返す" },
    #   "処理": [
    #     "actions が空なら ValueError にする",
    #     "各行動の価値 get(state, a) を求め、最大のものを返す",
    #     "同点は actions の並びの先頭を返す（厳密に大きい時だけ更新する）"
    #   ],
    #   "引数": {
    #     "state": "状態の鍵",
    #     "actions": "選べる行動の一覧（並びが同点の順位になる）"
    #   },
    #   "戻り値": { "action": "最も価値の高い行動" },
    #   "エラー": { "ValueError": "actions が空の場合" },
    #   "副作用": "なし"
    # }
    def best_action(self, state: str, actions: list[str]) -> str:
        if not actions:
            raise ValueError("行動の一覧が空です")
        best = actions[0]
        best_value = self.get(state, best)
        for action in actions[1:]:
            value = self.get(state, action)
            if value > best_value:
                best = action
                best_value = value
        return best

    # JSON-like comment
    # {
    #   "責務": { "to_dict": "表と係数を、JSON に書ける辞書にする" },
    #   "処理": ["format（版）、alpha、gamma、values を辞書に入れて返す（values は複製する）"],
    #   "戻り値": { "data": "format・alpha・gamma・values を持つ辞書" },
    #   "副作用": "なし"
    # }
    def to_dict(self) -> dict:
        return {
            "format": QTABLE_FORMAT,
            "alpha": self.alpha,
            "gamma": self.gamma,
            "values": {state: dict(actions) for state, actions in self.values.items()},
        }

    # JSON-like comment
    # {
    #   "責務": { "from_dict": "to_dict の形の辞書から、表を作り直す" },
    #   "処理": [
    #     "data が辞書で、format が QTABLE_FORMAT（1）と一致することを確かめる（bool は不一致とする）",
    #     "alpha と gamma を _check_rate で検査する",
    #     "values が状態から行動と価値の辞書への辞書であることを確かめ、価値を float にする"
    #   ],
    #   "引数": { "data": "to_dict の形の辞書（JSON を読んだ結果）" },
    #   "戻り値": { "table": "作り直した QTable" },
    #   "エラー": { "ValueError": "形式が違う、format が 1 でない、係数が不正、価値が数値でない・有限でない場合" },
    #   "副作用": "なし（入力の辞書を変更しない）"
    # }
    @classmethod
    def from_dict(cls, data: dict) -> "QTable":
        if not isinstance(data, dict):
            raise ValueError("Q表は JSON の辞書でなければなりません")
        version = data.get("format")
        if isinstance(version, bool) or version != QTABLE_FORMAT:
            raise ValueError(f"Q表の format は {QTABLE_FORMAT} でなければなりません: {version!r}")
        table = cls(alpha=data.get("alpha", DEFAULT_ALPHA), gamma=data.get("gamma", DEFAULT_GAMMA))
        values = data.get("values")
        if not isinstance(values, dict):
            raise ValueError("Q表の values は辞書でなければなりません")
        for state, actions in values.items():
            if not isinstance(actions, dict):
                raise ValueError(f"Q表の行動の辞書が不正です: {state}")
            row: dict[str, float] = {}
            for action, value in actions.items():
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError(f"価値は数値でなければなりません: {value!r}")
                number = float(value)
                if not math.isfinite(number):
                    raise ValueError(f"価値は有限な値でなければなりません: {value!r}")
                row[action] = number
            table.values[state] = row
        return table


# JSON-like comment
# {
#   "責務": { "save_qtable": "Q表を JSON ファイルとして書く" },
#   "処理": [
#     "table.to_dict() を JSON の文字列にする",
#     "同じディレクトリに一時ファイルを作って書き、os.replace で目的のパスへ置き換える",
#     "置き換えに失敗したら一時ファイルを消し、例外をそのまま伝える"
#   ],
#   "引数": {
#     "path": "書き出す先のパス",
#     "table": "保存する QTable"
#   },
#   "副作用": "一時ファイルを経由して、パスのファイルを上書きする"
# }
def save_qtable(path: str, table: QTable) -> None:
    text = json.dumps(table.to_dict(), ensure_ascii=False, indent=2) + "\n"
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".qtable-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        # 置き換えられなかった一時ファイルは残さない（消せなくても元の例外を優先する）
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


# JSON-like comment
# {
#   "責務": { "load_qtable": "JSON ファイルから Q表を読む" },
#   "処理": ["ファイルを JSON として読み、QTable.from_dict で検査して作り直す"],
#   "引数": { "path": "読み込む Q表ファイルのパス" },
#   "戻り値": { "table": "読み込んだ QTable" },
#   "エラー": { "ValueError": "QTable.from_dict の検査に通らない場合（JSON として読めない場合は json.JSONDecodeError）" },
#   "副作用": "ファイルを読む"
# }
def load_qtable(path: str) -> QTable:
    with open(path, encoding="utf-8") as stream:
        data = json.load(stream)
    return QTable.from_dict(data)
