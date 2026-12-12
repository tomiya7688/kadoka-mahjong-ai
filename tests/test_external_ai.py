"""外部プロセスの AI（標準入出力）のテスト。

テストの中で一時ディレクトリに小さな Python スクリプトを書き、それを外部プロセスとして起動する。
設計: docs/features/ai-interface.md「外部プロセスの AI（標準入出力）」
"""

import shlex
import sys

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
