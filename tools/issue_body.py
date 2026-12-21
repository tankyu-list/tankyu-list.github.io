"""GitHub Issue 本文の長さ制限に収める（Python標準ライブラリのみ）。

GitHub の Issue 本文は 65,536 文字までで、超えると `gh issue create` が
失敗する。失敗すると state がコミットされず、毎月同じ失敗を繰り返すため、
レポートとは別に、制限内に切り詰めた Issue 用の本文を作る。
ワークフローが末尾に実行ページへのリンクを足すので、余裕を残しておく。
"""

import re
import urllib.parse

LIMIT = 60_000

# 制御文字と、文字の向きを変える・幅のない不可視文字
_INVISIBLE = re.compile(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]")
# Markdown として意味を持つ文字（リンク・画像・見出し・表・HTML・コメントなど）
_MARKDOWN = "\\`*_[](){}<>#|!~"


def inline(text, limit=300):
    """外部から来た文字列（ニュース見出し・フィードの題名・エラー文など）を、
    Issue 本文に安全に1行で埋め込める形にする。

    - 不可視文字を消し、改行を空白にして1行にする
    - @ を全角にして、無関係な GitHub ユーザーへのメンションを防ぐ
    - Markdown 記号をエスケープし、偽のリンク・画像・見えないコメント
      （<!-- -->）を作れないようにする
    - URL の自動リンクを止める（https:// → https：//、www. → www．）
    - 長すぎる文字列は切り詰める
    """
    text = _INVISIBLE.sub("", str(text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    text = text.replace("&", "&amp;")
    for ch in _MARKDOWN:
        text = text.replace(ch, "\\" + ch)
    text = text.replace("@", "＠").replace("://", "：//")
    text = re.sub(r"(?i)www\.", "www．", text)
    if len(text) > limit:
        text = text[:limit] + "…"
    return text


def link_url(url):
    """Markdown のリンク先に使える http(s) の URL だけを返す（不正なら None）。

    括弧や空白などリンクを壊す文字は %エンコードする。
    """
    url = _INVISIBLE.sub("", str(url or "")).strip()
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not parsed.netloc or "@" in parsed.netloc:
        return None
    return urllib.parse.quote(url, safe=":/?#&=%+,;-._~!$*'")


def fit(head, blocks, limit=LIMIT):
    """head（文字列）の後に blocks（各項目の文字列）を入るだけ並べる。

    入りきらなかった項目は数だけを書き、全文レポートを参照するよう促す。
    """
    out = [head]
    used = len(head)
    reserve = 300  # 省略の注記の分
    for i, block in enumerate(blocks):
        if used + len(block) + 1 > limit - reserve:
            rest = len(blocks) - i
            out.append(f"\n**本文の長さ制限のため、残り {rest} 項目を省略しました。**"
                       "全文はこの Issue を作った Actions 実行ページの Artifacts"
                       "（reports）にあります。")
            break
        out.append(block)
        used += len(block) + 1
    return "\n".join(out) + "\n"
