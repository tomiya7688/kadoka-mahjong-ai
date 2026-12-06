# 操作の入力方法: OSごとの調査、実装、緊急停止、確認モード

## 要約

- 目的: AIの行動を、画面の入力（マウスとキー）として送る方法を決め、動く形にする（Issue #8、[ADR-0009](../decisions/0009-operation-input-method.md)）。
- 結果:
  - 入力の層（`src/mahjong/operation/`）を実装した。座標の変換、入力イベント、送り先の約束、緊急停止、確認モード、実行器。
  - Linux（X11）の入力（XTEST）を実装し、Xvfb の上で「移動・ボタンの押下と離し・キーの押下と離し」が期待どおり X サーバーに現れることを、CI（`.github/workflows/tests.yml`）で確かめる。
  - Windows（SendInput と SetCursorPos）と macOS（CGEvent）の入力を実装した。実機は無いので、各OSの CI ランナーで同じ種類の検証を行う。
- 状態: Linux（X11）、Windows、macOS は実装済み（CI の結果は下の「検証」を参照）。Wayland は未実装。
- 最終確認日: 2026-12-04
- 親ページ: [設計書の目次](../README.md)
- 関連機能・ADR: [操作の設定](operation.md)、[ADR-0009](../decisions/0009-operation-input-method.md)、[ADR-0011](../decisions/0011-settings-native-window.md)

## 方式

- 操作の基準は、認識した牌の位置（取り込んだ画像の画素）とする。画像の大きさと、画像が映している画面の範囲から、画面の位置へ比例で変える（`geometry.py`）。
- 1回の打牌は、移動 → 左ボタンの押下と離し（`events.py` の `click_events`）の列にする。
- 入力は、送り先（バックエンド）へ順に送る（`executor.py`）。送り先は約束（`backend.py`）を満たせばよい。

## OSごとの入力方法（候補と状態）

| OS | 候補 | 必要な権限 | 状態 |
| --- | --- | --- | --- |
| Linux（X11） | XTEST 拡張（libXtst を ctypes で呼ぶ） | 通常は不要 | 実装済み。CI（Xvfb）で確認 |
| Windows | SendInput（入力の合成）、SetCursorPos（移動） | 通常は不要（管理者の画面には届かない場合がある） | 実装済み（`windows.py`）。CI ランナーで確認 |
| macOS | CGEvent（CGEventPost で投稿） | アクセシビリティなどの許可が必要な場合がある | 実装済み（`macos.py`）。CI ランナーで確認 |
| Linux（Wayland） | uinput、または XDG RemoteDesktop のポータル | uinput は /dev/uinput へのアクセス権が必要 | 未実装 |

- 出典の注意: Windows・macOS・Wayland の候補は、公開されている二次情報から整理した。各OSの一次情報で確かめるまでは、決定の根拠にしない。

## 緊急停止

- 実装: `EmergencyStop`（`safety.py`）。別のスレッドから `trigger()` で止める。実行器は、入力を1つ送る前に毎回 `check()` する。止まった後は、以後の入力を1つも送らない（`Stopped` を出す）。
- 組み合わせ: 既定は Control + Alt + Escape（`hotkey.py` の `EMERGENCY_KEYS`）。押されたことは、バックエンドの `key_is_down` を一定の間隔で読んで判定する（OS のグローバルなキーの取得は使わない）。組み合わせが押されると `trigger()` を呼ぶ。
- 検証: X11 では、実際のキー入力で組み合わせが緊急停止を働かせることをテストで確かめる。Windows と macOS も、CI で同じ確かめをする（`tests/test_operation_native.py`）。CI（f6f815c）で、3つのジョブすべてが通った。
- macOS の注意: 修飾キー（Control・Option）は、フラグの変化（flagsChanged）として送り、押されている修飾のフラグを送る入力ごとに設定する。押下の読み取りは、セッションと HID の両方の修飾フラグを見る。
- 組み合わせの指定: 文字列（例: `Control_L+Alt_L+Escape`）から組に変える `parse_hotkey`（`hotkey.py`）を実装した。空・未知のキー・重複・1つだけの組み合わせは誤りにする（`tests/test_operation_hotkey_config.py`）。
- 未決定: 組み合わせを指定する設定の画面、押されたことの画面表示。
- 確認: 止められたとき、送られた入力は止まる直前までの列になる（テストで確かめる）。

## 確認モード

- 実装: `ConfirmGate`（`safety.py`）。承認の関数に、これから送るまとまりを渡し、承認されなければ `Declined` を出して、そのまとまりを送らない。
- まとまりの単位（`batch`）は設定する。1 なら入力ごと、2 なら打牌（移動とクリック）ごとに承認を求める。
- 既定値: 確認する（安全側）。`CONFIRM_BY_DEFAULT`（`confirm.py`）。利用者が無効にしたときだけ、承認を求めずに送る（`make_gate`）。
- 承認の画面: 送る入力を番号つきの日本語で表示し、「送りますか？ [y/N]」と聞く（`console_approver`）。y か yes のときだけ承認し、それ以外と入力の終わりは拒否する。テストは `tests/test_operation_confirm.py`。
- 窓での承認: `approval_gui.py` の `make_dialog_approver`。tkinter のダイアログに、送る入力を表示して「はい」のときだけ承認する。実行の入口 `run_operation` の `approve` に渡す。テスト: `tests/test_operation_approval_gui.py`（ダイアログは偽物に差し替える）。

## 検証

- Windows と macOS（`tests/test_operation_native.py`）: そのOSの CI ランナーで、移動・ボタンの押下と離し・キーの押下と離し・打牌の列・緊急停止を確かめる。`MAHJONG_REQUIRE_NATIVE=1` で、入力が使えなければ失敗にする。
- 単体テスト（`tests/test_operation.py`、OS に触らない）: 座標の変換の値、入力の列が期待どおりか（記録用のバックエンドで比べる）、緊急停止（送る前・送っている途中）、確認モード（拒否・単位ごとの承認）。
- X11 の検証（`tests/test_operation_x11.py`、Xvfb の上）: 移動後のポインタの位置、ボタンを押している間のマスク、キーを押している間の状態、打牌の列の結果、緊急停止後にポインタが動かないこと。
- CI: `.github/workflows/tests.yml` が、Linux（Xvfb と libXtst）、Windows、macOS の3つのジョブで検証する。Linux は全テストを実行し、`MAHJONG_REQUIRE_X11=1` で入力が使えなければ失敗させる。Windows と macOS は `MAHJONG_REQUIRE_NATIVE=1` で同様にする。
- 完了の確認は、CI の実行結果で行う（CI が緑になったことを確認してから、判断記録を更新する）。

## 設定ファイル

- 実装: `settings.py`。JSON の設定ファイルから、緊急停止の組み合わせ（`emergency_hotkey`）、確認モード（`confirm`）、確認の単位（`confirm_batch`）を読む。
- 読み方: 設定ファイルは、明示された場所だけを読む（自動で探さない）。ファイルを指定しなければ既定値を使う。
- 検査: 知らない項目、型の違い、不正な組み合わせ、1未満の単位は誤りにする（黙って既定値に戻さない）。JSON として読めない、中身が辞書でない、指定したファイルが無い、も誤り。
- テスト: `tests/test_operation_settings.py`。

## 実機での確認手順（利用者向け）

CI は、Linux（Xvfb）、Windows、macOS のランナーで入力を確かめる。利用者の実機では、次の手順で確かめる。どの手順も、入力が実際に送られるため、事前に送り先の画面を確かめておく。

1. **テスト**: リポジトリで `pip install -e .[dev]` の後に `pytest -q tests` を実行する。入力のテストは、実機の入力が使えないと飛ばされる（`MAHJONG_REQUIRE_NATIVE=1` を付けると、飛ばさず失敗にする）。
2. **緊急停止の確認**: 送り先の画面を開き、設定の組み合わせ（既定は Control + Alt + Escape）を押す。入力が止まることを確かめる。止まらなければ、そのOSの入力の権限（macOS のアクセシビリティなど）を確かめる。
3. **確認モードの確認**: 設定ファイルで `confirm` を真にし、入力の一覧が表示されて、`n` で何も送られないことを確かめる。
4. **ポインタの位置**: 小さな移動（画面の端から離れた位置）を送り、ポインタが期待の位置へ動くことを確かめる。

結果は、確かめた OS、画面の大きさ、設定の内容と合わせて記録する。失敗したら、その手順の番号と、表示された内容を残す。

## 実行の入口

- 実装: `runner.py` の `run_operation`。設定（組み合わせ、確認モード）に従って、緊急停止の監視、確認、実行を一つにまとめる。
- 監視は送り終わったら必ず止める。組み合わせが押されたら、それ以後の入力は送らない。
- テスト: `tests/test_operation_runner.py`（偽のキー状態で、送る・承認しない・組み合わせで止まる・監視が残らない、を確かめる）。

## 行動と操作の対応

- 実装: `actions.py`。行動の名前（例: pass、confirm）から、クリックかキー入力の手順の列への対応。
- 位置: 割合（0 以上 1 未満）で書く。画像の大きさに対して割合を画素に変え、既存の変換（`click_events`）で画面の位置にする。
- 定義の例: `{"actions": {"pass": [{"type": "click", "x": 0.5, "y": 0.9}], "confirm": [{"type": "key", "key": "Return"}]}}`
- 検査: 形の違い、知らない手順、送れないキー、割合の範囲外、空の名前・手順は誤りにする。定義のない行動は、操作せずに誤りにする（`KeyError`）。
- テスト: `tests/test_operation_actions.py`。
- 未実装: 推論（行動を選ぶ仕組み）との接続。定義を作る画面。待機の手順。

## 設定の窓

- 方式: [ADR-0011](../decisions/0011-settings-native-window.md)。tkinter のネイティブの窓（Python に標準で付く）。
- 構成: 入力の検査と保存は `settings_gui.py` の関数（`build_settings`、`save_settings`）に置き、窓はそれを呼ぶだけにする。
- 窓の内容: 緊急停止の組み合わせ（文字列）、送る前に確認するかのチェックボックス、確認の単位。保存を押すと、結果（保存した、または保存しなかった理由）を窓の下に表示する。
- テスト: 検査と保存は `tests/test_operation_settings_gui_logic.py`（tkinter なしで動く）。窓は `tests/test_operation_settings_window.py`（tkinter と画面が要る。CI の Linux では `MAHJONG_REQUIRE_GUI=1` で必須）。
- 起動: `python -m mahjong.operation.settings_cli`（窓を開く）。`--show` で現在の設定を JSON で表示する（窓が無い環境でも確かめられる）。`--file` で設定ファイルの場所を指定する。既定は `~/.mahjong-ai/operation.json`（`settings_cli.py`、テストは `tests/test_operation_settings_cli.py`）。
- 未実装: 実機（利用者の環境）での窓の確認。

## 未解決事項

- Windows と macOS の、実機（利用者の環境）での確認。CI のランナーで通っても、利用者の権限・画面の設定で異なることがある。
- Wayland の方式。
- 緊急停止の組み合わせを、利用者が設定の画面で指定できるようにすること（指定の文字列を解析する部分は実装済み。既定は Control + Alt + Escape）。
- 確認モードの窓での承認の、実機での確認（利用者の環境）。端末と窓の承認は実装済み。
- 画面の入力先（どのウィンドウに送るか）の確認。
