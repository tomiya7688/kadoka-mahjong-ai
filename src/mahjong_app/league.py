"""AI のリーグ（登録・対戦の組み合わせ・成績の集計・記録）の初版。

1回の対戦（半荘）の中身は、外から渡す関数（play）に任せる。半荘の進行が未実装の間も、
組み合わせ・座席の均等・集計・記録・失敗の扱いを、この層だけで確かめられるようにする。
設計: docs/features/ai-league.md
"""

import itertools
import json
import math
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from mahjong.rules import preset

# 四人麻雀の座席の並び（4! = 24 通り）。同じ4人の組を、この順に回して座席を均等にする
SEAT_PERMUTATIONS = tuple(itertools.permutations(range(4)))


# JSON-like comment
# {
#   "責務": { "AiEntry": "リーグに登録する AI の1件（名前・版・読み込みの指定・ルール）を保持する" },
#   "フィールド": {
#     "name": "リーグ内で一意な名前",
#     "version": "版の番号（学習の版ごとに増やす）",
#     "spec": "読み込みの指定（「ファイルのパス:関数名」、または外部プロセスの起動コマンド）",
#     "rules": "既定のルールのプリセット名"
#   },
#   "補足": ["検査は Registry.add で行う"]
# }
@dataclass(frozen=True)
class AiEntry:
    name: str
    version: int
    spec: str
    rules: str


# JSON-like comment
# {
#   "責務": { "Registry": "リーグに登録された AI の台帳を、名前の一意性とともに保持する" },
#   "フィールド": { "entries": "名前から AiEntry への対応（登録順を保つ）" },
#   "補足": ["同じ名前の再登録は誤りにする（版を上げる場合は新しい名前ではなく、版を変えた別の記録にする）"]
# }
@dataclass
class Registry:
    entries: dict[str, AiEntry] = field(default_factory=dict)

    # JSON-like comment
    # {
    #   "責務": { "add": "AI を1件登録する" },
    #   "処理": [
    #     "名前が空、または既に登録済みなら ValueError にする",
    #     "ルールのプリセット名を検査する（不明なら preset が ValueError にする）",
    #     "台帳に加える"
    #   ],
    #   "引数": { "entry": "登録する AiEntry" },
    #   "戻り値": { "なし": "" },
    #   "エラー": { "ValueError": "名前の重複、空の名前、知らないルールのプリセット" },
    #   "副作用": "台帳を変更する（ファイルには書かない）"
    # }
    def add(self, entry: AiEntry) -> None:
        if not entry.name:
            raise ValueError("AI の名前が空です")
        if entry.name in self.entries:
            raise ValueError(f"AI の名前が重複しています: {entry.name!r}")
        preset(entry.rules)
        self.entries[entry.name] = entry

    # JSON-like comment
    # {
    #   "責務": { "names": "登録された AI の名前を、登録順に返す" },
    #   "戻り値": { "names": "名前の列（登録順）" }
    # }
    def names(self) -> list[str]:
        return list(self.entries)


# JSON-like comment
# {
#   "責務": { "MatchSpec": "1回の対戦（半荘）の入力（番号・シード・座席ごとの AI の名前・ルール）を保持する" },
#   "フィールド": {
#     "index": "リーグ内の対戦の番号（0 から）",
#     "seed": "対戦のシード（リーグのシードと番号から決まる）",
#     "seats": "座席0〜3の AI の名前",
#     "rules": "ルールのプリセット名"
#   }
# }
@dataclass(frozen=True)
class MatchSpec:
    index: int
    seed: int
    seats: tuple[str, ...]
    rules: str


# JSON-like comment
# {
#   "責務": { "check_group": "4人の組が、登録された4つの異なる AI かを確かめる" },
#   "処理": ["4つあるか", "名前が全て異なるか", "登録されているか"],
#   "引数": { "registry": "登録の台帳", "group": "4つの AI の名前の列" },
#   "エラー": { "ValueError": "4つでない、重複がある、未登録の名前がある" }
# }
def check_group(registry: Registry, group: tuple[str, ...]) -> None:
    if len(group) != 4:
        raise ValueError(f"対戦は4人の組が必要です（今は {len(group)} 人）")
    if len(set(group)) != 4:
        raise ValueError(f"同じ AI が1つの対戦に重複しています: {group}")
    for name in group:
        if name not in registry.entries:
            raise ValueError(f"未登録の AI です: {name!r}")


# JSON-like comment
# {
#   "責務": { "seat_orders": "同じ4人の組を、24通りの座席の並びで回す列を作る" },
#   "処理": ["組の名前を、座席の並び（順列）どおりに並べ替えた列を返す"],
#   "引数": { "group": "4人の名前の列" },
#   "戻り値": { "orders": "24通りの座席の並び（座席0〜3の名前の列）" }
# }
def seat_orders(group: tuple[str, ...]) -> list[tuple[str, ...]]:
    return [tuple(group[p] for p in perm) for perm in SEAT_PERMUTATIONS]


# JSON-like comment
# {
#   "責務": { "schedule_round_robin": "登録された AI の全ての4人の組について、24通りの座席で総当たりの対戦を作る" },
#   "処理": [
#     "名前を並べて、4人の組を全て作る",
#     "各組を、24通りの座席の並びで回す（座席の均等）"
#   ],
#   "引数": { "registry": "登録の台帳" },
#   "戻り値": { "groups": "対戦ごとの座席の名前（座席0〜3）の列" },
#   "補足": ["AI が4未満なら、対戦は作らない（空の列）"]
# }
def schedule_round_robin(registry: Registry) -> list[tuple[str, ...]]:
    names = sorted(registry.names())
    groups: list[tuple[str, ...]] = []
    for combo in itertools.combinations(names, 4):
        groups.extend(seat_orders(combo))
    return groups


# JSON-like comment
# {
#   "責務": { "schedule_random": "登録された AI から、シードに従って4人をランダムに選び、対戦を作る" },
#   "処理": [
#     "シードから乱数の生成器を作る",
#     "毎回、名前から4人を非復元抽出する",
#     "同じ組が何度目かで、座席の並びを順に使う（座席の均等）"
#   ],
#   "引数": {
#     "registry": "登録の台帳",
#     "count": "作る対戦の数",
#     "seed": "リーグのシード（同じシードなら同じ列になる）"
#   },
#   "戻り値": { "groups": "対戦ごとの座席の名前（座席0〜3）の列" },
#   "エラー": { "ValueError": "登録が4人未満、または対戦の数が負" }
# }
def schedule_random(registry: Registry, count: int, seed: int) -> list[tuple[str, ...]]:
    names = sorted(registry.names())
    if len(names) < 4:
        raise ValueError(f"ランダムな対戦には4人以上の AI が必要です（今は {len(names)} 人）")
    if count < 0:
        raise ValueError("対戦の数は0以上にしてください")
    rng = random.Random(seed)
    used: dict[tuple[str, ...], int] = {}
    groups: list[tuple[str, ...]] = []
    for _ in range(count):
        combo = tuple(sorted(rng.sample(names, 4)))
        turn = used.get(combo, 0)
        used[combo] = turn + 1
        groups.append(seat_orders(combo)[turn % len(SEAT_PERMUTATIONS)])
    return groups


# JSON-like comment
# {
#   "責務": { "schedule_specified": "利用者が指定した4人の組を、それぞれ指定の回数だけ、座席を回して対戦させる" },
#   "処理": [
#     "組ごとに、登録と4人の条件を確かめる",
#     "同じ組の回数を、24通りの座席の並びの順に使う"
#   ],
#   "引数": {
#     "registry": "登録の台帳",
#     "combos": "指定された4人の組（名前の列の列）",
#     "games_per_combo": "組ごとの対戦の数"
#   },
#   "戻り値": { "groups": "対戦ごとの座席の名前（座席0〜3）の列" },
#   "エラー": { "ValueError": "組が4人でない、重複、未登録の名前、対戦の数が負" }
# }
def schedule_specified(
    registry: Registry, combos: list[tuple[str, ...]], games_per_combo: int
) -> list[tuple[str, ...]]:
    if games_per_combo < 0:
        raise ValueError("対戦の数は0以上にしてください")
    groups: list[tuple[str, ...]] = []
    for combo in combos:
        check_group(registry, combo)
        for turn in range(games_per_combo):
            groups.append(seat_orders(combo)[turn % len(SEAT_PERMUTATIONS)])
    return groups


# JSON-like comment
# {
#   "責務": { "build_matches": "座席の列から、番号とシードを付けた対戦の入力を作る" },
#   "処理": [
#     "対戦の番号ごとに、リーグのシードと番号からシードを決める（順序に依らない）",
#     "各座席の AI の名前と、ルールを対戦に付ける"
#   ],
#   "引数": {
#     "groups": "対戦ごとの座席の名前の列",
#     "league_seed": "リーグのシード",
#     "rules": "ルールのプリセット名"
#   },
#   "戻り値": { "matches": "対戦の入力の列（番号順）" },
#   "補足": ["シードは番号から決まるため、並列に回しても結果は同じ"]
# }
def build_matches(groups: list[tuple[str, ...]], league_seed: int, rules: str) -> list[MatchSpec]:
    return [
        MatchSpec(index=i, seed=(league_seed * 1_000_003 + i) % (2**32), seats=group, rules=rules)
        for i, group in enumerate(groups)
    ]


# JSON-like comment
# {
#   "責務": { "MatchRecord": "1回の対戦の結果（成功なら座席の点数と順位、失敗なら理由）を保持する" },
#   "フィールド": {
#     "match": "対戦の入力（MatchSpec）",
#     "status": "ok または failed",
#     "points": "座席0〜3の点数（成功のみ）",
#     "ranks": "座席0〜3の順位（成功のみ、1が1位）",
#     "error": "失敗の理由（失敗のみ）"
#   }
# }
@dataclass(frozen=True)
class MatchRecord:
    match: MatchSpec
    status: str
    points: tuple[int, ...] | None = None
    ranks: tuple[int, ...] | None = None
    error: str | None = None

    # JSON-like comment
    # {
    #   "責務": { "to_json": "記録を、JSON Lines の1行に書ける辞書にする" },
    #   "戻り値": { "record": "JSON に変換できる辞書" }
    # }
    def to_json(self) -> dict:
        return {
            "index": self.match.index,
            "seed": self.match.seed,
            "seats": list(self.match.seats),
            "rules": self.match.rules,
            "status": self.status,
            "points": list(self.points) if self.points is not None else None,
            "ranks": list(self.ranks) if self.ranks is not None else None,
            "error": self.error,
        }


# JSON-like comment
# {
#   "責務": { "rank_seats": "座席ごとの点数から、順位（1が1位）を決める" },
#   "処理": ["点数の高い順に並べる", "同点は座席番号の小さい方を上にする", "並んだ順を1から振る"],
#   "引数": { "points": "座席0〜3の点数" },
#   "戻り値": { "ranks": "座席0〜3の順位" }
# }
def rank_seats(points: tuple[int, ...]) -> tuple[int, ...]:
    order = sorted(range(4), key=lambda seat: (-points[seat], seat))
    ranks = [0] * 4
    for position, seat in enumerate(order):
        ranks[seat] = position + 1
    return tuple(ranks)


# JSON-like comment
# {
#   "責務": { "run_league": "対戦を、番号順に1つずつ回し、結果を記録する（失敗しても止めない）" },
#   "処理": [
#     "対戦ごとに play を呼ぶ",
#     "点数が4つの整数なら、順位を付けて成功の記録にする",
#     "例外が出たら、その対戦を失敗の記録にして次へ進む",
#     "store_path があれば、記録を1件ずつ追記する"
#   ],
#   "引数": {
#     "matches": "対戦の入力の列",
#     "play": "対戦の入力を受け取り、座席0〜3の点数を返す関数",
#     "store_path": "記録を追記する JSON Lines のパス（省略可）"
#   },
#   "戻り値": { "records": "対戦の記録の列（番号順）" },
#   "副作用": "play を呼ぶ。store_path があれば、そのファイルに追記する",
#   "補足": ["直列に回す（並列化は、番号順に集計できるようにしてから行う）"]
# }
def run_league(
    matches: list[MatchSpec],
    play: Callable[[MatchSpec], tuple[int, ...]],
    store_path: Path | None = None,
) -> list[MatchRecord]:
    records: list[MatchRecord] = []
    for match in matches:
        try:
            points = tuple(play(match))
            if len(points) != 4 or not all(isinstance(p, int) for p in points):
                raise ValueError(f"点数は4つの整数が必要です: {points!r}")
            record = MatchRecord(match, "ok", points=points, ranks=rank_seats(points))
        except Exception as error:  # 失敗は記録して、リーグ全体は止めない
            record = MatchRecord(match, "failed", error=f"{type(error).__name__}: {error}")
        records.append(record)
        if store_path is not None:
            append_records(store_path, [record])
    return records


# JSON-like comment
# {
#   "責務": { "append_records": "対戦の記録を、JSON Lines として追記する（既存の行は書き換えない）" },
#   "処理": ["ファイルを追記モードで開く", "記録を1行ずつ書く"],
#   "引数": { "path": "記録のファイル", "records": "書く記録の列" },
#   "副作用": "ファイルに追記する"
# }
def append_records(path: Path, records: list[MatchRecord]) -> None:
    with path.open("a", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record.to_json(), ensure_ascii=False, sort_keys=True) + "\n")


# JSON-like comment
# {
#   "責務": { "Summary": "AI1つの成績（対戦数、平均順位、順位の率、平均点、標準誤差）を保持する" },
#   "フィールド": {
#     "games": "成功した対戦の数",
#     "failed": "失敗した対戦の数（この AI が座った分）",
#     "mean_rank": "平均順位（対戦がないなら None）",
#     "top_rate": "1位の率",
#     "last_rate": "4位の率",
#     "mean_points": "平均点",
#     "se_rank": "平均順位の標準誤差（2対戦未満なら None）",
#     "ci95": "平均順位の95%の幅（標準誤差 × 1.96、None なら None）"
#   }
# }
@dataclass(frozen=True)
class Summary:
    games: int
    failed: int
    mean_rank: float | None
    top_rate: float | None
    last_rate: float | None
    mean_points: float | None
    se_rank: float | None
    ci95: float | None


# JSON-like comment
# {
#   "責務": { "summarize": "対戦の記録から、AI ごとの成績を集計する" },
#   "処理": [
#     "成功した記録だけで、座席の AI ごとに順位と点数を集める",
#     "失敗した記録は、座っていた AI ごとに数える",
#     "平均順位、1位の率、4位の率、平均点、標準誤差（標本の分散の平方根 ÷ √n）を出す"
#   ],
#   "引数": { "records": "対戦の記録の列" },
#   "戻り値": { "summary": "AI の名前から Summary への辞書（登録されていない名前も、記録にあれば含む）" }
# }
def summarize(records: list[MatchRecord]) -> dict[str, Summary]:
    ranks: dict[str, list[int]] = {}
    points: dict[str, list[int]] = {}
    failed: dict[str, int] = {}
    for record in records:
        for seat, name in enumerate(record.match.seats):
            if record.status != "ok":
                failed[name] = failed.get(name, 0) + 1
                ranks.setdefault(name, [])
                points.setdefault(name, [])
                continue
            ranks.setdefault(name, []).append(record.ranks[seat])
            points.setdefault(name, []).append(record.points[seat])
    summary: dict[str, Summary] = {}
    for name in ranks:
        rs, ps = ranks[name], points[name]
        n = len(rs)
        mean_rank = sum(rs) / n if n else None
        se = None
        if n >= 2:
            variance = sum((r - mean_rank) ** 2 for r in rs) / (n - 1)
            se = math.sqrt(variance) / math.sqrt(n)
        summary[name] = Summary(
            games=n,
            failed=failed.get(name, 0),
            mean_rank=mean_rank,
            top_rate=sum(1 for r in rs if r == 1) / n if n else None,
            last_rate=sum(1 for r in rs if r == 4) / n if n else None,
            mean_points=sum(ps) / n if n else None,
            se_rank=se,
            ci95=se * 1.96 if se is not None else None,
        )
    return summary
