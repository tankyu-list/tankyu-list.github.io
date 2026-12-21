#!/usr/bin/env python3
"""data/opportunities.json の検証（Python標準ライブラリのみ）。

必須項目・重複（id/名称）・日付形式・URL形式・列挙値・項目間の整合を確認する。
項目名と列挙値は schema/opportunities.schema.json から読み込む。
終了コード: 0=正常, 1=検証エラー。
"""
import json
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "opportunities.json"
SCHEMA = ROOT / "schema" / "opportunities.schema.json"

# 項目名と列挙値は JSON Schema を正として読み込む（二重管理によるずれを防ぐ）
_ITEM = json.loads(SCHEMA.read_text(encoding="utf-8"))["$defs"]["item"]
REQUIRED = list(_ITEM["required"])
CATEGORIES = set(_ITEM["properties"]["category"]["enum"])
REGIONS = set(_ITEM["properties"]["region"]["enum"])
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# URL は印字可能な ASCII のみ。HTML の属性を壊しうる文字（引用符・山括弧・
# バッククォート・バックスラッシュ）と空白は認めない（日本語は %エンコードする）。
URL_RE = re.compile(r"^https?://[\x21-\x7e]+$")
URL_FORBIDDEN = set("\"'<>`\\")
# 改行・タブ以外の制御文字（表示の乱れや偽装に使われうる）
CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]")
ID_RE = re.compile(r"^opp-\d{3,}$")


def check_date(value, label, errors):
    if value is None:
        return
    if not isinstance(value, str) or not DATE_RE.match(value):
        errors.append(f"{label}: 日付形式が YYYY-MM-DD ではありません: {value!r}")
        return
    try:
        date.fromisoformat(value)
    except ValueError:
        errors.append(f"{label}: 存在しない日付です: {value}")


def validate(doc):
    errors = []
    if not isinstance(doc, dict):
        return ["トップレベルがオブジェクトではありません"]
    if doc.get("schemaVersion") != 1:
        errors.append(f"schemaVersion が 1 ではありません: {doc.get('schemaVersion')!r}")
    check_date(doc.get("updatedAt"), "updatedAt", errors)
    items = doc.get("items")
    if not isinstance(items, list) or not items:
        errors.append("items が空でない配列ではありません")
        return errors
    seen_ids, seen_names = {}, {}
    for i, it in enumerate(items):
        label = f"items[{i}] {it.get('name', '?') if isinstance(it, dict) else '?'}"
        if not isinstance(it, dict):
            errors.append(f"{label}: オブジェクトではありません")
            continue
        for key in REQUIRED:
            if key not in it:
                errors.append(f"{label}: 必須項目 {key} がありません")
        for key in it:
            if key not in REQUIRED:
                errors.append(f"{label}: 未知の項目 {key} があります")
        if not ID_RE.match(str(it.get("id", ""))):
            errors.append(f"{label}: id 形式が不正です: {it.get('id')!r}")
        item_id, name = str(it.get("id")), str(it.get("name"))
        if item_id in seen_ids:
            errors.append(f"{label}: id が重複しています: {item_id}")
        seen_ids[item_id] = i
        if name in seen_names:
            errors.append(f"{label}: 名称が重複しています")
        seen_names[name] = i
        if it.get("category") not in CATEGORIES:
            errors.append(f"{label}: category が不正です: {it.get('category')!r}")
        if it.get("region") not in REGIONS:
            errors.append(f"{label}: region が不正です: {it.get('region')!r}")
        for key in ("fields", "formats"):
            v = it.get(key)
            if not isinstance(v, list) or not v or not all(isinstance(x, str) and x for x in v):
                errors.append(f"{label}: {key} は空でない文字列配列にしてください")
        for key in ("name", "organizer", "target", "eventText", "place",
                    "mode", "deadlineText", "awards", "fee", "scaleText"):
            if not isinstance(it.get(key), str) or not it.get(key):
                errors.append(f"{label}: {key} は空でない文字列にしてください")
        if not isinstance(it.get("note"), str):
            errors.append(f"{label}: note は文字列にしてください")
        check_date(it.get("eventDate"), f"{label} eventDate", errors)
        check_date(it.get("deadlineDate"), f"{label} deadlineDate", errors)
        if not isinstance(it.get("hasAward"), bool):
            errors.append(f"{label}: hasAward は真偽値にしてください")
        if it.get("bigAward") is not None and not isinstance(it.get("bigAward"), str):
            errors.append(f"{label}: bigAward は文字列か null にしてください")
        if it.get("isFree") is not None and not isinstance(it.get("isFree"), bool):
            errors.append(f"{label}: isFree は真偽値か null にしてください")
        if it.get("bigAward") and it.get("hasAward") is False:
            errors.append(f"{label}: bigAward があるのに hasAward が false です")
        rank = it.get("scaleRank")
        if not isinstance(rank, int) or isinstance(rank, bool) or not 1 <= rank <= 5:
            errors.append(f"{label}: scaleRank は 1〜5 の整数にしてください")
        url = it.get("url", "")
        parsed = urlparse(url) if isinstance(url, str) else None
        if (not parsed or parsed.scheme not in ("http", "https")
                or not parsed.netloc or not URL_RE.match(url)
                or URL_FORBIDDEN & set(url)):
            errors.append(f"{label}: url 形式が不正です（http(s) の URL で、"
                          f"空白・引用符・山括弧などは %エンコードが必要）: {url!r}")
        elif "@" in parsed.netloc:
            errors.append(f"{label}: url に利用者情報（@）を含めないでください: {url!r}")
        for key, value in it.items():
            texts = value if isinstance(value, list) else [value]
            if any(isinstance(t, str) and CONTROL_RE.search(t) for t in texts):
                errors.append(f"{label}: {key} に制御文字・不可視の方向制御文字が含まれています")
    return errors


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DATA
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"読み込み失敗: {e}")
        return 1
    errors = validate(doc)
    if errors:
        print(f"検証エラー {len(errors)} 件:")
        for e in errors:
            print(" -", e)
        return 1
    print(f"OK: {len(doc['items'])} 件（updatedAt={doc['updatedAt']}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
