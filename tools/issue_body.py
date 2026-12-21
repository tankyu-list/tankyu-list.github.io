"""GitHub Issue 本文の長さ制限に収める（Python標準ライブラリのみ）。

GitHub の Issue 本文は 65,536 文字までで、超えると `gh issue create` が
失敗する。失敗すると state がコミットされず、毎月同じ失敗を繰り返すため、
レポートとは別に、制限内に切り詰めた Issue 用の本文を作る。
ワークフローが末尾に実行ページへのリンクを足すので、余裕を残しておく。
"""

LIMIT = 60_000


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
