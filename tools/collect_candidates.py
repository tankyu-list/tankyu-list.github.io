#!/usr/bin/env python3
"""新規発表機会の候補収集（Python標準ライブラリのみ、生成AI不使用）。

config/discovery-queries.json の検索クエリを、APIキー不要のニュースRSS
（Google News / Bing News）へ投げ、候補記事（タイトル・URL・公開日・媒体）
を集める。既存リスト（data/opportunities.json）の名称（またはその固有部分）
がタイトルに含まれるもの、既出URL・既出タイトル（state/discovery-state.json）は除外し、
新規分だけを reports/candidates.{json,md} に出す。

ここでやるのは候補収集という決定的処理だけ。「本当に高校生が発表できる
機会か」「公式URLはどこか」という採否判断は docs/discovery-ai.md の手順で
人間または任意の生成AIが行う。

state には確認時刻を入れない。既出キーの集合だけを保持するので、
新規候補がない月は state に差分が出ず、コミットも起きない。
逐次実行し、取得失敗は記録して全体は止めない。

使い方:
  python3 tools/collect_candidates.py

終了コード: 0=正常（候補の有無は問わない）, 1=致命的エラー。
新規候補数は reports/candidates.json の "candidates" の長さで判定する。
"""
import hashlib
import json
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

from issue_body import fit, inline, link_url

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "discovery-queries.json"
DATA = ROOT / "data" / "opportunities.json"
STATE = ROOT / "state" / "discovery-state.json"
REPORT_JSON = ROOT / "reports" / "candidates.json"
REPORT_MD = ROOT / "reports" / "candidates.md"
ISSUE_MD = ROOT / "reports" / "candidates-issue.md"

USER_AGENT = ("tankyu-presentation-list discovery/1.0 "
              "(monthly candidate collection; contact via repository issues)")
TIMEOUT = 20
INTERVAL = 0.5

SUBJECT_WORDS = ("高校生", "中高生", "中学生", "探究", "ジュニア")
ACTION_WORDS = ("発表", "ポスター", "コンテスト", "募集", "セッション",
                "大会", "学会", "エントリー", "応募")


def normalize(text):
    return re.sub(r"[\s　・／/｜|：:、。,.\-—–_()（）\[\]「」『』\"']", "", text or "")


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
        return res.read(2_000_000)


def feed_url(source, query, recent_days):
    if source == "google":
        q = f"{query} when:{recent_days}d" if recent_days else query
        return ("https://news.google.com/rss/search?q="
                + urllib.parse.quote(q) + "&hl=ja&gl=JP&ceid=JP:ja")
    if source == "bing":
        return ("https://www.bing.com/news/search?q="
                + urllib.parse.quote(query) + "&format=rss&setlang=ja")
    raise ValueError(source)


def canonical_url(url):
    """Bing のクリック計測URL（毎回 tid 等が変わる）から元記事のURLを取り出す。"""
    parsed = urllib.parse.urlparse(url)
    if parsed.netloc.endswith("bing.com") and parsed.path.endswith("/apiclick.aspx"):
        target = urllib.parse.parse_qs(parsed.query).get("url")
        if target and target[0].startswith(("http://", "https://")):
            return target[0]
    return url


def parse_feed(body):
    """RSS item から候補記事のリストを作る。"""
    root = ET.fromstring(body)
    out = []
    for item in root.iter("item"):
        def text(tag):
            # 名前空間付きの要素（Bing の News:Source 等）も局所名で探す
            for el in item:
                if el.tag.rsplit("}", 1)[-1].lower() == tag.lower():
                    return (el.text or "").strip()
            return ""
        title, link = text("title"), canonical_url(text("link"))
        if not title or not link:
            continue
        source = text("source")
        raw_title = title
        # Google News のタイトルは「記事名 - 媒体名」。媒体名は source にあり、
        # 付いたままだと Bing の同じ記事と重複を除けないので外す。
        if source and title.endswith(" - " + source):
            title = title[: -len(" - " + source)].strip()
        published = ""
        raw_date = text("pubDate")
        if raw_date:
            try:
                published = parsedate_to_datetime(raw_date).date().isoformat()
            except (TypeError, ValueError):
                published = raw_date
        out.append({"title": title, "rawTitle": raw_title, "url": link,
                    "published": published, "source": source})
    return out


# 名称の一部として頻出し、それだけでは特定の機会を指さない語。
# これらだけでできた断片（「高校生ポスター発表」「ジュニアセッション」等）を
# 既知トークンにすると、関係する新規記事まで除外してしまう。
GENERIC_WORDS = sorted((
    "小中高生", "中高生", "高校生", "高専生", "中学生", "小学生", "学生",
    "中学", "高校", "ジュニア", "Jr", "ポスター", "発表", "研究",
    "セッション", "コンテスト", "コンクール", "部門", "大会", "全国",
    "フォーラム", "シンポジウム", "国際", "合同", "SDGs", "探究",
    "アワード", "AWARDS", "Awards", "ための", "および", "による",
), key=len, reverse=True)
GENERIC_CHARS = set("小中高生のと会賞")


def is_distinctive(part):
    """断片が特定の機会を指すだけの固有の語を含むか。"""
    if re.fullmatch(r"[A-Za-z0-9.\-]+", part):
        return False  # Japan / World / Change など英単語1語は汎用的すぎる
    rest = part
    for word in GENERIC_WORDS:
        rest = rest.replace(word, "")
    rest = re.sub(r"\d", "", rest)
    rest = "".join(c for c in rest if c not in GENERIC_CHARS)
    return len(rest) >= 2


def known_tokens(items):
    """既存名称から、タイトル照合用の語を取り出す。

    名称全体に加え、空白で区切った断片のうち固有の語を含むもの
    （「日本生態学会」「サイエンスキャッスル」等）を使う。
    主催名は「文部科学省」「実行委員会」のように汎用的なものが多いため使わない。
    """
    tokens = set()
    for item in items:
        # 開催年（2026 等）は回ごとに変わるので照合から外す
        name = re.sub(r"20\d{2}", "", item.get("name", ""))
        full = normalize(name)
        if full:
            tokens.add(full)
        for part in re.split(r"[\s　]+", name):
            part = normalize(part)
            if len(part) >= 4 and is_distinctive(part):
                tokens.add(part)
    return tokens


def is_known(title, tokens):
    norm = normalize(title)
    return any(tok in norm for tok in tokens)


def relevant(title):
    return (any(w in title for w in SUBJECT_WORDS)
            and any(w in title for w in ACTION_WORDS))


def title_key(title):
    return hashlib.sha256(normalize(title).encode("utf-8")).hexdigest()[:16]


def url_key(url):
    """既出URLは長いので、ハッシュで記録して state の肥大化を抑える。"""
    return "u:" + hashlib.sha256(canonical_url(url).encode("utf-8")).hexdigest()[:16]


def load_seen(state):
    """既出キーを読み込む。旧形式（URLをそのまま記録）はハッシュに変換する。"""
    seen = set()
    for key in state.get("seen", []):
        seen.add(url_key(key) if key.startswith(("http://", "https://")) else key)
    return seen


def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    data = json.loads(DATA.read_text(encoding="utf-8"))
    tokens = known_tokens(data["items"])
    state = {"seen": []}
    if STATE.exists():
        state = json.loads(STATE.read_text(encoding="utf-8"))
    seen = load_seen(state)

    recent_days = config.get("recentDays", 60)
    max_per_query = config.get("maxPerQuery", 20)
    sources = config.get("sources", ["google", "bing"])

    collected = {}
    stats = {"fetched": 0, "knownExcluded": 0, "irrelevantExcluded": 0,
             "oldExcluded": 0, "alreadySeen": 0}
    cutoff = (date.today() - timedelta(days=recent_days)).isoformat()
    errors = []

    for query in config["queries"]:
        for source in sources:
            try:
                body = fetch(feed_url(source, query, recent_days))
                entries = parse_feed(body)[:max_per_query]
            except Exception as e:
                errors.append({"query": query, "source": source,
                               "error": f"{type(e).__name__}: {e}"})
                continue
            finally:
                time.sleep(INTERVAL)
            for entry in entries:
                stats["fetched"] += 1
                if entry["published"] and entry["published"] < cutoff:
                    stats["oldExcluded"] += 1
                    continue
                if not relevant(entry["title"]):
                    stats["irrelevantExcluded"] += 1
                    continue
                if is_known(entry["title"], tokens):
                    stats["knownExcluded"] += 1
                    continue
                key = title_key(entry["title"])
                # rawTitle は旧形式（媒体名付きのタイトル）で記録した分との照合用
                if ({key, title_key(entry["rawTitle"]), url_key(entry["url"])}
                        & seen):
                    stats["alreadySeen"] += 1
                    continue
                if key not in collected:
                    collected[key] = dict(entry, query=query, feed=source)

    candidates = sorted(collected.values(),
                          key=lambda c: (c["published"], c["title"]),
                          reverse=True)

    for key, cand in collected.items():
        seen.add(key)
        seen.add(url_key(cand["url"]))
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"seen": sorted(seen)},
                                 ensure_ascii=False, indent=1) + "\n",
                     encoding="utf-8")

    REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
    REPORT_JSON.write_text(json.dumps(
        {"candidates": candidates, "errors": errors, "stats": stats},
        ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    head = "\n".join([f"# 新規発表機会の候補（{len(candidates)}件）", "",
                      "RSS検索で拾った候補です。採否判断と公式URLの特定は",
                      "`docs/discovery-ai.md` の手順で行ってください。", ""])
    blocks = []
    for c in candidates:
        # 見出しや媒体名は外部の文字列なので、必ず無害化してから埋め込む
        meta = " / ".join(inline(x) for x in (c["published"], c["source"],
                                               f"クエリ: {c['query']}") if x)
        url = link_url(c["url"])
        head_line = (f"- [{inline(c['title'])}]({url})" if url
                     else f"- {inline(c['title'])}（URL が不正なためリンクなし）")
        blocks.append(f"{head_line}\n  - {meta}")
    for i, e in enumerate(errors):
        line = f"- {inline(e['source'])}「{inline(e['query'])}」: {inline(e['error'])}"
        blocks.append(("\n## 取得失敗\n\n" if i == 0 else "") + line)
    REPORT_MD.write_text("\n".join([head, *blocks]) + "\n", encoding="utf-8")
    ISSUE_MD.write_text(fit(head, blocks), encoding="utf-8")

    print(f"取得 {stats['fetched']}件 / 既知除外 {stats['knownExcluded']}件 / "
          f"無関係除外 {stats['irrelevantExcluded']}件 / "
          f"古い記事除外 {stats['oldExcluded']}件 / "
          f"既出 {stats['alreadySeen']}件 / 新規候補 {len(candidates)}件 / "
          f"失敗 {len(errors)}件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
