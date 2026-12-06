"""操作の設定を、ネイティブの窓（tkinter）で編集する（ADR-0011）。

構成:
- 入力の検査と保存は、窓とは別の関数（build_settings、save_settings）にする。tkinter が無くても、テストで確かめられる。
- 窓（SettingsWindow）は、その関数を呼ぶだけにする。検査の規則を窓の側に持たない。
- tkinter は、窓を開くときだけ読む（import しない環境でも、他の機能は動く）。
"""

from pathlib import Path

from mahjong.operation.settings import OperationSettings, save_settings_file, settings_from_dict


# JSON-like comment
# {
#   "責務": { "build_settings": "窓の入力（組み合わせの文字列、確認の真偽、確認の単位の文字列）を、検査した設定にする" },
#   "引数": {
#     "hotkey_text": "緊急停止の組み合わせ（例: Control_L+Alt_L+Escape）",
#     "confirm": "確認するかの真偽",
#     "batch_text": "確認の単位（整数の文字列）"
#   },
#   "戻り値": { "settings": "検査済みの設定" },
#   "エラー": { "ValueError": "組み合わせ・確認の単位のいずれかが不正（利用者に示す文を含む）" }
# }
def build_settings(hotkey_text: str, confirm: bool, batch_text: str) -> OperationSettings:
    text = batch_text.strip()
    try:
        batch = int(text)
    except ValueError as error:
        raise ValueError("確認の単位は整数で入力してください") from error
    return settings_from_dict({
        "emergency_hotkey": hotkey_text.strip(),
        "confirm": bool(confirm),
        "confirm_batch": batch,
    })


# JSON-like comment
# {
#   "責務": { "save_settings": "検査済みの設定を、設定ファイルへ保存する" },
#   "引数": { "path": "保存先の設定ファイル", "settings": "検査済みの設定" },
#   "副作用": "保存先のファイルを置き換える",
#   "エラー": { "OSError": "保存できなかった" }
# }
def save_settings(path: Path, settings: OperationSettings) -> None:
    save_settings_file(Path(path), settings)


# JSON-like comment
# {
#   "責務": { "SettingsWindow": "設定を編集する窓。入力を検査して、正しいときだけ保存する" },
#   "フィールド": {
#     "root": "tkinter の窓（Tk）",
#     "path": "設定ファイルの場所",
#     "hotkey_var": "組み合わせの入力欄の値",
#     "confirm_var": "確認の有無のチェックボックスの値",
#     "batch_var": "確認の単位の入力欄の値",
#     "status_var": "結果を表示する文"
#   }
# }
class SettingsWindow:
    # JSON-like comment
    # {
    #   "責務": { "__init__": "窓の部品を作り、現在の設定を入れる" },
    #   "引数": { "root": "tkinter の窓（Tk）", "path": "設定ファイルの場所", "settings": "最初に表示する設定" }
    # }
    def __init__(self, root, path: Path, settings: OperationSettings) -> None:
        import tkinter as tk
        from tkinter import ttk

        self.root = root
        self.path = Path(path)
        root.title("操作の設定")
        self.hotkey_var = tk.StringVar(value="+".join(settings.emergency_hotkey))
        self.confirm_var = tk.BooleanVar(value=settings.confirm)
        self.batch_var = tk.StringVar(value=str(settings.confirm_batch))
        self.status_var = tk.StringVar(value="")

        frame = ttk.Frame(root, padding=12)
        frame.grid(sticky="nsew")
        ttk.Label(frame, text="緊急停止の組み合わせ（例: Control_L+Alt_L+Escape）").grid(row=0, column=0, sticky="w")
        ttk.Entry(frame, textvariable=self.hotkey_var, width=44).grid(row=1, column=0, sticky="ew", pady=(0, 8))
        ttk.Checkbutton(frame, text="送る前に確認する", variable=self.confirm_var).grid(row=2, column=0, sticky="w")
        ttk.Label(frame, text="確認の単位（1 以上の整数）").grid(row=3, column=0, sticky="w", pady=(8, 0))
        ttk.Spinbox(frame, from_=1, to=1000, textvariable=self.batch_var, width=8).grid(row=4, column=0, sticky="w")
        ttk.Button(frame, text="保存", command=self.on_save).grid(row=5, column=0, sticky="e", pady=(12, 0))
        ttk.Label(frame, textvariable=self.status_var, foreground="#444").grid(row=6, column=0, sticky="w", pady=(8, 0))

    # JSON-like comment
    # {
    #   "責務": { "on_save": "入力を検査し、正しければ保存して結果を出す。誤りなら保存せず、理由を出す" },
    #   "副作用": "正しい設定だけ、設定ファイルを置き換える",
    #   "処理": ["入力を build_settings で検査する", "誤りなら保存しない", "保存に失敗したら、その旨を出す"]
    # }
    def on_save(self) -> None:
        try:
            settings = build_settings(self.hotkey_var.get(), self.confirm_var.get(), self.batch_var.get())
        except ValueError as error:
            self.status_var.set(f"保存しませんでした: {error}")
            return
        try:
            save_settings(self.path, settings)
        except OSError as error:
            self.status_var.set(f"保存できませんでした: {error}")
            return
        self.status_var.set("保存しました")


# JSON-like comment
# {
#   "責務": { "run_settings_window": "設定の窓を開き、閉じるまで待つ（利用者が操作する入口）" },
#   "引数": { "path": "設定ファイルの場所（無ければ既定値を表示する）" },
#   "エラー": { "ImportError": "tkinter が使えない環境（Python に tkinter が入っていない）" }
# }
def run_settings_window(path: Path) -> None:
    import tkinter as tk

    from mahjong.operation.settings import load_settings

    path = Path(path)
    settings = load_settings(path) if path.exists() else OperationSettings()
    root = tk.Tk()
    SettingsWindow(root, path, settings)
    root.mainloop()
