#!/usr/bin/env python3
"""公式ページの変更検知（Python標準ライブラリのみ、生成AI不使用）。

各項目のURLについて、優先順位は次のとおり。
  1. HTML内の RSS/Atom autodiscovery でフィードが見つかれば、
     最新エントリ群（タイトル・リンク・日時）のハッシュで検知する。
  2. フィードがなければ、ページ本文を正規化（script/style/タグ除去、
     空白圧縮）したハッシュで検知する。PDFはバイト列のハッシュ。
ETag / Last-Modified による条件付きリクエストで帯域を節約する。
state には確認時刻を入れない。内容が変わらない月は state に差分が出ず、
コミットも GitHub Pages の再公開も起きない。
逐次実行し、リクエスト間に短い間隔を空けて相手サイトに負荷をかけない。
取得失敗はエラーとして記録し、全体は止めない。

使い方:
  python3 tools/check_updates.py --init   # 初期状態 state/monitor-state.json を作成
  python3 tools/check_updates.py          # 変更検知し reports/changes.{json,md} を出力

終了コード: 0=正常（変更の有無は問わない）, 1=致命的エラー。
変更があったかどうかは reports/changes.json の "changes" の長さで判定する。
"""
import hashlib
import html
import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from issue_body import fit, inline

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "opportunities.json"
STATE = ROOT / "state" / "monitor-state.json"
REPORT_JSON = ROOT / "reports" / "changes.json"
REPORT_MD = ROOT / "reports" / "changes.md"
ISSUE_MD = ROOT / "reports" / "changes-issue.md"

USER_AGENT = ("tankyu-presentation-list monitor/1.0 "
              "(monthly change check; contact via repository issues)")
TIMEOUT = 15
INTERVAL = 0.3          # リクエスト間の秒数
MAX_BYTES = 2_000_000   # 読み込む上限


def fetch(url, etag=None, last_modified=None):
    """(status, headers, body) を返す。304 のとき body は None。"""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    if etag:
        req.add_header("If-None-Match", etag)
    if last_modified:
        req.add_header("If-Modified-Since", last_modified)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
            try:
                body = res.read(MAX_BYTES)
            except http.client.IncompleteRead as e:
                body = e.partial or b""   # 途中で切れても読めた分で判定する
            return res.status, res.headers, body
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return 304, e.headers, None
        raise


def decode(body, headers):
    ctype = headers.get_content_charset() if headers else None
    candidates = [ctype] if ctype and ctype.lower() != "none" else []
    candidates += ["utf-8", "shift_jis", "euc_jp"]
    best, best_bad = None, None
    for enc in candidates:
        try:
            text = body.decode(enc)
        except LookupError:
            continue  # x-sjis など Python が知らない文字コード名は飛ばす
        except UnicodeDecodeError:
            text = body.decode(enc, errors="replace")
        bad = text.count("\ufffd")
        if best_bad is None or bad < best_bad:
            best, best_bad = text, bad
        if bad == 0:
            break
    return best or ""


class FeedError(Exception):
    """以前は取得できていたフィードが取得・解析できない。"""


def discover_feed(text, base_url):
    for tag in re.findall(r"<link\b[^>]*>", text, flags=re.I):
        if not re.search(r'rel\s*=\s*["\'][^"\']*alternate', tag, flags=re.I):
            continue
        if not re.search(r'type\s*=\s*["\']application/(rss|atom)\+xml', tag, flags=re.I):
            continue
        m = re.search(r'href\s*=\s*["\']([^"\']+)', tag, flags=re.I)
        if m:
            return urllib.parse.urljoin(base_url, html.unescape(m.group(1)))
    return None


def feed_fingerprint(body):
    """RSS/Atom の最新エントリ群からハッシュと先頭タイトルを作る。"""
    root = ET.fromstring(body)
    entries = []
    for el in root.iter():
        local = el.tag.rsplit("}", 1)[-1]
        if local in ("item", "entry"):
            fields = {}
            for child in el:
                name = child.tag.rsplit("}", 1)[-1]
                if name == "link" and child.get("href"):
                    fields.setdefault("link", child.get("href"))
                elif name in ("title", "link", "pubDate", "published",
                              "updated", "guid", "id"):
                    fields.setdefault(name, (child.text or "").strip())
            entries.append(tuple(sorted(fields.items())))
    entries = entries[:20]
    digest = hashlib.sha256(repr(entries).encode("utf-8")).hexdigest()
    title = dict(entries[0]).get("title", "") if entries else ""
    return digest, title


def normalize_text(text):
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"<(script|style|noscript)\b.*?</\1>", " ", text,
                  flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def check_one(item, prev):
    """1件分の現在状態を返す。例外は呼び出し側で記録する。"""
    url = item["url"]
    status, headers, body = fetch(url, prev.get("etag"), prev.get("lastModified"))
    if status == 304:
        # 確認時刻は記録しない（変わらない週に差分を作らないため）
        return {k: v for k, v in prev.items()
                if k not in ("checkedAt", "lastError")}, False
    entry = {"url": url, "status": status,
             "etag": headers.get("ETag"), "lastModified": headers.get("Last-Modified")}
    ctype = (headers.get_content_type() if headers else "") or ""
    if "pdf" in ctype or url.lower().split("?")[0].endswith(".pdf"):
        entry["method"] = "pdf"
        entry["hash"] = hashlib.sha256(body).hexdigest()
        return entry, entry["hash"] != prev.get("hash")
    text = decode(body, headers)
    feed_url = prev.get("feedUrl") or discover_feed(text, url)
    if feed_url:
        try:
            _, _, feed_body = fetch(feed_url)
            digest, title = feed_fingerprint(feed_body)
            entry.update(method="rss", feedUrl=feed_url, hash=digest,
                         latestTitle=title)
            return entry, digest != prev.get("hash")
        except Exception as e:
            if prev.get("feedUrl"):
                # 前回までフィードで見ていたものは、本文ハッシュに黙って
                # 切り替えず取得失敗として記録する（方式が変わるとハッシュも
                # 変わり、誤って「変更」と報告してしまうため）。
                # main 側で feedUrl を外すので、次回は本文ハッシュで再出発する。
                raise FeedError(f"{feed_url}: {type(e).__name__}: {e}") from e
            # 初めて見つけたフィードが壊れていれば本文ハッシュに落とす
    entry["method"] = "hash"
    entry["hash"] = hashlib.sha256(
        normalize_text(text).encode("utf-8")).hexdigest()
    return entry, entry["hash"] != prev.get("hash")


def error_key(e):
    """取得失敗の種類だけを返す。同じ失敗が続く週に繰り返し通知しないため。"""
    if isinstance(e, urllib.error.HTTPError):
        return f"HTTP {e.code}"
    if isinstance(e, FeedError) and isinstance(e.__cause__, urllib.error.HTTPError):
        return f"FeedError HTTP {e.__cause__.code}"
    return type(e).__name__


def main(argv):
    init = "--init" in argv
    doc = json.loads(DATA.read_text(encoding="utf-8"))
    state = {}
    if STATE.exists() and not init:
        state = json.loads(STATE.read_text(encoding="utf-8")).get("items", {})
    new_state, changes, errors, new_errors = {}, [], [], []
    counts = {"rss": 0, "hash": 0, "pdf": 0, "error": 0}
    for item in doc["items"]:
        prev = state.get(item["id"], {})
        if prev.get("url") != item["url"]:
            # URL が変わった項目は、古いハッシュ・ETag と比べず新規扱いにする
            prev = {}
        try:
            entry, changed = check_one(item, prev)
            new_state[item["id"]] = entry
            counts[entry["method"]] += 1
            # 比較の基準があるときだけ「変更」とする。初回、取得失敗からの
            # 回復、検知方式の切り替え（本文ハッシュ⇔RSS 等）は基準の
            # 取り直しであって、ページの変更ではない。
            comparable = (prev.get("hash") is not None
                          and prev.get("method") == entry["method"])
            reported = changed and comparable
            mark = "変更" if reported else "  - "
            print(f"[{mark}] {item['id']} {entry['method']:4s} {item['name']}")
            if reported:
                changes.append({"id": item["id"], "name": item["name"],
                                "url": item["url"], "method": entry["method"],
                                "latestTitle": entry.get("latestTitle", "")})
        except Exception as e:
            counts["error"] += 1
            reason = f"{type(e).__name__}: {e}"
            errors.append({"id": item["id"], "name": item["name"],
                           "url": item["url"], "error": reason})
            # 失敗の種類が前回と違うときだけ「新規の失敗」として通知する。
            # 同じ失敗（403 の遮断など）が続く間は毎週 Issue を作らない。
            if prev.get("lastError") != error_key(e):
                new_errors.append(errors[-1])
            kept = {k: v for k, v in prev.items() if k != "checkedAt"}
            kept["lastError"] = error_key(e)
            kept["url"] = item["url"]
            if isinstance(e, FeedError):
                kept.pop("feedUrl", None)
            new_state[item["id"]] = kept
            print(f"[失敗] {item['id']} {item['name']}: {reason}")
        time.sleep(INTERVAL)

    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(
        {"items": new_state}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    print(f"内訳: RSS {counts['rss']} / 本文ハッシュ {counts['hash']} / "
          f"PDF {counts['pdf']} / 取得失敗 {counts['error']}（全 {len(doc['items'])} 件）")

    if init:
        print(f"初期状態を保存しました: {STATE.relative_to(ROOT)}")
        return 0
    REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
    REPORT_JSON.write_text(json.dumps(
        {"checkedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
         "changes": changes, "errors": errors, "newErrors": new_errors},
        ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    head = "\n".join(["# 公式ページ変更レポート", "",
                      f"変更 {len(changes)} 件／新規の取得失敗 {len(new_errors)} 件"
                      f"（取得失敗は合計 {len(errors)} 件）", ""])
    # フィードの題名やエラー文は外部の文字列なので、必ず無害化してから埋め込む
    blocks = [f"- [{c['id']}] {inline(c['name'])}（{c['method']}） {c['url']}"
              + (f" 最新: {inline(c['latestTitle'])}" if c["latestTitle"] else "")
              for c in changes]
    for i, e in enumerate(errors):
        line = f"- [{e['id']}] {inline(e['name'])}: {inline(e['error'])} {e['url']}"
        blocks.append(("\n## 取得失敗\n\n" if i == 0 else "") + line)
    REPORT_MD.write_text("\n".join([head, *blocks]) + "\n", encoding="utf-8")
    ISSUE_MD.write_text(fit(head, blocks), encoding="utf-8")
    print(f"変更 {len(changes)} 件を {REPORT_MD.relative_to(ROOT)} に出力しました")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
