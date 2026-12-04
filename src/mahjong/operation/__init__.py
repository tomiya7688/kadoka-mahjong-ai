"""操作（入力）の層: 画像の上の位置を画面へ変換し、入力を送る。

構成:
- geometry: 画像の位置と画面の位置の変換
- events: 入力イベント（移動・クリック・キー）と、位置からの変換
- backend: 送り先の約束と、記録用のバックエンド
- x11: X11 の XTEST による実際の入力（Linux）
- safety: 緊急停止と確認モード
- executor: 入力の列を順に送る

OS ごとの実装は x11 のほかに、Windows・macOS のバックエンドを足す（未実装。設計は docs/features/operation-input.md）。
"""
