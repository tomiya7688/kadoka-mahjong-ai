"""操作の設定（緊急停止の組み合わせ、確認モード）を、JSON の設定ファイルから読む。

設定ファイルは、明示された場所だけを読む（自動で探さない）。ファイルが無いときは既定値を使う。
不正な値、知らない項目は誤りにする（黙って既定値に戻さない）。

設定ファイルの例:
  {
    "emergency_hotkey": "Control_L+Alt_L+Escape",
    "confirm": true,
    "confirm_batch": 1
  }
"""

import json
from dataclasses import dataclass
from pathlib import Path

from mahjong.operation.confirm import CONFIRM_BY_DEFAULT, make_gate
from mahjong.operation.hotkey import EMERGENCY_KEYS, parse_hotkey

KNOWN_FIELDS = frozenset({"emergency_hotkey", "confirm", "confirm_batch"})


@dataclass(frozen=True)
class OperationSettings:
    """操作の設定。値は読み込み時に検査済み。

    フィールド:
        emergency_hotkey: 緊急停止の組み合わせ（キーの名前の組）
        confirm: 確認モードを使うか
        confirm_batch: 確認の単位（1 以上）
    """

    emergency_hotkey: tuple = EMERGENCY_KEYS
    confirm: bool = CONFIRM_BY_DEFAULT
    confirm_batch: int = 1

    # JSON-like comment
    # {
    #   "責務": { "make_gate": "この設定で、確認の門を作る（確認しない設定なら None）" },
    #   "戻り値": { "gate": "確認の門、または None" },
    #   "エラー": { "ValueError": "承認の単位が不正（作るときに検査される）" }
    # }
    def make_gate(self, approve=None):
        return make_gate(enabled=self.confirm, batch=self.confirm_batch, approve=approve)


# JSON-like comment
# {
#   "責務": { "settings_from_dict": "JSON から読んだ辞書を、検査した設定に変える" },
#   "引数": { "data": "項目名から値への辞書" },
#   "戻り値": { "settings": "検査済みの設定" },
#   "エラー": {
#     "ValueError": "知らない項目、値の型が違う、組み合わせが不正、承認の単位が1未満のいずれか"
#   }
# }
def settings_from_dict(data: dict) -> OperationSettings:
    unknown = set(data) - KNOWN_FIELDS
    if unknown:
        raise ValueError(f"知らない設定の項目: {sorted(unknown)}")
    hotkey = EMERGENCY_KEYS
    if "emergency_hotkey" in data:
        if not isinstance(data["emergency_hotkey"], str):
            raise ValueError("emergency_hotkey は文字列にする")
        hotkey = parse_hotkey(data["emergency_hotkey"])
    confirm = CONFIRM_BY_DEFAULT
    if "confirm" in data:
        if not isinstance(data["confirm"], bool):
            raise ValueError("confirm は真か偽にする")
        confirm = data["confirm"]
    batch = 1
    if "confirm_batch" in data:
        value = data["confirm_batch"]
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise ValueError("confirm_batch は1以上の整数にする")
        batch = value
    return OperationSettings(emergency_hotkey=hotkey, confirm=confirm, confirm_batch=batch)


# JSON-like comment
# {
#   "責務": { "load_settings": "明示された JSON の設定ファイルを読む。パスが無ければ既定値を返す" },
#   "引数": { "path": "設定ファイルのパス（None なら既定値）" },
#   "戻り値": { "settings": "検査済みの設定" },
#   "エラー": {
#     "ValueError": "JSON として読めない、または settings_from_dict の誤り",
#     "FileNotFoundError": "パスを指定したのにファイルが無い"
#   }
# }
def load_settings(path: Path | None) -> OperationSettings:
    if path is None:
        return OperationSettings()
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"設定ファイルが JSON として読めない: {error}") from error
    if not isinstance(data, dict):
        raise ValueError("設定ファイルの中身は、項目の辞書（JSON のオブジェクト）にする")
    return settings_from_dict(data)
