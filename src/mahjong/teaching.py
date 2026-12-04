"""教示データ（画像の牌の種類の対応）の形式と保存。

1件の教示は、切り出した牌の画像のファイル名、牌の種類、記録した日時、任意のメモ（短い文字列）からなる。
保存先は利用者が指定したフォルダで、JSON Lines（1行に1件）の索引ファイルと、画像のフォルダにまとめる。
画面全体のスクリーンショットは保存しない。個人情報を含みうるものは教示データに入れない（利用者の責任）。
"""

import json
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

# 形式の版。形式を変えたときに増やす
FORMAT_VERSION = 1
# メモの最大の長さ（文字数）。個人情報を入れにくくするため短くする
MEMO_MAX = 80
# 索引ファイルの名前と、画像のフォルダの名前
INDEX_NAME = "labels.jsonl"
IMAGE_DIR = "images"


@dataclass(frozen=True)
class Label:
    # JSON-like comment
    # {
    #   "責務": { "Label": "教示1件（画像・牌の種類・日時・任意のメモ）を保持する" },
    #   "フィールド": {
    #     "id": "教示の一意な番号（UUID）",
    #     "image": "画像ファイルの相対パス（保存フォルダからの相対）",
    #     "kind": "牌の種類（0〜33）",
    #     "recorded_at": "記録した日時（UTC、ISO 8601）",
    #     "memo": "任意のメモ（MEMO_MAX 以下）"
    #   }
    # }
    id: str
    image: str
    kind: int
    recorded_at: str
    memo: str = ""


# JSON-like comment
# {
#   "責務": { "validate_label": "教示の値が形式に合うかを確かめる" },
#   "処理": ["牌の種類が0〜33か確かめる", "メモの長さが MEMO_MAX 以下か確かめる", "画像のパスが絶対パスや上位フォルダへのパスでないか確かめる"],
#   "引数": { "label": "確かめる教示" },
#   "エラー": { "ValueError": "形式に合わない" }
# }
def validate_label(label: Label) -> None:
    if not 0 <= label.kind < 34:
        raise ValueError(f"牌の種類が不正です: {label.kind}")
    if len(label.memo) > MEMO_MAX:
        raise ValueError("メモが長すぎます")
    path = Path(label.image)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("画像のパスは保存フォルダの中の相対パスにしてください")


# JSON-like comment
# {
#   "責務": { "add_label": "画像を保存し、教示を索引に1件追加する" },
#   "処理": [
#     "教示の番号と日時を決める",
#     "画像のバイト列を画像フォルダに保存する",
#     "教示の値を確かめ、索引に1行追加する"
#   ],
#   "引数": {
#     "store": "保存フォルダ",
#     "image_bytes": "画像のバイト列（PNGなど）",
#     "kind": "牌の種類（0〜33）",
#     "memo": "任意のメモ"
#   },
#   "戻り値": { "label": "追加した教示" },
#   "エラー": { "ValueError": "値が形式に合わない" }
# }
def add_label(store: Path, image_bytes: bytes, kind: int, memo: str = "") -> Label:
    label_id = uuid.uuid4().hex
    image_rel = f"{IMAGE_DIR}/{label_id}.png"
    label = Label(
        id=label_id,
        image=image_rel,
        kind=kind,
        recorded_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        memo=memo,
    )
    validate_label(label)
    (store / IMAGE_DIR).mkdir(parents=True, exist_ok=True)
    (store / image_rel).write_bytes(image_bytes)
    with (store / INDEX_NAME).open("a", encoding="utf-8") as index:
        index.write(json.dumps({"version": FORMAT_VERSION, **asdict(label)}, ensure_ascii=False) + "\n")
    return label


# JSON-like comment
# {
#   "責務": { "list_labels": "索引から、保存されている教示をすべて読む" },
#   "処理": ["索引ファイルが無ければ空の一覧を返す", "1行ずつ読み、形式を確かめる"],
#   "引数": { "store": "保存フォルダ" },
#   "戻り値": { "labels": "教示の列" }
# }
def list_labels(store: Path) -> list[Label]:
    index_path = store / INDEX_NAME
    if not index_path.exists():
        return []
    labels = []
    for line in index_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        record.pop("version", None)
        label = Label(**record)
        validate_label(label)
        labels.append(label)
    return labels


# JSON-like comment
# {
#   "責務": { "delete_label": "教示を索引から消し、その画像も消す" },
#   "処理": ["索引から該当の行を除く", "画像ファイルを消す（保存フォルダの中のものだけ）"],
#   "引数": { "store": "保存フォルダ", "label_id": "消す教示の番号" },
#   "戻り値": { "deleted": "消せたら真（該当がなければ偽）" }
# }
def delete_label(store: Path, label_id: str) -> bool:
    labels = list_labels(store)
    target = [label for label in labels if label.id == label_id]
    if not target:
        return False
    kept = [label for label in labels if label.id != label_id]
    with (store / INDEX_NAME).open("w", encoding="utf-8") as index:
        for label in kept:
            index.write(json.dumps({"version": FORMAT_VERSION, **asdict(label)}, ensure_ascii=False) + "\n")
    image = (store / target[0].image).resolve()
    if image.is_file() and store.resolve() in image.parents:
        image.unlink()
    return True
