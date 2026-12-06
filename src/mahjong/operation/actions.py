"""行動（打牌、見送りなど）と、画面の操作（クリックやキー入力）の対応。

位置は、取り込んだ画像の大きさに対する割合（0 以上 1 未満）で書く。画面の大きさが変わっても使える（ADR-0009）。
定義は JSON で書き、読み込んだときに検査する。定義のない行動は、操作せずに誤りにする。

定義の例:
  {
    "actions": {
      "pass": [{"type": "click", "x": 0.5, "y": 0.9}],
      "confirm": [{"type": "key", "key": "Return"}]
    }
  }
"""

import json
from dataclasses import dataclass
from pathlib import Path

from mahjong.operation.events import KeyTap, click_events
from mahjong.operation.hotkey import is_known_key


@dataclass(frozen=True)
class ClickStep:
    """画像の割合の位置をクリックする手順。

    フィールド:
        x: 横の割合（0 以上 1 未満）
        y: 縦の割合（0 以上 1 未満）
    """

    x: float
    y: float


@dataclass(frozen=True)
class KeyStep:
    """キーを押して離す手順。

    フィールド:
        key: キーの名前（送れる名前）
    """

    key: str


# JSON-like comment
# {
#   "責務": { "fraction_to_pixel": "割合の位置を、画像の画素の位置に変える（画像の内側に収まる）" },
#   "引数": { "fraction": "割合（0 以上 1 未満）", "size": "画像の大きさの一方（画素）" },
#   "戻り値": { "pixel": "画素の位置（0 以上 size 未満）" },
#   "エラー": { "ValueError": "割合が 0 以上 1 未満でない" }
# }
def fraction_to_pixel(fraction: float, size: int) -> int:
    if not (0 <= fraction < 1):
        raise ValueError(f"割合は 0 以上 1 未満にする: {fraction}")
    return min(int(fraction * size), size - 1)


class ActionMap:
    """行動の名前から、手順の列への対応。

    フィールド:
        actions: 行動の名前から手順の列（タプル）への辞書
    """

    # JSON-like comment
    # {
    #   "責務": { "__init__": "行動の対応を受け取り、検査する" },
    #   "引数": { "actions": "行動の名前から手順の列への辞書" },
    #   "エラー": { "ValueError": "行動の名前が空、手順が空、手順の値が不正のいずれか" }
    # }
    def __init__(self, actions: dict) -> None:
        for name, steps in actions.items():
            if not name:
                raise ValueError("行動の名前が空")
            if not steps:
                raise ValueError(f"行動 {name} に手順が無い")
            for step in steps:
                _check_step(step)
        self.actions = {name: tuple(steps) for name, steps in actions.items()}

    # JSON-like comment
    # {
    #   "責務": { "events": "行動を、画面の入力の列に変える" },
    #   "引数": { "name": "行動の名前", "image_size": "取り込んだ画像の大きさ（幅、高さ）", "region": "画面の範囲（Rect）" },
    #   "戻り値": { "events": "入力の列" },
    #   "エラー": { "KeyError": "定義のない行動", "OutOfRegionError": "位置が画面の範囲の外" }
    # }
    def events(self, name: str, image_size: tuple, region) -> list:
        if name not in self.actions:
            raise KeyError(f"定義のない行動: {name}")
        out: list = []
        for step in self.actions[name]:
            if isinstance(step, ClickStep):
                px = fraction_to_pixel(step.x, image_size[0])
                py = fraction_to_pixel(step.y, image_size[1])
                out.extend(click_events(px, py, image_size, region))
            else:
                out.append(KeyTap(step.key))
        return out


# JSON-like comment
# {
#   "責務": { "_check_step": "手順の値（ClickStep か KeyStep）を検査する" },
#   "引数": { "step": "検査する手順" },
#   "エラー": { "ValueError": "値が不正（割合の範囲外、知らないキー、知らない手順）" }
# }
def _check_step(step) -> None:
    if isinstance(step, ClickStep):
        fraction_to_pixel(step.x, 1)
        fraction_to_pixel(step.y, 1)
    elif isinstance(step, KeyStep):
        if not is_known_key(step.key):
            raise ValueError(f"送れないキー: {step.key}")
    else:
        raise ValueError(f"知らない手順: {step!r}")


# JSON-like comment
# {
#   "責務": { "action_map_from_dict": "JSON から読んだ辞書（行動の名前から手順の辞書の列）を、検査した ActionMap にする" },
#   "引数": { "data": "{\"actions\": {...}} の形の辞書" },
#   "戻り値": { "action_map": "検査済みの行動の対応" },
#   "エラー": { "ValueError": "形が違う、手順の型が違う、値が不正のいずれか" }
# }
def action_map_from_dict(data: dict) -> ActionMap:
    if set(data) != {"actions"} or not isinstance(data["actions"], dict):
        raise ValueError("行動の定義は {\"actions\": {...}} の形にする")
    actions = {}
    for name, raw_steps in data["actions"].items():
        if not isinstance(raw_steps, list):
            raise ValueError(f"行動 {name} の手順は、一覧にする")
        steps = []
        for raw in raw_steps:
            kind = raw.get("type") if isinstance(raw, dict) else None
            if kind == "click" and set(raw) == {"type", "x", "y"}:
                steps.append(ClickStep(float(raw["x"]), float(raw["y"])))
            elif kind == "key" and set(raw) == {"type", "key"}:
                steps.append(KeyStep(str(raw["key"])))
            else:
                raise ValueError(f"行動 {name} の手順が正しくない: {raw!r}")
        actions[name] = steps
    return ActionMap(actions)


# JSON-like comment
# {
#   "責務": { "load_action_map": "行動の定義の JSON ファイルを読み、検査した対応を返す" },
#   "引数": { "path": "定義のファイルの場所" },
#   "戻り値": { "action_map": "検査済みの行動の対応" },
#   "エラー": { "ValueError": "JSON として読めない、または定義の誤り", "FileNotFoundError": "ファイルが無い" }
# }
def load_action_map(path: Path) -> ActionMap:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"行動の定義が JSON として読めない: {error}") from error
    if not isinstance(data, dict):
        raise ValueError("行動の定義の中身は、オブジェクトにする")
    return action_map_from_dict(data)
