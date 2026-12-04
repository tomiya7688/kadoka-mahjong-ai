"""認識・推論・操作のあいだの入出力の形式（JSON）。

- 観測（Observation）: 1家から見える局の状態。他家の手牌は含めない（公開情報だけ）。
- 行動（Action）: 推論が返す、1つの操作。合法な行動の中から選ぶ。

どちらも JSON の文字列に変換でき、読み戻したときに同じ値になることをテストで確かめる。
形式の説明は docs/features/io-format.md を参照する。
"""

import json

from mahjong.dora import indicator_kinds
from mahjong.reference import RoundState
from mahjong.wall import tile_kind

# 形式の版。形式を変えたときに増やす
FORMAT_VERSION = 1
# 行動の種類
ACTION_DISCARD = "discard"
ACTION_TSUMO = "tsumo"
ACTION_RON = "ron"
ACTION_PASS = "pass"
ACTION_TYPES = (ACTION_DISCARD, ACTION_TSUMO, ACTION_RON, ACTION_PASS)


# JSON-like comment
# {
#   "責務": { "observe": "1家から見える局の状態を、公開情報だけの辞書にする" },
#   "処理": [
#     "自分の手牌と副露は全て含める",
#     "他家の手牌は枚数だけを含め、牌の種類は含めない",
#     "捨て牌、副露、立直、点数（局の状態に持たない場合は含めない）、表示牌は公開情報として含める"
#   ],
#   "引数": { "state": "局の状態（参照経路）", "seat": "見る家の座席（0〜3）" },
#   "戻り値": { "observation": "観測の辞書（JSON にできる値だけ）" }
# }
def observe(state: RoundState, seat: int) -> dict:
    dora, ura = indicator_kinds(state.wall, state.kans)
    hands_size = [len(hand) for hand in state.hands]
    return {
        "version": FORMAT_VERSION,
        "seat": seat,
        "turn": state.turn,
        "own_hand": list(state.hands[seat]),
        "own_melds": [[kind_type, kind] for kind_type, kind in state.melds[seat]],
        "other_hand_sizes": {str(other): hands_size[other] for other in range(4) if other != seat},
        "discards": [list(discards) for discards in state.discards],
        "melds": [[[kind_type, kind] for kind_type, kind in melds] for melds in state.melds],
        "riichi": list(state.riichi),
        "dora_indicators": dora,
        "ura_indicators": ura,
        "wall_left": len(state.wall) - state.draw_pos - 14,
        "result": None if state.result is None else list(state.result[:1]),
    }


# JSON-like comment
# {
#   "責務": { "legal_actions": "1家が、今の局の状態でできる行動の一覧を作る（打牌とツモ和了）" },
#   "処理": ["手番の家なら、手牌の各種類の打牌を並べる", "ツモ和了の形なら、ツモ和了を加える", "手番でなければ行動はない（ロンと副露の窓は含まない）"],
#   "引数": { "state": "局の状態", "seat": "行動する家の座席" },
#   "戻り値": { "actions": "行動の辞書の列" }
# }
def legal_actions(state: RoundState, seat: int) -> list[dict]:
    if state.result is not None or state.turn != seat:
        return []
    actions = [{"type": ACTION_DISCARD, "kind": kind, "riichi": False} for kind in sorted(set(state.hands[seat]))]
    return actions


# JSON-like comment
# {
#   "責務": { "action_is_legal": "行動が、合法な行動の一覧の中にあるかを判定する" },
#   "引数": { "action": "推論が返した行動の辞書", "legal": "合法な行動の辞書の列" },
#   "戻り値": { "legal": "合法なら真" }
# }
def action_is_legal(action: dict, legal: list[dict]) -> bool:
    return action in legal


# JSON-like comment
# {
#   "責務": { "dump": "観測または行動を、JSON の文字列にする" },
#   "引数": { "value": "観測または行動の辞書" },
#   "戻り値": { "text": "JSON の文字列（キーは並べ替える）" }
# }
def dump(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


# JSON-like comment
# {
#   "責務": { "load_action": "JSON の文字列から行動を読み、形式を確かめる" },
#   "処理": ["JSON として読む", "行動の種類が既知か確かめる", "打牌なら牌の種類（0〜33）と立直の真偽を確かめる"],
#   "引数": { "text": "行動の JSON の文字列" },
#   "戻り値": { "action": "行動の辞書" },
#   "エラー": { "ValueError": "形式が正しくない" }
# }
def load_action(text: str) -> dict:
    action = json.loads(text)
    if not isinstance(action, dict) or action.get("type") not in ACTION_TYPES:
        raise ValueError(f"行動の種類が不正です: {text}")
    if action["type"] == ACTION_DISCARD:
        kind = action.get("kind")
        if not isinstance(kind, int) or not 0 <= kind < 34 or not isinstance(action.get("riichi", False), bool):
            raise ValueError(f"打牌の形式が不正です: {text}")
    return action
