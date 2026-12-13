"""外部プロセスの AI（標準入出力）のテスト。

テストの中で一時ディレクトリに小さな Python スクリプトを書き、それを外部プロセスとして起動する。
設計: docs/features/ai-interface.md「外部プロセスの AI（標準入出力）」
"""

import shlex
import sys
import time

import pytest

from mahjong.ai_api import IllegalDecision, load_policy
from mahjong.external_ai import ExternalAIError, ExternalPolicy
from mahjong.reference import draw, start_round
from mahjong.state_view import build_view


def write_script(tmp_path, body: str):
    # JSON-like comment
    # {
    #   "責務": { "write_script": "テスト用の外部 AI のスクリプトを作る" },
    #   "引数": { "tmp_path": "一時ディレクトリ", "body": "スクリプトの中身（Python のコード）" },
    #   "戻り値": { "command": "起動コマンド（python の実行ファイルとスクリプトのパス）" }
    # }
    path = tmp_path / "external_bot.py"
    path.write_text(body, encoding="utf-8")
    return f"{shlex.quote(sys.executable)} {shlex.quote(str(path))}"


def test_external_policy_returns_legal_action(tmp_path):
    # 受け取った legal の最初の行動を1行で返すスクリプト
    command = write_script(
        tmp_path,
        "import json, sys\n"
        "view = json.loads(sys.stdin.readline())\n"
        "print(json.dumps(view['legal'][0]), flush=True)\n",
    )
    policy = load_policy(f"exec:{command}")
    try:
        view = build_view(draw(start_round(4))[0], 0)
        assert policy(view) == view.legal[0]
    finally:
        policy.close()


def test_external_policy_rejects_illegal_action(tmp_path):
    # 合法でない行動（存在しない種類）を返すスクリプト
    command = write_script(
        tmp_path,
        "import sys\n"
        "sys.stdin.readline()\n"
        'print(\'{"type": "discard", "kind": 99, "riichi": false}\', flush=True)\n',
    )
    policy = ExternalPolicy(command)
    try:
        view = build_view(draw(start_round(4))[0], 0)
        with pytest.raises(IllegalDecision):
            policy(view)
    finally:
        policy.close()


def test_external_policy_times_out(tmp_path):
    # 応答しないスクリプト（制限時間はテストのため 0.5 秒）
    command = write_script(
        tmp_path,
        "import sys, time\nsys.stdin.readline()\ntime.sleep(5)\n",
    )
    policy = ExternalPolicy(command, timeout=0.5)
    try:
        view = build_view(draw(start_round(4))[0], 0)
        with pytest.raises(ExternalAIError):
            policy(view)
    finally:
        policy.close()


# JSON-like comment
# {
#   "責務": { "_BigView": "to_dict が大きな状態を返す偽の状態ビュー（送信をブロックさせるため）" },
#   "フィールド": { "legal": "合法な行動（空）" }
# }
class _BigView:
    legal: list = []

    def to_dict(self):
        return {"pad": "x" * 2_000_000}


def test_external_policy_send_blocked_times_out(tmp_path):
    # stdin を読まずに眠る子へ、パイプに入りきらない状態を送る
    command = write_script(tmp_path, "import time\ntime.sleep(10)\n")
    policy = ExternalPolicy(command, timeout=0.5)
    try:
        with pytest.raises(ExternalAIError):
            policy(_BigView())
        # 強制終了されていて、プロセスは終了している
        assert policy._process.wait(timeout=5) is not None
    finally:
        policy.close()


def test_external_policy_past_deadline_raises(tmp_path):
    command = write_script(tmp_path, "import time\ntime.sleep(10)\n")
    policy = ExternalPolicy(command)
    try:
        policy.set_deadline(time.monotonic() - 1)
        view = build_view(draw(start_round(4))[0], 0)
        with pytest.raises(ExternalAIError, match="対戦の制限時間"):
            policy(view)
    finally:
        policy.close()
