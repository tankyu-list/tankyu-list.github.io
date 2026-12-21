# 高校生の探究発表機会一覧

学会の高校生部門、探究活動の交流会、入会費不要で高校生も発表できる学会、
コンテストを、分野を絞らず集めた一覧です。開催日・開催地・申込締切・
発表形態・受賞制度・費用・規模で絞り込み・並び替えできます。

- 公開ページ: <https://tankyu-list.github.io/>
- リポジトリ: <https://github.com/tankyu-list/tankyu-list.github.io>
  （Organization `tankyu-list` が所有）

このリポジトリが**正本**です。公開ページ（GitHub Pages）も、Muse の
Space のような外部の表示先も、ここにある `data/opportunities.json` を
読んで表示するだけです。特定のサービスに依存しないため、表示先を
乗り換えても、リポジトリ単体で運用を継続できます。

## アーキテクチャ

```text
公式サイト（各学会・主催者）
   │  月1回、RSS/Atom または本文ハッシュで変更検知（生成AI不使用）
   ▼
tools/check_updates.py ──► reports/changes.md ──► GitHub Issue
   │                                                    │
   │                              人間 または 任意の生成AI が内容を確認
   │                                                    ▼
   │                                              パッチJSON
   │                                                    │
   ▼                                                    ▼
state/monitor-state.json              tools/apply_patch.py（検証して適用）
                                                        │
                                                        ▼
                                          data/opportunities.json（正本）
                                                        │
                          ┌─────────────────────────────┼──────────────────┐
                          ▼                             ▼                  ▼
                    GitHub Pages                 Muse Space 等      他の表示先
                    （index.html が              （公開JSONを          （JSONを読むだけ）
                      JSONをfetch）               読んで表示）
```

モジュールの分離:

| 部品 | 役割 | 依存 |
| --- | --- | --- |
| `data/opportunities.json` | 正本データ | なし（素のJSON） |
| `schema/opportunities.schema.json` | データ形式の定義 | JSON Schema |
| `index.html` + `assets/` | 静的サイト（表・フィルター・ソート） | フレームワークなし |
| `tools/check_updates.py` | RSS/ハッシュによる変更検知 | Python標準ライブラリのみ |
| `tools/validate_data.py` | データ検証 | Python標準ライブラリのみ |
| `tools/apply_patch.py` | 修正パッチの検証・適用 | Python標準ライブラリのみ |
| `docs/ai-review.md` | 変更確認の手順と生成AI用プロンプト雛形 | 特定サービス非依存 |
| `config/discovery-queries.json` | 新規候補を探す検索クエリ集 | なし（素のJSON） |
| `tools/collect_candidates.py` | RSS検索による新規候補の収集 | Python標準ライブラリのみ |
| `tools/issue_body.py` | Issue 本文を GitHub の長さ制限内に収める | Python標準ライブラリのみ |
| `docs/security.md` | 安全のための仕組み（うっかり防止）と管理者が覚えておくこと | 特定サービス非依存 |
| `AGENTS.md` / `CLAUDE.md` | AI アシスタント向けのルール | 特定サービス非依存 |
| `.github/workflows/close-outside-prs.yml` | 外部からのプルリクエストを自動で閉じる | GitHub Actions |
| `docs/feedback-form.md` | 情報提供フォームの仕様と、外部から届いた情報の安全な扱い方 | 特定サービス非依存 |
| `.github/ISSUE_TEMPLATE/` | GitHub 利用者向けの情報提供テンプレート | GitHub |
| `.github/workflows/validate.yml` | push のたびのデータ検証 | GitHub Actions |
| `docs/discovery-ai.md` | 候補の採否判断の手順と生成AI用プロンプト雛形 | 特定サービス非依存 |
| `.github/workflows/check-updates.yml` | 月1回の変更チェックとIssue作成 | GitHub Actions |
| `.github/workflows/discovery.yml` | 月1回の候補収集とIssue作成 | GitHub Actions |

生成AIを使う処理は「変更レポートを読んでパッチJSONを作る」部分と
「新規候補の採否を判断して追加用JSONを作る」部分だけに分離されています。
使わなくても人間がパッチを書けば同じ運用ができます。

## セットアップ

現在の構成は、Organization `tankyu-list` の `tankyu-list.github.io`
リポジトリを GitHub Pages で公開するものです。リポジトリ名が
`<Organization名>.github.io` なので、公開URLはパスなしの
`https://tankyu-list.github.io/` になります。個人のアカウント名に
依存しないため、担当者が替わっても、Organization のメンバーを入れ替える
だけで URL を変えずに引き継げます。

同じ構成を作り直す（別の Organization へ移す等）ときの手順:

1. Organization を作り（Free プラン）、Settings → Actions → General の
   Workflow permissions を「Read and write permissions」にする。
   Organization 側が読み取り専用だと、リポジトリ側で書き込みを許可できない
2. その Organization に `<Organization名>.github.io` という名前の
   Public リポジトリを空で作る（README 等は追加しない。ハッシュ方式は
   SHA-1 のまま）。別名のリポジトリにすると、公開URLは
   `https://<Organization名>.github.io/<リポジトリ名>/` になる
3. この一式を push する
4. リポジトリの Settings → Pages で、Source が「Deploy from a branch」、
   Branch が `main` / `(root)` になっているか確認する
   （`*.github.io` という名前のリポジトリでは自動で有効になる）
5. リポジトリの Settings → Actions → General で、Workflow permissions が
   「Read and write permissions」になっているか確認する
   （state のコミットと Issue 作成に必要）
6. Actions タブで2つのワークフローを「Run workflow」で手動実行し、
   動作を確認する。`state/` が同梱されていない場合は、ローカルで
   `python3 tools/check_updates.py --init` を実行してコミットしておくと、
   初回の実行で全件が「新規」扱いになるのを避けられる

コミットに個人のメールアドレスを残したくない場合は、このリポジトリだけに
GitHub の noreply アドレスを設定してからコミットする:

```sh
git config user.email "<ID>+<ユーザー名>@users.noreply.github.com"
```

以後、毎月1日朝JSTに次の2つが走ります。

- 06:00 変更チェック: 既存項目の公式ページに変更、または新規の取得失敗が
  あれば Issue が作られます。何も変わらない月は state にも差分が出ない
  ため、コミットも Pages の再公開も起きません。同じ取得失敗（bot 遮断の
  403 など）が続く間は、毎月 Issue は作られません
- 06:30 新規候補収集: RSS検索で新しい発表機会の候補を探し、新規分が
  あれば Issue が作られます

届いた Issue の片付け方は「月1回の運用」を参照してください。

2026-12-21 の確認で自動検知できていないのは次の2件です。
取得できるようになれば、その回の内容を基準として記録し（「変更」とは
報告しません）、翌月から自動的に検知対象へ入ります。

- ジュニア農芸化学会: 403（bot 遮断とみられる）。時々の手動確認に残す
- 日本森林学会: 募集案内 PDF が監視スクリプトからは 404。
  PDF 自体は公式サイトに存在し、ブラウザでは開けるため、
  リンクはそのままにし、監視だけ手動確認に残す

（初回の 2026-12-19 に失敗していた電子情報通信学会・日本土壌肥料学会・
日本陸水学会は、2026-12-21 の実行で取得できるようになった）

## 月1回の運用

毎月の作業は、届いた Issue と情報提供フォームの通知を、Claude Code などの
AI アシスタントと一緒に片付けるだけです。目安は月15〜30分です。

### 1日の朝（自動）

- 公式ページに変更があれば「公式ページ変更検知」、新しい候補があれば
  「新規発表機会の候補」の Issue が作られる（何もなければ作られない）
- GitHub の通知メールで Issue ができたことがわかる

### 管理者の作業（都合のよい日に）

1. このリポジトリで Claude Code を起動し、
   「Issue #○ を確認して、更新する価値があれば更新して」と頼む
2. AI が公式サイトを調べ、反映する内容をまとめてパッチを検証する。
   AI は `AGENTS.md` のルール（Issue の URL を開かない、名称で検索して
   公式サイトで確認する等）に従う
3. 結果の要約を見て判断する
   - 「更新して」と頼んだ場合: AI が commit・push し、Issue を閉じる
   - 先に確認したい場合: 「下書きまで作って」と頼むと、適用の前に止まる
4. 必要なら公開ページで反映を確かめる

AI を使わない場合は、変更は `docs/ai-review.md`、候補は
`docs/discovery-ai.md` の手順で、パッチJSONを作って
`tools/apply_patch.py` で適用し、push する。

### 情報提供フォームの報告が届いていたら

- 通知メールが来ていたら、フォームの回答画面で中身を**自分で読む**
- AI には報告の文章を貼らず、「○○学会の締切が変わったという報告が
  あった。確認して」のように**名称と要点だけ**を伝える
  （理由は `docs/security.md`）
- あとは Issue と同じ流れ

### 管理者に残る判断

- 一覧に載せる範囲かどうか（公募でない発表会、単発の企画など境界のもの）
- 公式ページで確認しきれない情報を「未確認」のまま載せるか
- 締切が近いものを急いで反映するか

### 月によって増える作業

- Actions が失敗した: GitHub から失敗通知が届く。
  AI に「Actions の失敗を調べて」と頼む
- 誤検知: 変更検知はページ内の無関係な更新（お知らせ欄など）にも
  反応することがある。確認して変更がなければ Issue を閉じるだけでよい
- いたずら: Issue を閉じる・削除する、フォームの通知や受付を止める
  （`docs/security.md`）

年に一度の更新作業や、有効期限のある鍵はありません。作業できない月が
あっても Issue が開いたまま残るだけで、翌月にまとめて片付けて構いません。

## ローカルでの確認

```sh
python3 tools/validate_data.py        # データ検証
python3 -m http.server 8000           # http://localhost:8000/ で表示確認
python3 tools/check_updates.py        # 変更検知を手動実行
python3 tools/collect_candidates.py   # 新規候補収集を手動実行
```

## 新規発表機会の発見

既存項目の変更検知とは別に、新しく生まれた発表会・学会の高校生部門・
コンテストを探す仕組みがあります。

- `config/discovery-queries.json` の検索クエリ（10件）を、APIキー不要の
  ニュースRSS（Google News / Bing News）へ投げて候補記事を集めます
- 既存リストの名称（「日本生態学会」のような固有部分を含む）がタイトルに
  含まれるもの、60日より古い記事、
  既出の記事は除外され、新規分だけが Issue になります
- 採否判断（本当に高校生が発表できるか、公式URLはどこか）は
  `docs/discovery-ai.md` の手順で人間または任意の生成AIが行います。
  CI内では生成AIを使いません

限界: RSS検索で拾えるのはニュースやWeb記事になったものだけです。
学会サイトに静かに募集要項が載るだけの新設部門は拾えないことがあり、
網羅性は保証されません。候補には無関係な記事も混ざります。
拾い漏れに気づいたら、クエリの追加を検討してください。

## データについて

- `eventDate` / `deadlineDate` は確定している場合のみ `YYYY-MM-DD`、
  未公表なら `null`。表示用の `eventText` / `deadlineText` に
  「例年」「未確認」等の根拠を書く
- `region` は開催地から推定した地方。推定できないものは「未定」
- `scaleRank` は規模の目安（1=小規模 〜 5=全国規模・最大級）
- `bigAward` は文部科学大臣賞など特に大きな賞。表示では太字＋枠線で示す
- 申込前に、必ず公式ページで最新の募集要項を確認すること

## 情報提供（閲覧者からの報告）

公開ページに、閲覧している先生方が誤りや不足、新しい発表機会を
知らせるための案内があります。

- 情報提供フォーム（Google フォーム、アカウント不要・匿名）:
  回答があると作成者にメールで通知される
- GitHub の Issue テンプレート（GitHub 利用者向け）

届いた報告は月1回のレビューで、名称から主催者の公式サイトを探して確認し、
パッチで反映します。**報告に含まれる URL は開かない**などの安全上の
ルールと、フォームの作り直し方は `docs/feedback-form.md` を参照して
ください。リポジトリ全体の安全の仕組みは `docs/security.md` にまとめています。

## ライセンス

データとコードの利用条件は、リポジトリ所有者が定めるものとします。
各項目の情報の出典は公式ページ（各行のリンク先）です。
