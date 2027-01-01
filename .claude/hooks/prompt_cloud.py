"""クラウド用UserPromptSubmitフック: 単独の「次」を共通の読み替え指示に展開する（個人情報・E:依存なし）。"""

import json
import sys

NEXT_WORDS = {"次", "つぎ", "次へ", "next", "n"}
NEXT_TEXT = (
    "[自動読み替え] ユーザーの「次」は次の指示を意味する。"
    "並列作業ルール（必須）: 台帳の未着手・Issue・設計書から、互いに独立した作業単位を8〜12件選び、"
    "別々のブランチ・worktreeで並列に起動する。直列にしない。"
    "8件未満なら、作業の種類（PRの処理・PRの作成・設計を深める・実装・評価と設計書更新とIssue・Issueの確認・学習の実行）ごとに候補を列挙し、"
    "8件に届かない理由を1件ずつ書く。"
    "作業単位ごとにコミット・push・PRを作り、自己レビュー・CodeRabbit・Copilot・Sourcery に依頼する。"
    "学習は、テストの時だけ1コアを指定し、通常はGPU優先でCPUにフォールバックする。"
    "区切りのよい所（関連テスト通過・設計書更新済み）まで確認なしで進める。迷う時は進める。"
    "完了後は結果と次の候補を短く1回だけ報告する。"
    "破壊的操作・課金・秘密・必須レビュー/CIの迂回は確認する。"
)


# {"責務":{"main":"「次」だけの入力に読み替え指示を添える"},
#  "処理":["入力JSONを読む","promptが「次」類なら追加文脈を出力する"],
#  "引数":[],"戻り値":[],"副作用":{"stdout":"追加文脈のJSON"}}
def main():
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except ValueError:
        return
    if str(data.get("prompt", "")).strip().lower() in NEXT_WORDS:
        out = {
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": NEXT_TEXT,
            }
        }
        print(json.dumps(out, ensure_ascii=False))


main()
