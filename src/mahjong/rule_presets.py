"""ルールのプリセット（雀魂の段位戦、天鳳の段位戦）をデータとして持つ。

対戦検証と学習リーグで選べるように、値だけを不変のデータクラス（RulePreset）で表す。
エンジンの動きは変えない。プリセットを対局へ配線する作業は別に行う。
値の出典は docs/decisions/0025-learning-league-rules.md を正とする。
"""

from dataclasses import dataclass

from mahjong.rules import RuleSet

# 既定のプリセットの名前（雀魂の段位戦）
DEFAULT_PRESET = "mahjongsoul_dan"


@dataclass(frozen=True)
class RulePreset:
    # JSON-like comment
    # {
    #   "責務": { "RulePreset": "ルールのプリセットの値を、変更しない形で保持する" },
    #   "フィールド": {
    #     "name": "プリセットの名前（PRESETS の鍵と同じ）",
    #     "label": "日本語の名前（画面や記録に出す）",
    #     "start_points": "開始点（家ごとの初期の持ち点）",
    #     "return_points": "返し点（順位の基準となる点数）",
    #     "required_points": "一位の必要点数（無ければ None）",
    #     "uma": "ウマ（千点単位。1位から4位の順。順位ウマのみ）",
    #     "red_dora": "赤ドラの枚数（合計）",
    #     "kuitan": "喰い断を認めるか（None は卓ごとに選ぶ）",
    #     "atozuke": "後付けを認めるか",
    #     "kuikae": "喰い替えを認めるか",
    #     "tobi": "飛び（持ち点がマイナス）で終了するか",
    #     "abortive_draws": "途中流局（九種九牌、四家立直、四槓散了、四風連打）を認めるか",
    #     "double_ron": "ダブロン（トリプルロンを含む）を認めるか"
    #   },
    #   "補足": [
    #     "値は生成後に変えない（frozen）",
    #     "天鳳の喰い断は卓ごとに選ぶため None にする",
    #     "天鳳の一位必要点数は 30000（サドンデスの終了条件）"
    #   ]
    # }
    name: str
    label: str
    start_points: int
    return_points: int
    required_points: int | None
    uma: tuple[int, ...]
    red_dora: int
    kuitan: bool | None
    atozuke: bool
    kuikae: bool
    tobi: bool
    abortive_draws: bool
    double_ron: bool


# プリセットの辞書（名前から値へ）。値の出典は ADR-0025 を正とする
PRESETS: dict[str, RulePreset] = {
    # 雀魂・四人麻雀・段位戦（既定）
    "mahjongsoul_dan": RulePreset(
        name="mahjongsoul_dan",
        label="雀魂・四人麻雀・段位戦",
        start_points=25000,
        return_points=25000,
        required_points=30000,
        uma=(15, 5, -5, -15),
        red_dora=3,
        kuitan=True,
        atozuke=True,
        kuikae=False,
        tobi=True,
        abortive_draws=True,
        double_ron=True,
    ),
    # 天鳳・四人打ち・段位戦（喰い断は卓ごとに選ぶ、赤ドラは各1枚で計3枚、サドンデスは30000点以上で終了）
    "tenhou_dan": RulePreset(
        name="tenhou_dan",
        label="天鳳・四人打ち・段位戦",
        start_points=25000,
        return_points=30000,
        required_points=30000,
        uma=(20, 10, -10, -20),
        red_dora=3,
        kuitan=None,
        atozuke=True,
        kuikae=False,
        tobi=True,
        abortive_draws=True,
        double_ron=True,
    ),
}


# JSON-like comment
# {
#   "責務": { "get_preset": "名前からルールのプリセットを得る" },
#   "処理": ["辞書に名前があれば、そのプリセットを返す", "無ければ ValueError にする（黙って既定へ戻さない）"],
#   "引数": { "name": "プリセットの名前（例: mahjongsoul_dan、tenhou_dan）" },
#   "戻り値": { "preset": "名前に対応する不変のプリセット" },
#   "エラー": { "ValueError": "知らないプリセットの名前" },
#   "補足": ["副作用はない"]
# }
def get_preset(name: str) -> RulePreset:
    # 名前が無ければ、使える名前を並べて誤りにする
    if name not in PRESETS:
        raise ValueError(f"知らないルールのプリセット: {name!r}（使えるのは {sorted(PRESETS)}）")
    return PRESETS[name]


# JSON-like comment
# {
#   "責務": { "to_rule_set": "プリセットの名前から、エンジン用のルールの設定（RuleSet）を得る" },
#   "処理": [
#     "get_preset で名前からプリセットを得る（知らない名前は ValueError）",
#     "red_dora が 0 なら red_fives を偽、3 なら真にする（他の値は誤りにする）",
#     "kuitan が真なら open_tanyao を真にする。None（卓ごとに選ぶ）なら RuleSet の既定値（真）を使う",
#     "ippatsu と double_riichi は RulePreset に項目が無いため、RuleSet の既定値（真）を使う"
#   ],
#   "引数": { "name": "プリセットの名前（PRESETS の鍵。例: mahjongsoul_dan、tenhou_dan）" },
#   "戻り値": { "rules": "変換したエンジン用のルールの設定（RuleSet）" },
#   "エラー": {
#     "ValueError": "知らないプリセットの名前、または赤ドラの枚数がエンジンの表せない値（0 と 3 以外）"
#   },
#   "補足": [
#     "変換しない項目（値は結果に影響しない）: start_points、return_points、required_points、uma、atozuke、kuikae、tobi、abortive_draws、double_ron",
#     "理由: RuleSet に対応する項目が無い（開始点・返し点・ウマ・飛び・途中流局・ダブロンは半荘や未実装の規則の設定）",
#     "副作用はない。同じ名前なら同じ値を返す"
#   ]
# }
def to_rule_set(name: str) -> RuleSet:
    # 名前からプリセットを得る（知らない名前はここで ValueError になる）
    preset = get_preset(name)
    # エンジンの赤い5は3枚固定のため、赤ドラの枚数は 0 か 3 だけを表せる
    if preset.red_dora not in (0, 3):
        raise ValueError(f"エンジンで表せない赤ドラの枚数: {preset.red_dora}（0 か 3 のみ）")
    # 卓ごとに選ぶ喰い断（None）は、エンジンの既定値（真）にする
    open_tanyao = True if preset.kuitan is None else preset.kuitan
    return RuleSet(red_fives=preset.red_dora > 0, open_tanyao=open_tanyao)
