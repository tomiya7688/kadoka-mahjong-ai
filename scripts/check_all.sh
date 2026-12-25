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

echo "== 並列の単位の表の検査（docs/process/batches/*.md。README.md を除く） =="
shopt -s nullglob
for batch in docs/process/batches/*.md; do
  if [[ "$(basename "$batch")" == "README.md" ]]; then
    continue
  fi
  python3 scripts/parallel_batch.py "$batch"
done
shopt -u nullglob

echo "== markdownlint =="
npx --yes markdownlint-cli2@0.13.0 "docs/**/*.md" "README.md" "CONTRIBUTING.md"

echo "== 作業単位の更新行数（計測のみ。失敗にはしない） =="
python3 scripts/work_unit_report.py

echo "== すべての検査が通りました =="
