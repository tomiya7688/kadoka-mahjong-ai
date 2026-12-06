# ADR-0011: 操作の設定は、tkinter のネイティブの窓で編集する

> 状態: 採用（窓の実装は CI で確かめる） / 日付: 2026-12-06 / 親ページ: [判断記録](README.md)
> 関連: [操作の入力方法](../features/operation-input.md)、[ADR-0010](0010-settings-ui-method.md)（置き換え）、[Issue #8](https://github.com/tomiya7688/kadoka-mahjong-ai/issues/8)

## 状況

緊急停止の組み合わせと確認モードを、利用者が画面で指定したい（Issue #8）。
ADR-0010 は、127.0.0.1 だけで待つローカルのウェブ画面を選んだ。しかし、利用者はブラウザを開いて URL を見る操作を望まず、ネイティブの窓（GUI）を求めた。

## 決定

- 設定の窓は、標準の GUI ライブラリ tkinter で作る（Python に標準で付く。追加の依存は増やさない）。
- 入力の検査と保存は、窓とは別の関数（`build_settings`、`save_settings`）に置く。窓は、それを呼ぶだけにする。検査の規則を窓の側に持たない。
- 保存は、検査してから、一時ファイル経由で置き換える（`save_settings_file`）。誤りの値は保存しない。
- tkinter は、窓を開くときだけ読む。tkinter が無い環境でも、他の機能は動く。

## 却下した案と理由

- ウェブ画面（ADR-0010）: ブラウザと URL の操作が要り、利用者の期待（ネイティブの窓）に合わない。合言葉と Host の検査も、ウェブ画面だから必要になった仕組みだった。
- PySide や Qt などの外部ライブラリ: 依存が大きく、三つのOSで配るのが重いため採らない。
- 設定ファイルの直接編集だけ: 利用者が組み合わせを画面で指定するという要求に応えないため採らない。

## 結果

- 検査と保存は、tkinter なしで、テストで確かめる（`tests/test_operation_settings_gui_logic.py`）。
- 窓は、tkinter と画面がある環境で、テストで確かめる（`tests/test_operation_settings_window.py`）。CI の Linux ジョブでは `MAHJONG_REQUIRE_GUI=1` を付け、tkinter が無ければ失敗にする。
- ADR-0010 のウェブ画面は取り下げる。

## 残り

- 窓を起動する入口（利用者がコマンドで窓を開く手順）。
- 実機（利用者の環境）での窓の確認。
