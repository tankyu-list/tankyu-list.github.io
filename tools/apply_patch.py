#!/usr/bin/env python3
"""修正パッチJSONを data/opportunities.json へ適用する（標準ライブラリのみ）。

パッチ形式（配列）:
  [
    {"id": "opp-001", "changes": {"deadlineDate": "2027-08-31",
                                   "deadlineText": "2027-08-31"}},
    {"id": null, "add": { ...新規項目の全フィールド（id以外）... }}
  ]

- id 指定の部分更新と、新規追加（id は自動採番）に対応する。
- 適用前に全パッチを検証し、1件でも不正なら何も変更しない。
- 適用後は validate_data と同じ検証を通してから書き込む。
- 生成AIを使う場合も使わない場合も、この入出力境界だけを共有する。

使い方: python3 tools/apply_patch.py patch.json [--dry-run]
"""
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_data import REQUIRED, validate  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "opportunities.json"
PATCHABLE = [k for k in REQUIRED if k != "id"]


def next_id(items):
    nums = [int(it["id"].split("-")[1]) for it in items]
    return f"opp-{max(nums, default=0) + 1:03d}"


def apply(doc, patches):
    """(新しいdoc, 変更ログ) を返す。不正があれば ValueError。"""
    if not isinstance(patches, list):
        raise ValueError("パッチは配列にしてください")
    if not patches:
        return doc, []  # [] は「変更なし」（生成AIの手順でもこう出力させる）
    items = [dict(it) for it in doc["items"]]
    by_id = {it["id"]: it for it in items}
    log = []
    for i, p in enumerate(patches):
        if not isinstance(p, dict):
            raise ValueError(f"patch[{i}]: オブジェクトではありません")
        if p.get("add") is not None:
            new = p["add"]
            if not isinstance(new, dict):
                raise ValueError(f"patch[{i}]: add はオブジェクトにしてください")
            unknown = set(new) - set(PATCHABLE)
            if unknown:
                raise ValueError(f"patch[{i}]: 未知の項目 {sorted(unknown)}")
            missing = [k for k in PATCHABLE if k not in new]
            if missing:
                raise ValueError(f"patch[{i}]: 新規追加に不足項目 {missing}")
            item = {"id": next_id(items), **new}
            items.append(item)
            by_id[item["id"]] = item
            log.append(f"追加 {item['id']} {item['name']}")
            continue
        pid = p.get("id")
        changes = p.get("changes")
        if pid not in by_id:
            raise ValueError(f"patch[{i}]: id {pid!r} が存在しません")
        if not isinstance(changes, dict) or not changes:
            raise ValueError(f"patch[{i}]: changes が空です")
        unknown = set(changes) - set(PATCHABLE)
        if unknown:
            raise ValueError(f"patch[{i}]: 変更できない項目 {sorted(unknown)}")
        item = by_id[pid]
        for key, value in changes.items():
            if item[key] != value:
                log.append(f"更新 {pid} {item['name']}: {key} {item[key]!r} -> {value!r}")
                item[key] = value
    new_doc = {"schemaVersion": doc["schemaVersion"],
               "updatedAt": date.today().isoformat(), "items": items}
    errors = validate(new_doc)
    if errors:
        raise ValueError("適用後の検証エラー:\n - " + "\n - ".join(errors))
    return new_doc, log


def main(argv):
    dry = "--dry-run" in argv
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1:
        print(__doc__)
        return 2
    doc = json.loads(DATA.read_text(encoding="utf-8"))
    try:
        patches = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"パッチファイルを読み込めません: {e}")
        return 1
    try:
        new_doc, log = apply(doc, patches)
    except ValueError as e:
        print(f"パッチを適用できません: {e}")
        return 1
    for line in log:
        print(line)
    if not log:
        print("変更はありません")
        return 0
    if dry:
        print("（--dry-run のため書き込んでいません）")
        return 0
    DATA.write_text(json.dumps(new_doc, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    print(f"適用しました: 全 {len(new_doc['items'])} 件")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
