#!/usr/bin/env bash
# 作業の終わりに実行する検査をまとめて行うスクリプト。
#
# 役割:
#   CI（.github/workflows の tests.yml と docs.yml）と同じ検査を、ローカルで1回の実行にまとめる。
#   1つでも失敗したら、残りを続けずに終了コード 1 で止める。
#
# 使い方:
#   bash scripts/check_all.sh            # 全検査（テスト・設計書の検査・markdownlint）
#   bash scripts/check_all.sh --quick    # テストだけ（設計書の検査を省く）
#
# 注意:
#   テストが120秒を超える場合は、呼び出し側で run_in_background を使う。

set -euo pipefail

cd "$(dirname "$0")/.."

quick=0
if [[ "${1:-}" == "--quick" ]]; then
  quick=1
fi

echo "== 全テスト（pytest）=="
python3 -m pytest -q -rs

if [[ "$quick" -eq 1 ]]; then
  echo "== --quick のため、設計書の検査は省きます =="
  exit 0
fi

echo "== 設計書のリンク検査 =="
python3 scripts/check_docs.py

echo "== 並列の目安の検査 =="
python3 scripts/check_parallel_rule.py

echo "== エージェントの割合の検査（台帳）=="
# 既定は警告のみ。AGENT_RATIO_STRICT=1 の時だけ失敗にする（超過を直すまで全体の検査を止めないため）
if ! python3 scripts/agent_usage.py check; then
  if [[ "${AGENT_RATIO_STRICT:-0}" == "1" ]]; then
    echo "割合の検査が失敗しました（AGENT_RATIO_STRICT=1）" >&2
    exit 1
  fi
  echo "警告: 割合が目標を超えています。haiku だけで起動して目標に戻してください" >&2
fi

echo "== markdownlint =="
npx --yes markdownlint-cli2@0.13.0 "docs/**/*.md" "README.md" "CONTRIBUTING.md"

echo "== 作業単位の更新行数（計測のみ。失敗にはしない） =="
python3 scripts/work_unit_report.py

echo "== すべての検査が通りました =="
