"""例のAI。利用者が形を真似できるように、単純な規則で打牌を選ぶ。

強さは目的にしない。使い方は `ai_api.load_policy("src/mahjong/sample_ai.py:pick_min_shanten")` のように指定する。
"""

from mahjong.state_view import StateView


# JSON-like comment
# {
#   "責務": { "pick_min_shanten": "和了できるなら和了し、そうでなければ捨てた後の向聴数が最も小さい打牌を選ぶ" },
#   "処理": [
#     "合法な行動にツモ和了があれば、それを返す",
#     "ロン和了があれば、それを返す",
#     "打牌の候補のうち、捨てた後の向聴数が最も小さく、同じなら牌の種類が小さいものを選ぶ",
#     "打牌がなければ、見送りを返す"
#   ],
#   "引数": { "view": "1家の視点の状態ビュー" },
#   "戻り値": { "action": "合法な行動の辞書" }
# }
def pick_min_shanten(view: StateView) -> dict:
    legal = list(view.legal)
    # 和了は必ず選ぶ
    for action in legal:
        if action["type"] in ("tsumo", "ron"):
            return action
    discards = [action for action in legal if action["type"] == "discard"]
    if not discards:
        # 打牌がなければ、見送り（ロンの窓で、和了しない場合）
        return {"type": "pass"}
    # 捨てた後の向聴数が小さい打牌を選ぶ（同じなら牌の種類の小さい方）
    def key(action: dict):
        return (view.discard_shanten.get(action["kind"], 99), action["kind"])
    return min(discards, key=key)
