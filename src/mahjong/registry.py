"""駒価値、手牌の多様性、降りの安全度、確定石、カウンティングの部品を、名前で引けるように登録する場所。

設計: docs/features/ai-components.md
components.py は method_* を import できない（method_* が components の WIN_SCORE と action_key を import しているため、循環 import になる）。
そこで登録をこのモジュールに置く。components.COMPONENTS（既定の部品）は変えないので、make_policy の既定の動きも変わらない。
"""

from mahjong.components import COMPONENTS, Component
from mahjong.method_count import CountComponent
from mahjong.method_diversity import DiversityComponent
from mahjong.method_material import MaterialComponent
from mahjong.method_pairs import PairsComponent
from mahjong.method_safety import SafetyComponent
from mahjong.method_stable import StableComponent

# JSON-like comment
# {
#   "責務": { "EXTENDED_COMPONENTS": "既定の部品に、駒価値（material）、手牌の多様性（diversity）、降りの安全度（safety）、対子（pairs）、確定石（stable）、カウンティング（count）を加えた登録（部品の名前 → 部品）" },
#   "処理": [
#     "既定の部品（COMPONENTS）の内容を先に入れる",
#     "material、diversity、safety、pairs、stable、count を加える"
#   ],
#   "フィールド": { "EXTENDED_COMPONENTS": "部品の名前から部品への辞書。combine に渡せば、重みで拡張の部品を使える" },
#   "補足": [
#     "COMPONENTS 自体は変えない（make_policy の既定の動きを保つため）",
#     "この登録を使うのは、重みに material、diversity、safety、pairs、stable、count のいずれかを指定する場合だけ"
#   ]
# }
EXTENDED_COMPONENTS: dict[str, Component] = {
    **COMPONENTS,
    "material": MaterialComponent(),
    "count": CountComponent(),
    "diversity": DiversityComponent(),
    "safety": SafetyComponent(),
    "pairs": PairsComponent(),
    "stable": StableComponent(),
}
