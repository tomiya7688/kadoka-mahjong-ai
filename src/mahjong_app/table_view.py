"""AI に渡す、1家の視点の卓の状態（TableView）。

MJAI のイベントから組み立てられる情報だけを持つ。提供（serve・Botzone・MJAI Server 以外）の差し込み口は、この形に統一する。
核（mahjong パッケージ）の StateView は、シミュレータと学習の内部で使い、提供の境界では使わない（ADR-0021）。
"""

from dataclasses import dataclass, field

# 家の数
SEAT_COUNT = 4


@dataclass(frozen=True)
class TableView:
    # JSON-like comment
    # {
    #   "責務": { "TableView": "1家の視点の卓の状態（MJAI から分かる公開情報）を保持する" },
    #   "フィールド": {
    #     "seat": "自分の座席（0〜3）",
    #     "counts": "自分の門前の牌の種類ごとの枚数（長さ34、打牌の前の枚数）",
    #     "fixed_melds": "自分の副露の数（槓を含む）",
    #     "dora_kinds": "ドラ表示牌の種類（重複を含む）。表示牌からドラへの変換は _dora_total に任せる",
    #     "discards": "各家の打牌の種類の列（捨てた順。自分の分も含む）",
    #     "riichi": "各家が立直をしているか（座席の順）",
    #     "round_wind": "場風（0 東、1 南、2 西、3 北）",
    #     "seat_wind": "自風（0 東、1 南、2 西、3 北）"
    #   },
    #   "補足": ["他家の手牌は含めない。赤い5の区別は counts に含めない（種類だけ）"]
    # }
    seat: int
    counts: tuple
    fixed_melds: int
    dora_kinds: tuple = ()
    discards: tuple = field(default=((), (), (), ()))
    riichi: tuple = (False, False, False, False)
    round_wind: int = 0
    seat_wind: int = 0
