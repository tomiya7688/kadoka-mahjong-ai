"""AI のリーグ（登録・対戦の組み合わせ・成績の集計・記録）の初版。

1回の対戦（半荘）の中身は、外から渡す関数（play）に任せる。半荘の進行が未実装の間も、
組み合わせ・座席の均等・集計・記録・失敗の扱いを、この層だけで確かめられるようにする。
設計: docs/features/ai-league.md
"""

import hashlib
import itertools
import json
import math
import random
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Iterator

from mahjong.rules import preset

# 四人麻雀の座席の並び（4! = 24 通り）。同じ4人の組を、この順に回して座席を均等にする
SEAT_PERMUTATIONS = tuple(itertools.permutations(range(4)))


# JSON-like comment
# {
#   "責務": { "AiEntry": "リーグに登録する AI の1件（名前・版・読み込みの指定・ルール）を保持する" },
#   "引数": {},
#   "フィールド": {
#     "name": "リーグ内で一意な名前",
#     "version": "版の番号（学習の版ごとに増やす）",
#     "spec": "読み込みの指定（「ファイルのパス:関数名」、または外部プロセスの起動コマンド）",
#     "rules": "既定のルールのプリセット名",
#     "weights_hash": "重みの内容の hash（weights_hash 関数の値。重みが無いなら None）"
#   },
#   "補足": ["検査は Registry.add で行う", "ID は、重みの hash があれば「名前@hash」、無ければ名前"]
# }
@dataclass(frozen=True)
class AiEntry:
    name: str
    version: int
    spec: str
    rules: str
    weights_hash: str | None = None

    # JSON-like comment
    # {
    #   "責務": { "ai_id": "AI の ID を返す（名前に、重みの hash を含める）" },
    #   "処理": ["重みの hash が無ければ名前をそのまま返す", "あれば「名前@hash」を返す"],
    #   "引数": {},
    #   "戻り値": { "ai_id": "AI の ID" }
    # }
    @property
    def ai_id(self) -> str:
        if self.weights_hash is None:
            return self.name
        return f"{self.name}@{self.weights_hash}"


# JSON-like comment
# {
#   "責務": { "weights_hash": "重みの内容から、キーの順序に依らない hash（sha256 の先頭12文字）を作る" },
#   "処理": [
#     "重みを、キーを並べた JSON（空白なし・UTF-8）にする",
#     "その JSON の sha256 の 16 進数の先頭 12 文字を返す"
#   ],
#   "引数": { "weights": "JSON に変換できる重み（辞書など）" },
#   "戻り値": { "hash": "重みの内容の hash（12文字）" },
#   "エラー": { "TypeError": "重みが JSON に変換できない" }
# }
def weights_hash(weights: dict) -> str:
    text = json.dumps(weights, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


# JSON-like comment
# {
#   "責務": { "Registry": "リーグに登録された AI の台帳を、名前の一意性とともに保持する" },
#   "引数": {},
#   "フィールド": {
#     "entries": "名前から AiEntry への対応（登録順を保つ）",
#     "lock": "登録の確認と追加を、同時に行われても一括で扱うための排他"
#   },
#   "補足": ["同じ名前の再登録は誤りにする（版を上げる場合は、版を変えた別の登録にする）"]
# }
@dataclass
class Registry:
    entries: dict[str, AiEntry] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    # JSON-like comment
    # {
    #   "責務": { "add": "AI を1件登録し、指定があれば台帳のファイルに追記する" },
    #   "処理": [
    #     "排他を取り、名前が空なら ValueError にする",
    #     "ルールのプリセット名を検査する（不明なら preset が ValueError にする）",
    #     "同じ名前が登録済みで、両方に重みの hash があり、hash が同じなら、何もせず戻る（追記もしない）",
    #     "同じ名前が登録済みで、hash が違う（片方だけ、または両方とも違う）なら ValueError にする",
    #     "台帳に加え、store_path があれば1行を追記する"
    #   ],
    #   "引数": {
    #     "entry": "登録する AiEntry",
    #     "store_path": "台帳の JSON Lines のパス（省略可）"
    #   },
    #   "戻り値": [],
    #   "エラー": { "ValueError": "名前の重複（hash の違いを含む）、空の名前、知らないルールのプリセット" },
    #   "副作用": { "台帳": "変更する。store_path があればファイルに追記する" }
    # }
    def add(self, entry: AiEntry, store_path: Path | None = None) -> None:
        with self.lock:
            if not entry.name:
                raise ValueError("AI の名前が空です")
            preset(entry.rules)
            if entry.name in self.entries:
                # 同じ名前は、両方に重みの hash があって同じ時だけ同じ AI として扱う（何もしない）
                existing = self.entries[entry.name]
                if entry.weights_hash is not None and existing.weights_hash == entry.weights_hash:
                    return
                # hash が違う、または片方だけにある時は、中身の違う重みの登録として誤りにする
                if existing.weights_hash != entry.weights_hash:
                    raise ValueError(f"同じ名前で重みの内容が違います: {entry.name!r}")
                raise ValueError(f"AI の名前が重複しています: {entry.name!r}")
            self.entries[entry.name] = entry
            if store_path is not None:
                _append_lines(store_path, [json.dumps(_entry_json(entry), ensure_ascii=False, sort_keys=True)])

    # JSON-like comment
    # {
    #   "責務": { "names": "登録された AI の名前を、登録順に返す" },
    #   "処理": ["台帳の名前を、登録順の列にする"],
    #   "引数": {},
    #   "戻り値": { "names": "名前の列（登録順）" }
    # }
    def names(self) -> list[str]:
        with self.lock:
            return list(self.entries)


# JSON-like comment
# {
#   "責務": { "_entry_json": "AiEntry を、台帳の1行になる辞書にする" },
#   "処理": ["フィールドを、同じ名前のキーの辞書にする"],
#   "引数": { "entry": "変換する AiEntry" },
#   "戻り値": { "row": "JSON に変換できる辞書" }
# }
def _entry_json(entry: AiEntry) -> dict:
    row = {"name": entry.name, "version": entry.version, "spec": entry.spec, "rules": entry.rules}
    if entry.weights_hash is not None:
        row["weights_hash"] = entry.weights_hash  # 重みがある AI だけ hash を書く（既存の行の形は変えない）
    return row


# JSON-like comment
# {
#   "責務": { "load_registry": "台帳のファイルを読み、登録の検査を通しながら Registry を作る" },
#   "処理": [
#     "ファイルが無ければ空の台帳を返す",
#     "1行ずつ JSON として読み、AiEntry にして登録する（検査は Registry.add と同じ）"
#   ],
#   "引数": { "path": "台帳の JSON Lines のパス" },
#   "戻り値": { "registry": "読み込んだ台帳" },
#   "エラー": { "ValueError": "行が JSON でない、または登録の検査に通らない（行の番号を含む）" }
# }
def load_registry(path: Path) -> Registry:
    registry = Registry()
    if not path.exists():
        return registry
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            registry.add(AiEntry(row["name"], int(row["version"]), row["spec"], row["rules"], row.get("weights_hash")))
        except (ValueError, KeyError, TypeError) as error:
            raise ValueError(f"台帳の {number} 行目が読めません: {error}") from error
    return registry


# JSON-like comment
# {
#   "責務": { "MatchSpec": "1回の対戦（半荘）の入力（番号・シード・座席ごとの AI の名前・ルール）を保持する" },
#   "引数": {},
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
#   "処理": ["4つあるかを確かめる", "名前が全て異なるかを確かめる", "全て登録されているかを確かめる"],
#   "引数": { "registry": "登録の台帳", "group": "4つの AI の名前の列" },
#   "戻り値": [],
#   "エラー": { "ValueError": "4つでない、重複がある、未登録の名前がある" }
# }
def check_group(registry: Registry, group: tuple[str, ...]) -> None:
    check_seats(group)
    for name in group:
        if name not in registry.entries:
            raise ValueError(f"未登録の AI です: {name!r}")


# JSON-like comment
# {
#   "責務": { "check_seats": "座席の名前の列が、4つの異なる名前かを確かめる（登録は見ない）" },
#   "処理": ["4つあるかを確かめる", "名前が全て異なるかを確かめる"],
#   "引数": { "group": "座席0〜3の名前の列" },
#   "戻り値": [],
#   "エラー": { "ValueError": "4つでない、または重複がある" }
# }
def check_seats(group: tuple[str, ...]) -> None:
    if len(group) != 4:
        raise ValueError(f"対戦は4人の組が必要です（今は {len(group)} 人）")
    if len(set(group)) != 4:
        raise ValueError(f"同じ AI が1つの対戦に重複しています: {group}")


# JSON-like comment
# {
#   "責務": { "seat_orders": "同じ4人の組を、24通りの座席の並びで並べた列を作る" },
#   "処理": ["座席の並び（順列）の順に、組の名前を並べ替える"],
#   "引数": { "group": "4人の名前の列" },
#   "戻り値": { "orders": "24通りの座席の並び（座席0〜3の名前の列）" }
# }
def seat_orders(group: tuple[str, ...]) -> list[tuple[str, ...]]:
    return [tuple(group[p] for p in perm) for perm in SEAT_PERMUTATIONS]


# JSON-like comment
# {
#   "責務": { "schedule_round_robin": "登録された AI の全ての4人の組を、24通りの座席で総当たりに並べる" },
#   "処理": [
#     "名前を並べて、4人の組を全て作る",
#     "各組を、24通りの座席の並びで順に出す（座席の均等）"
#   ],
#   "引数": { "registry": "登録の台帳" },
#   "戻り値": { "groups": "対戦ごとの座席の名前（座席0〜3）を出す反復子" },
#   "補足": ["反復子なので、全体の列をメモリに置かない。AI が4未満なら、何も出さない"]
# }
def schedule_round_robin(registry: Registry) -> Iterator[tuple[str, ...]]:
    names = sorted(registry.names())
    for combo in itertools.combinations(names, 4):
        yield from seat_orders(combo)


# JSON-like comment
# {
#   "責務": { "schedule_random": "登録された AI から、シードに従って4人をランダムに選び、座席の偏りが少なくなるように対戦を作る" },
#   "処理": [
#     "シードから乱数の生成器を作る",
#     "毎回、名前から4人を非復元で抽出する",
#     "24通りの座席の並びのうち、これまでの座席の回数の合計が最も少ない並びを選ぶ（同じなら乱数で選ぶ）",
#     "選んだ並びで、各 AI の座席の回数を数える"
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
    seat_counts = {name: [0, 0, 0, 0] for name in names}
    groups: list[tuple[str, ...]] = []
    for _ in range(count):
        combo = tuple(sorted(rng.sample(names, 4)))
        orders = seat_orders(combo)
        scores = [sum(seat_counts[name][seat] for seat, name in enumerate(order)) for order in orders]
        best = min(scores)
        choice = rng.choice([order for order, score in zip(orders, scores) if score == best])
        for seat, name in enumerate(choice):
            seat_counts[name][seat] += 1
        groups.append(choice)
    return groups


# JSON-like comment
# {
#   "責務": { "schedule_specified": "利用者が指定した4人の組を、それぞれ指定の回数だけ、座席を回して対戦させる" },
#   "処理": [
#     "組ごとに、登録と4人の条件を確かめる",
#     "同じ4人の組（順序を問わない）ごとに、24通りの座席の並びを順に使う"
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
    turns: dict[tuple[str, ...], int] = {}
    groups: list[tuple[str, ...]] = []
    for combo in combos:
        check_group(registry, combo)
        key = tuple(sorted(combo))
        for _ in range(games_per_combo):
            turn = turns.get(key, 0)
            turns[key] = turn + 1
            groups.append(seat_orders(combo)[turn % len(SEAT_PERMUTATIONS)])
    return groups


# JSON-like comment
# {
#   "責務": { "build_matches": "座席の列から、番号とシードを付けた対戦の入力を作る" },
#   "処理": [
#     "ルールのプリセット名を検査する",
#     "各組が4つの異なる名前かを確かめる",
#     "対戦の番号ごとに、リーグのシードと番号からシードを決める（順序に依らない）"
#   ],
#   "引数": {
#     "groups": "対戦ごとの座席の名前の列（反復子でもよい）",
#     "league_seed": "リーグのシード",
#     "rules": "ルールのプリセット名",
#     "start_index": "最初の対戦の番号（別々に作る列を、同じ記録に重ねないために使う）"
#   },
#   "戻り値": { "matches": "対戦の入力の列（番号順）" },
#   "エラー": { "ValueError": "知らないルールのプリセット、4つでない、重複のある組" },
#   "補足": ["シードは番号から決まるため、並列に回しても結果は同じ"]
# }
def build_matches(
    groups: Iterable[tuple[str, ...]], league_seed: int, rules: str, start_index: int = 0
) -> list[MatchSpec]:
    preset(rules)
    matches: list[MatchSpec] = []
    for offset, group in enumerate(groups):
        index = start_index + offset
        check_seats(tuple(group))
        matches.append(
            MatchSpec(index=index, seed=(league_seed * 1_000_003 + index) % (2**32), seats=tuple(group), rules=rules)
        )
    return matches


# JSON-like comment
# {
#   "責務": { "MatchRecord": "1回の対戦の結果（成功なら座席の点数と順位、失敗なら理由）を保持する" },
#   "引数": {},
#   "フィールド": {
#     "match": "対戦の入力（MatchSpec）",
#     "status": "ok または failed",
#     "points": "座席0〜3の点数（成功のみ）",
#     "ranks": "座席0〜3の順位（成功のみ、1が1位）",
#     "error": "失敗の理由（失敗のみ）",
#     "versions": "座席0〜3の AI の版の番号（対戦時に分かる場合のみ）"
#   }
# }
@dataclass(frozen=True)
class MatchRecord:
    match: MatchSpec
    status: str
    points: tuple[int, ...] | None = None
    ranks: tuple[int, ...] | None = None
    error: str | None = None
    versions: tuple[int, ...] | None = None

    # JSON-like comment
    # {
    #   "責務": { "to_json": "記録を、JSON Lines の1行に書ける辞書にする" },
    #   "処理": ["対戦の入力と結果を、キーの付いた辞書にする"],
    #   "引数": {},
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
            "versions": list(self.versions) if self.versions is not None else None,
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
#   "責務": { "_valid_points": "対戦の点数が4つの整数（真偽値を除く）かを確かめる" },
#   "処理": ["長さが4か確かめる", "各要素が int で、bool でないか確かめる"],
#   "引数": { "points": "座席0〜3の点数" },
#   "戻り値": { "valid": "正しければ真" }
# }
def _valid_points(points: tuple) -> bool:
    return len(points) == 4 and all(isinstance(p, int) and not isinstance(p, bool) for p in points)


# JSON-like comment
# {
#   "責務": { "_call_with_timeout": "対戦の関数を、制限時間の中で呼び、時間を過ぎたら例外にする" },
#   "処理": [
#     "制限時間が無ければ、そのまま呼ぶ",
#     "別のスレッドで呼び、制限時間まで待つ",
#     "時間内に終わらなければ TimeoutError にする（スレッドは残るが、リーグは続く）",
#     "例外が出ていれば、それを送り出す"
#   ],
#   "引数": {
#     "play": "対戦の関数",
#     "match": "対戦の入力",
#     "timeout_seconds": "制限時間の秒（None なら無制限）"
#   },
#   "戻り値": { "points": "座席0〜3の点数" },
#   "エラー": { "TimeoutError": "制限時間内に終わらなかった" },
#   "副作用": { "対戦のスレッド": "制限時間を超えた場合、裏で動き続ける（デーモンスレッド）" }
# }
def _call_with_timeout(play: Callable, match: MatchSpec, timeout_seconds: float | None):
    if timeout_seconds is None:
        return play(match)
    outcome: dict = {}

    def target() -> None:
        try:
            outcome["points"] = play(match)
        except BaseException as error:  # 別スレッドの例外を、呼び出し側へ送り出すため
            outcome["error"] = error

    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    worker.join(timeout_seconds)
    if worker.is_alive():
        raise TimeoutError(f"{timeout_seconds} 秒以内に終わりませんでした")
    if "error" in outcome:
        raise outcome["error"]
    return outcome["points"]


# JSON-like comment
# {
#   "責務": { "run_league": "対戦を、番号順に1つずつ回し、結果を記録する（失敗しても止めない）" },
#   "処理": [
#     "対戦ごとに play を制限時間付きで呼ぶ",
#     "点数が4つの整数なら、順位を付けて成功の記録にする",
#     "例外、制限時間の超過、点数の不正は、失敗の記録にして次へ進む",
#     "store_path があれば、記録を1件ずつ追記する"
#   ],
#   "引数": {
#     "matches": "対戦の入力の列（反復子でもよい）",
#     "play": "対戦の入力を受け取り、座席0〜3の点数を返す関数",
#     "store_path": "記録を追記する JSON Lines のパス（省略可）",
#     "timeout_seconds": "1対戦の制限時間の秒（省略可、None は無制限）",
#     "versions": "AI の名前から版の番号への対応（省略可。あれば記録の versions に入れる）"
#   },
#   "戻り値": { "records": "対戦の記録の列（番号順）" },
#   "副作用": { "play": "呼ぶ", "store_path のファイル": "追記する" },
#   "補足": ["直列に回す（並列化は、番号順に集計できるようにしてから行う）"]
# }
def run_league(
    matches: Iterable[MatchSpec],
    play: Callable[[MatchSpec], tuple[int, ...]],
    store_path: Path | None = None,
    timeout_seconds: float | None = None,
    versions: dict[str, int] | None = None,
) -> list[MatchRecord]:
    records: list[MatchRecord] = []
    done = _recorded_indexes(store_path)
    for match in matches:
        if match.index in done:
            continue  # 既に記録済みの対戦は、再実行で二重に記録しない
        seat_versions = tuple(versions[name] for name in match.seats) if versions is not None else None
        try:
            points = tuple(_call_with_timeout(play, match, timeout_seconds))
            if not _valid_points(points):
                raise ValueError(f"点数は4つの整数が必要です: {points!r}")
            record = MatchRecord(match, "ok", points=points, ranks=rank_seats(points), versions=seat_versions)
        except Exception as error:  # 失敗は記録して、リーグ全体は止めない
            record = MatchRecord(match, "failed", error=f"{type(error).__name__}: {error}", versions=seat_versions)
        records.append(record)
        if store_path is not None:
            append_records(store_path, [record])
    return records


# JSON-like comment
# {
#   "責務": { "_recorded_indexes": "記録のファイルにある対戦の番号を集める（再実行の二重記録を防ぐため）" },
#   "処理": [
#     "ファイルが無ければ空の集合を返す",
#     "各行を JSON として読み、番号を集める",
#     "読めない行は無視する（書き込みの途中で切れた行を、後続の記録の邪魔にしない）"
#   ],
#   "引数": { "store_path": "記録のファイル（None なら記録しない）" },
#   "戻り値": { "indexes": "記録済みの対戦の番号の集合" }
# }
def _recorded_indexes(store_path: Path | None) -> set[int]:
    if store_path is None or not store_path.exists():
        return set()
    indexes: set[int] = set()
    for line in store_path.read_text(encoding="utf-8").splitlines():
        try:
            indexes.add(int(json.loads(line)["index"]))
        except (ValueError, KeyError, TypeError):
            continue
    return indexes


# JSON-like comment
# {
#   "責務": { "_append_lines": "行を、ファイルの末尾に、1行ずつ追記する（途中の行を壊さない）" },
#   "処理": [
#     "ファイルが空でなく、末尾に改行が無ければ、先に改行を書く",
#     "各行に改行を付けて追記する"
#   ],
#   "引数": { "path": "追記するファイル", "lines": "書く行の列（改行は含まない）" },
#   "戻り値": [],
#   "副作用": { "ファイル": "追記する" }
# }
def _append_lines(path: Path, lines: list[str]) -> None:
    needs_newline = False
    if path.exists() and path.stat().st_size > 0:
        with path.open("rb") as handle:
            handle.seek(-1, 2)
            needs_newline = handle.read(1) != b"\n"
    with path.open("a", encoding="utf-8") as handle:
        if needs_newline:
            handle.write("\n")
        for line in lines:
            handle.write(line + "\n")


# JSON-like comment
# {
#   "責務": { "append_records": "対戦の記録を、JSON Lines として追記する（既存の行は書き換えない）" },
#   "処理": ["記録を JSON の1行にして、追記する"],
#   "引数": { "path": "記録のファイル", "records": "書く記録の列" },
#   "戻り値": [],
#   "副作用": { "ファイル": "追記する" }
# }
def append_records(path: Path, records: list[MatchRecord]) -> None:
    _append_lines(path, [json.dumps(r.to_json(), ensure_ascii=False, sort_keys=True) for r in records])


# JSON-like comment
# {
#   "責務": { "Summary": "AI1つの成績（対戦数、平均順位、順位の率、平均点、標準誤差）を保持する" },
#   "引数": {},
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
#     "同じ番号の記録は、最初の1件だけを使う（再実行で二重に数えない）",
#     "成功した記録だけで、座席の AI ごとに順位と点数を集める",
#     "失敗した記録は、座っていた AI ごとに数える",
#     "平均順位、1位の率、4位の率、平均点、標準誤差（標本の分散の平方根 ÷ √n）を出す"
#   ],
#   "引数": { "records": "対戦の記録の列" },
#   "戻り値": { "summary": "AI の名前から Summary への辞書" }
# }
def summarize(records: list[MatchRecord]) -> dict[str, Summary]:
    ranks: dict[str, list[int]] = {}
    points: dict[str, list[int]] = {}
    failed: dict[str, int] = {}
    seen: set[int] = set()
    for record in records:
        if record.match.index in seen:
            continue
        seen.add(record.match.index)
        for seat, name in enumerate(record.match.seats):
            ranks.setdefault(name, [])
            points.setdefault(name, [])
            if record.status != "ok":
                failed[name] = failed.get(name, 0) + 1
                continue
            ranks[name].append(record.ranks[seat])
            points[name].append(record.points[seat])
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

