"""「次」の並列バッチの候補を機械的に集め、件数の条件を判定するスクリプト。

役割:
    開いている PR、台帳（docs/process/backlog.md）の「## 未着手」、開いている Issue を
    候補として全部集める。候補1件が並列の1単位になる。
    件数が 8 未満なら失敗させ、手で数えて「独立した単位が無い」と言い訳することを防ぐ。
    標準ライブラリのみを使う（gh コマンドは呼び出すだけ）。

使い方:
    python3 scripts/next_batch.py                 # 既定の上限 12 件でバッチを作る
    python3 scripts/next_batch.py --limit 10      # バッチの上限を 10 件にする（8 以上）

出力:
    標準出力: 候補1件につき1行の JSON（区分・種類・ラベル・出所）。
              最後の行に、件数の合計と種類ごとの件数を JSON で出す。
    標準エラー: gh が使えない時の理由（1行）と、件数不足の説明。

終了コード:
    0: 候補が 8〜（上限）件、または上限を超えて先頭の上限件がバッチになった
    2: 引数が不正（--limit が 8 未満）
    3: 候補が 8 件未満（候補の一覧は出す）
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

ROOT = Path(__file__).resolve().parent.parent

# リポジトリ名（gh api のパスに使う）
REPO = "tomiya7688/kadoka-mahjong-ai"

# 台帳のファイル（リポジトリの根からの相対パス）と、対象の見出し
BACKLOG_PATH = "docs/process/backlog.md"
BACKLOG_HEADING = "## 未着手"

# 並列バッチの下限と既定の上限
MIN_BATCH = 8
DEFAULT_LIMIT = 12

# 候補の種類（出力の「種類」の値）
KIND_PR = "PRの処理"
KIND_BACKLOG = "実装または設計"
KIND_BACKLOG_OPEN = "未完了の実装または設計"
KIND_ISSUE = "Issueの確認"
KINDS = (KIND_PR, KIND_BACKLOG, KIND_BACKLOG_OPEN, KIND_ISSUE)

# 区分（出力の「区分」の値）
TAG_BATCH = "バッチ"
TAG_SUPPLEMENT = "補充"

# 台帳の全体から拾う「未完了」の語（これを含む「- 」行を候補にする）と、除く語
OPEN_WORDS = ("残り", "未", "別の判断", "未確認")
DONE_WORD = "完了"

# 台帳の行のラベルに使う先頭の文字数
LABEL_LEN = 60

# 候補の取得先（出力の「出所」の値）
SRC_PR = "gh api pulls"
SRC_BACKLOG = BACKLOG_PATH
SRC_ISSUE = "gh api issues"


class GhError(Exception):
    """gh の呼び出しに失敗した時の例外。

    責務: gh が使えない・失敗した理由を、呼び出し側へ伝える。
    処理: 呼び出し側は、その種類の候補を 0 件として扱う。
    フィールド:
        args[0]: 理由の文字列（1行）
    副作用: なし
    エラー: なし（この例外そのものが失敗の知らせ）
    補足: 例外の文字列には改行を含めない。
    """


@dataclass
class Candidate:
    """候補1件（並列の1単位）を表す値。

    責務: 候補の種類・ラベル・出所を保持し、JSON 行にできる形で持つ。
    処理: 収集時に作り、区分は main で付ける。
    フィールド:
        kind: 種類（KIND_PR・KIND_BACKLOG・KIND_ISSUE のどれか）
        label: 候補の名前（PR・Issue は番号と題名、台帳は行の先頭）
        source: 出所（どこから取ったか）
        tag: 区分（バッチ または 補充）。main で付ける。
    副作用: なし
    エラー: なし
    補足: 値は収集後に区分だけを書き換える。
    """

    kind: str
    label: str
    source: str
    tag: str = ""


# {"責務": "gh api を呼び、JSON の一覧を返す", "処理": "gh api のパスを実行し、結果を JSON として読む", "引数": {"endpoint": "gh api に渡すパス（例: repos/.../pulls?state=open）"}, "戻り値": "JSON の一覧（list）", "副作用": "gh コマンドを1回実行する", "エラー": "gh が無い・失敗・JSONでない・一覧でない時 GhError", "補足": "既定の呼び出し口。テストでは差し替える"}
def gh_json(endpoint: str) -> list:
    # gh が無い・実行できない時は、理由を GhError にする
    try:
        proc = subprocess.run(
            ["gh", "api", endpoint],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise GhError(f"gh を実行できませんでした（{exc}）") from exc
    if proc.returncode != 0:
        # 標準エラーの先頭1行だけを理由にする（改行を入れない）
        first = (proc.stderr.strip().splitlines() or ["終了コードが 0 以外"])[0]
        raise GhError(f"gh api が失敗しました（{first}）")
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise GhError("gh api の結果が JSON ではありません") from exc
    if not isinstance(data, list):
        raise GhError("gh api の結果が一覧ではありません")
    return data


# {"責務": "台帳の「## 未着手」セクションの候補行を取り出す", "処理": "見出しの中だけを見て、「- 」で始まる行を1件ずつ取る。他の見出しの中の行は拾わない", "引数": {"text": "台帳ファイル全体の文字列"}, "戻り値": "行の文字列のリスト（先頭60文字）", "副作用": "なし", "エラー": "なし（該当が無ければ空リスト）", "補足": "入れ子の箇条書き（字下げした「  - 」）は「- 」で始まらないので拾わない"}
def read_backlog_items(text: str) -> list[str]:
    items: list[str] = []
    in_section = False
    for raw in text.splitlines():
        line = raw.rstrip()
        # 「## 未着手」の節の中だけを読む
        if line.startswith("## "):
            # 見出しの（ ）の補足を除いた名前で比べる（「## 未着手（ブロッカーなし）」も同じ節）
            in_section = _is_section(line, BACKLOG_HEADING)
            continue
        if in_section and line.startswith("- "):
            items.append(line[:LABEL_LEN])
    return items


# {"責務": "台帳全体から、未完了を示す「- 」行を取り出す", "処理": "「## 未着手」の節の外（完了の節を除く）の行のうち、字下げを含めて「- 」で始まり、OPEN_WORDS のどれかを含み、DONE_WORD を含まない行を取る。「## 未着手」の節は read_backlog_items が扱うので重複させない", "引数": {"text": "台帳ファイル全体の文字列"}, "戻り値": "行の文字列のリスト（先頭60文字、字下げは除く）", "副作用": "なし", "エラー": "なし（該当が無ければ空リスト）", "補足": "見出しに「完了」を含む節の行は、語の有無にかかわらず除く"}
def read_backlog_open_items(text: str) -> list[str]:
    items: list[str] = []
    section = ""
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("## "):
            section = line
            continue
        if section == "" or _is_section(section, BACKLOG_HEADING) or DONE_WORD in section:
            continue
        body = line.strip()
        if not body.startswith("- ") or DONE_WORD in body:
            continue
        if any(word in body for word in OPEN_WORDS):
            items.append(body[:LABEL_LEN])
    return items


# {"責務": "見出しの行が、指定した節の名前かを判定する", "処理": "見出しの（ ）の補足を除いた名前で比べる", "引数": {"heading": "見出しの行（## で始まる）", "name": "節の名前（例: ## 未着手）"}, "戻り値": "一致すれば True", "副作用": "なし", "エラー": "なし", "補足": "「## 未着手（ブロッカーなし）」も「## 未着手」と同じ節として扱う"}
def _is_section(heading: str, name: str) -> bool:
    return heading.split("（")[0].split("(")[0].strip() == name


# {"責務": "gh と台帳から、全種類の候補を集める", "処理": "PR・台帳・Issue の順に集める。gh の失敗は、その種類を0件として警告に入れる", "引数": {"fetch": "gh api を呼ぶ関数（endpoint を受け、一覧を返す）", "backlog_text": "台帳ファイルの文字列。None なら読まない（0件）"}, "戻り値": "(候補のリスト, 警告の文字列のリスト)", "副作用": "fetch を呼ぶ", "エラー": "GhError は警告にして握る（黙って捨てない）", "補足": "Issue は pull_request を含むものを除く"}
def collect_candidates(
    fetch: Callable[[str], list],
    backlog_text: Optional[str],
) -> tuple[list[Candidate], list[str]]:
    cands: list[Candidate] = []
    warnings: list[str] = []

    # a. 開いている PR（1件ずつ）
    try:
        prs = fetch(f"repos/{REPO}/pulls?state=open&per_page=100")
        for pr in prs:
            cands.append(
                Candidate(KIND_PR, f"PR処理 #{pr['number']} {pr['title']}", SRC_PR)
            )
    except GhError as exc:
        warnings.append(f"PRの候補を0件として扱います: {exc}")
    except (KeyError, TypeError) as exc:
        warnings.append(f"PRの候補を0件として扱います: 項目が読めません（{exc}）")

    # b. 台帳の「## 未着手」（1行1件）と、台帳全体の未完了の行
    if backlog_text is None:
        warnings.append("台帳の候補を0件として扱います: 台帳を読めません")
    else:
        for item in read_backlog_items(backlog_text):
            cands.append(Candidate(KIND_BACKLOG, item, SRC_BACKLOG))
        for item in read_backlog_open_items(backlog_text):
            cands.append(Candidate(KIND_BACKLOG_OPEN, item, SRC_BACKLOG))

    # c. 開いている Issue（pull_request を含むものは除く）
    try:
        issues = fetch(f"repos/{REPO}/issues?state=open&per_page=100")
        for issue in issues:
            if "pull_request" in issue:
                continue
            cands.append(
                Candidate(KIND_ISSUE, f"Issue #{issue['number']} {issue['title']}", SRC_ISSUE)
            )
    except GhError as exc:
        warnings.append(f"Issueの候補を0件として扱います: {exc}")
    except (KeyError, TypeError) as exc:
        warnings.append(f"Issueの候補を0件として扱います: 項目が読めません（{exc}）")

    # 警告の中の改行は1行にする
    warnings = [" ".join(w.split()) for w in warnings]
    return cands, warnings


# {"責務": "候補の一覧を、バッチと補充に分けて区分を付ける", "処理": "先頭 limit 件を「バッチ」、残りを「補充」にする", "引数": {"cands": "候補のリスト", "limit": "バッチの上限件数"}, "戻り値": "区分を付けた候補のリスト（同じ実体）", "副作用": "各候補の tag を書き換える", "エラー": "なし", "補足": "候補が limit 以下なら全部がバッチ"}
def assign_tags(cands: list[Candidate], limit: int) -> list[Candidate]:
    for index, cand in enumerate(cands):
        cand.tag = TAG_BATCH if index < limit else TAG_SUPPLEMENT
    return cands


# {"責務": "件数の判定に使う合計と種類ごとの件数を作る", "処理": "全種類の件数を0で初期化し、候補を数える", "引数": {"cands": "候補のリスト", "limit": "バッチの上限件数"}, "戻り値": "合計・種類ごと・バッチ件数・補充件数を持つ辞書", "副作用": "なし", "エラー": "なし", "補足": "種類は0件でも必ず出す"}
def summarize(cands: list[Candidate], limit: int) -> dict:
    per_kind = {kind: 0 for kind in KINDS}
    for cand in cands:
        per_kind[cand.kind] += 1
    batch = min(len(cands), limit)
    return {
        "合計": len(cands),
        "種類ごと": per_kind,
        "バッチ件数": batch,
        "補充件数": len(cands) - batch,
    }


# {"責務": "スクリプトの本体。候補を集め、出力し、終了コードを決める", "処理": "引数を読み、候補を集めて区分を付け、JSON行と合計の行を標準出力に出す。件数が8未満なら終了コード3", "引数": {"argv": "コマンドライン引数（省略時は sys.argv）", "fetch": "gh api の呼び出し口（省略時は gh_json）", "backlog_text": "台帳の文字列（省略時は実ファイルを読む）"}, "戻り値": "終了コード（0・2・3）", "副作用": "標準出力と標準エラーに書く。台帳と gh を読む", "エラー": "--limit が 8 未満は argparse が終了コード2で止める", "補足": "テストから fetch と backlog_text を差し替えて呼ぶ"}
def main(
    argv: Optional[list[str]] = None,
    *,
    fetch: Callable[[str], list] = gh_json,
    backlog_text: Optional[str] = None,
) -> int:
    parser = argparse.ArgumentParser(description="次の並列バッチの候補を集める")
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_LIMIT,
        help=f"バッチの上限件数（{MIN_BATCH}以上、既定 {DEFAULT_LIMIT}）",
    )
    args = parser.parse_args(argv)
    if args.limit < MIN_BATCH:
        parser.error(f"--limit は {MIN_BATCH} 以上にしてください")

    # 台帳は、テストで文字列が渡されなければ実ファイルを読む
    if backlog_text is None:
        try:
            backlog_text = (ROOT / BACKLOG_PATH).read_text(encoding="utf-8")
        except OSError as exc:
            print(f"台帳を読めませんでした（{exc}）", file=sys.stderr)

    cands, warnings = collect_candidates(fetch, backlog_text)
    for warning in warnings:
        print(warning, file=sys.stderr)

    assign_tags(cands, args.limit)
    for cand in cands:
        row = {"区分": cand.tag, "種類": cand.kind, "ラベル": cand.label, "出所": cand.source}
        print(json.dumps(row, ensure_ascii=False))

    summary = summarize(cands, args.limit)
    print(json.dumps(summary, ensure_ascii=False))

    if summary["合計"] < MIN_BATCH:
        print(
            f"候補が {MIN_BATCH} 件未満です（{summary['合計']} 件）。"
            "独立した単位を増やしてから並列バッチを作ってください。",
            file=sys.stderr,
        )
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
