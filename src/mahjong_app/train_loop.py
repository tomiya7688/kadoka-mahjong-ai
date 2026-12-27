"""学習の世代ループ（候補を作る → 対局 → 平均順位 → 部品の成績 → 1世代進める）を回す関数を置く。

対局の実行は注入された league_runner に任せ、この module は対局を直接行わない。
候補の AI 名は対局記録の AI 名と一致させる（平均順位の対応づけに使うため）。
設計: docs/features/ai-league-training.md（駆動の入口）
"""

import random
from typing import Callable, Sequence

from mahjong.learning_drive import step_generation
from mahjong_app.adoption import ADOPT, decide_adoption
from mahjong_app.candidates import make_candidates
from mahjong_app.credit import learn_credits
from mahjong_app.league import MatchRecord
from mahjong_app.rank_average import average_ranks

# 1世代あたりの候補の件数（依頼の既定値）
CANDIDATE_COUNT = 8

# 成績の回帰に使うリッジの係数（learn_credits の既定値と同じ）
RIDGE = 1.0


# JSON-like comment
# {
#   "責務": { "_check_league_runner": "league_runner が呼び出せることを確かめる" },
#   "処理": ["callable でなければ ValueError にする"],
#   "引数": { "league_runner": "注入された対局の実行関数" },
#   "エラー": { "ValueError": "league_runner が呼び出せない場合" },
#   "副作用": "なし"
# }
def _check_league_runner(league_runner: object) -> None:
    if not callable(league_runner):
        raise ValueError(f"league_runner は呼び出せる必要があります: {league_runner!r}")


# JSON-like comment
# {
#   "責務": { "_check_records": "league_runner の戻り値が、MatchRecord の列であることを確かめる" },
#   "処理": [
#     "戻り値が list か tuple でなければ ValueError にする（文字列や辞書などを黙って通さない）",
#     "各要素が MatchRecord でなければ、位置つきの ValueError にする"
#   ],
#   "引数": { "records": "league_runner の戻り値" },
#   "戻り値": { "records": "検査を通った MatchRecord の list" },
#   "エラー": { "ValueError": "列でない、または要素が MatchRecord でない場合" },
#   "副作用": "なし"
# }
def _check_records(records: object) -> list[MatchRecord]:
    if not isinstance(records, (list, tuple)):
        raise ValueError(
            f"league_runner の戻り値は対局記録の列である必要があります: {type(records).__name__}"
        )
    for index, record in enumerate(records):
        if not isinstance(record, MatchRecord):
            raise ValueError(
                f"league_runner の戻り値の {index} 番目が MatchRecord ではありません: {record!r}"
            )
    return list(records)


# JSON-like comment
# {
#   "責務": { "_check_candidate_count": "1世代あたりの候補の件数が 1 以上の整数であることを確かめる" },
#   "処理": [
#     "bool は整数として扱わず ValueError にする",
#     "int でなければ ValueError にする",
#     "1 未満なら ValueError にする"
#   ],
#   "引数": { "candidate_count": "1世代あたりの候補の件数" },
#   "エラー": { "ValueError": "整数でない、bool、または 1 未満の場合" },
#   "副作用": "なし"
# }
def _check_candidate_count(candidate_count: object) -> None:
    # bool は int の部分類なので、先に除外する
    if isinstance(candidate_count, bool) or not isinstance(candidate_count, int):
        raise ValueError(f"candidate_count は整数である必要があります: {candidate_count!r}")
    if candidate_count < 1:
        raise ValueError(f"candidate_count は 1 以上である必要があります: {candidate_count}")


# JSON-like comment
# {
#   "責務": { "train_generations": "世代ごとに候補を作り、対局・回帰・1世代の更新を行って、各世代の重みを返す" },
#   "処理": [
#     "generations が 1 以上の整数（bool を除く）か、start_weights が空でない辞書か、league_runner が呼び出せるかを確かめる",
#     "乱数生成器を seed で1つ作り、全世代で使い回す（seed が同じなら結果は同じ）",
#     "各世代 g について、現在の重みから make_candidates で candidate_count 件（既定は CANDIDATE_COUNT の 8）の候補を作る",
#     "候補の重みを league_runner に渡して対局記録を得て、_check_records で形を検査する",
#     "average_ranks で AI 名ごとの平均順位を求め、learn_credits で部品ごとの成績（高いほど良い）を作る",
#     "step_generation で現在の重みを1世代進め、その重みを結果の列に積む",
#     "現在の重みを次の世代の入力にする"
#   ],
#   "引数": {
#     "start_weights": "開始の重み（部品名から重み）。空でないこと",
#     "generations": "進める世代数（1 以上）",
#     "league_runner": "候補の重みの一覧 [(候補名, 重み の辞書), ...] を受け取り、対局記録（MatchRecord）の列を返す関数",
#     "seed": "乱数の種（整数）",
#     "candidate_count": "1世代あたりの候補の件数（1 以上の整数。既定値は CANDIDATE_COUNT の 8）"
#   },
#   "戻り値": { "weights_per_generation": "各世代の重み（正規化済み）の列。長さ generations。start_weights は含めない" },
#   "エラー": {
#     "ValueError": "generations が 1 未満・整数でない、candidate_count が 1 未満・整数でない（bool を含む）、start_weights が空、league_runner が呼べない、league_runner の戻り値の形が不正、または learn_credits・step_generation が入力を拒否した場合"
#   },
#   "副作用": "league_runner を世代ごとに1回呼ぶ（対局の実行は league_runner の中で行う）",
#   "補足": [
#     "候補の AI 名は make_candidates の命名（genNNN-cNNN）で、league_runner の記録と一致させる",
#     "league_runner が一部の候補の記録を返さないと learn_credits が名前の不一致で ValueError にする（黙って補完しない）"
#   ]
# }
def train_generations(
    start_weights: dict[str, float],
    generations: int,
    league_runner: Callable[[list[tuple[str, dict[str, float]]]], Sequence[MatchRecord]],
    seed: int,
    candidate_count: int = CANDIDATE_COUNT,
) -> list[dict[str, float]]:
    # 引数の検査（乱数を使う前に失敗させる）
    if isinstance(generations, bool) or not isinstance(generations, int):
        raise ValueError(f"generations は整数である必要があります: {generations!r}")
    if generations < 1:
        raise ValueError(f"generations は 1 以上である必要があります: {generations}")
    if not isinstance(start_weights, dict) or not start_weights:
        raise ValueError("start_weights は空でない辞書である必要があります")
    _check_league_runner(league_runner)
    _check_candidate_count(candidate_count)

    names = sorted(start_weights)
    rng = random.Random(seed)
    current = dict(start_weights)
    history: list[dict[str, float]] = []
    for generation in range(generations):
        # 候補を作り、名前から重みへの辞書にする
        candidates = make_candidates(generation, candidate_count, names, rng)
        candidate_weights = dict(candidates)

        # 対局を league_runner に任せ、記録の形を検査する
        records = _check_records(league_runner(candidates))

        # 平均順位から部品の成績を作り、現在の重みを1世代進める
        ranks = average_ranks(records)
        scores = learn_credits(candidate_weights, ranks, ridge=RIDGE)
        current = step_generation(current, scores, seed=seed + generation)
        history.append(dict(current))
    return history


# JSON-like comment
# {
#   "責務": { "_average_rank_of": "対局記録から、指定した AI 名の平均順位を取り出す" },
#   "処理": [
#     "average_ranks で名前ごとの平均順位を求める",
#     "名前が無い場合（順位の無い記録しか無かった場合を含む）は ValueError にする"
#   ],
#   "引数": {
#     "records": "league_runner の検査済みの対局記録の列",
#     "name": "平均順位を取り出す AI 名"
#   },
#   "戻り値": { "average_rank": "指定した AI の平均順位（小さいほど良い）" },
#   "エラー": { "ValueError": "名前の平均順位が求まらない場合（黙って既定値にしない）" },
#   "副作用": "なし"
# }
def _average_rank_of(records: list[MatchRecord], name: str) -> float:
    ranks = average_ranks(records)
    if name not in ranks:
        raise ValueError(f"平均順位が求まりません（順位の無い記録しかない可能性）: {name}")
    return ranks[name]


# JSON-like comment
# {
#   "責務": { "_evaluate_pair": "現在の重みと更新後の重みを、同じ league_runner の呼び出しの中で対戦させ、それぞれの平均順位を求める" },
#   "処理": [
#     "before（現在の重み）と after（更新後の重み）の2件の候補の list を作る（名前は世代ごとに固定の gen{世代}-before と gen{世代}-after）",
#     "league_runner を1回だけ呼び、_check_records で形を検査する",
#     "_average_rank_of で before と after のそれぞれの平均順位を候補名で取り出す"
#   ],
#   "引数": {
#     "league_runner": "注入された対局の実行関数",
#     "current": "更新前の重み（部品名から重み）",
#     "updated": "更新後の重み（部品名から重み）",
#     "generation": "世代番号（候補名に使う）"
#   },
#   "戻り値": { "averages": "(before の平均順位, after の平均順位) の組。小さいほど良い" },
#   "エラー": { "ValueError": "league_runner の戻り値の形が不正、または平均順位が求まらない場合" },
#   "副作用": "league_runner を1回呼ぶ（対局の実行は league_runner の中で行う）"
# }
def _evaluate_pair(
    league_runner: Callable[[list[tuple[str, dict[str, float]]]], Sequence[MatchRecord]],
    current: dict[str, float],
    updated: dict[str, float],
    generation: int,
) -> tuple[float, float]:
    before_name = f"gen{generation:03d}-before"
    after_name = f"gen{generation:03d}-after"
    pair = [(before_name, dict(current)), (after_name, dict(updated))]
    records = _check_records(league_runner(pair))
    return _average_rank_of(records, before_name), _average_rank_of(records, after_name)


# JSON-like comment
# {
#   "責務": { "train_generations_with_adoption": "世代ごとに学習の更新を作り、前後の平均順位で採否を決めて、採用した重みだけを次の世代へ進める" },
#   "処理": [
#     "引数を train_generations と同じ規則で検査する",
#     "乱数生成器を seed で1つ作り、全世代で使い回す",
#     "各世代 g について、現在の（採用済みの）重みから候補を作り、league_runner の対局と learn_credits・step_generation で更新後の重みを作る",
#     "現在の重みと更新後の重みを、同じ league_runner の呼び出しの中で対戦させ、それぞれの平均順位を before と after として得る",
#     "decide_adoption(before, after) が adopt なら更新後の重みを現在にし、reject なら現在の重みを変えずに次へ進む",
#     "世代番号、before、after、判定を記録に積み、採用後の重みを履歴に積む"
#   ],
#   "引数": {
#     "start_weights": "開始の重み（部品名から重み）。空でないこと",
#     "generations": "進める世代数（1 以上）",
#     "league_runner": "候補の重みの一覧 [(候補名, 重み の辞書), ...] を受け取り、対局記録（MatchRecord）の列を返す関数",
#     "seed": "乱数の種（整数）",
#     "candidate_count": "1世代あたりの候補の件数（1 以上の整数。既定値は CANDIDATE_COUNT の 8）"
#   },
#   "戻り値": {
#     "weights_per_generation": "各世代の採用後の重みの列（長さ generations。start_weights は含めない）",
#     "adoption_records": "各世代の採否の記録の list。各要素は {generation: 世代番号, before: 更新前の平均順位, after: 更新後の平均順位, decision: \"adopt\" か \"reject\"}"
#   },
#   "エラー": {
#     "ValueError": "generations が 1 未満・整数でない、start_weights が空、league_runner が呼べない、league_runner の戻り値の形が不正、平均順位が求まらない、または学習・判定が入力を拒否した場合"
#   },
#   "副作用": "league_runner を1世代あたり2回呼ぶ（候補の対局1回と、before・after を対戦させる1回）",
#   "補足": [
#     "before と after は、同じ league_runner の呼び出しの中で対戦させて比べる（同条件）",
#     "同値は reject にする（decide_adoption の規則）",
#     "既存の train_generations の挙動と戻り値は変えない"
#   ]
# }
def train_generations_with_adoption(
    start_weights: dict[str, float],
    generations: int,
    league_runner: Callable[[list[tuple[str, dict[str, float]]]], Sequence[MatchRecord]],
    seed: int,
    candidate_count: int = CANDIDATE_COUNT,
) -> tuple[list[dict[str, float]], list[dict[str, object]]]:
    # 引数の検査（乱数を使う前に失敗させる）
    if isinstance(generations, bool) or not isinstance(generations, int):
        raise ValueError(f"generations は整数である必要があります: {generations!r}")
    if generations < 1:
        raise ValueError(f"generations は 1 以上である必要があります: {generations}")
    if not isinstance(start_weights, dict) or not start_weights:
        raise ValueError("start_weights は空でない辞書である必要があります")
    _check_league_runner(league_runner)
    _check_candidate_count(candidate_count)

    names = sorted(start_weights)
    rng = random.Random(seed)
    current = dict(start_weights)
    history: list[dict[str, float]] = []
    adoption_records: list[dict[str, object]] = []
    for generation in range(generations):
        # 現在の（採用済みの）重みから候補を作り、対局を league_runner に任せる
        candidates = make_candidates(generation, candidate_count, names, rng)
        candidate_weights = dict(candidates)
        records = _check_records(league_runner(candidates))

        # 平均順位から部品の成績を作り、更新後の重みを作る（採否は後で決める）
        ranks = average_ranks(records)
        scores = learn_credits(candidate_weights, ranks, ridge=RIDGE)
        updated = step_generation(current, scores, seed=seed + generation)

        # 同じ league_runner の呼び出しの中で、現在の重みと更新後の重みを対戦させて比べる
        before, after = _evaluate_pair(league_runner, current, updated, generation)
        decision = decide_adoption(before, after)

        # 採用なら更新後の重みを現在にし、棄却なら現在の重みを変えない
        if decision == ADOPT:
            current = updated
        adoption_records.append(
            {
                "generation": generation,
                "before": before,
                "after": after,
                "decision": decision,
            }
        )
        history.append(dict(current))
    return history, adoption_records
