"""アプリ層。MJAI 形式の入出力を、標準入出力・TCP・HTTP で AI として提供する。

コア（mahjong パッケージ）は MJAI 形式だけを扱い、ここで接続の形式を受け持つ。
設計: docs/features/ai-serving-api.md、docs/features/ai-connectors.md、ADR-0018・ADR-0019・ADR-0020
"""
