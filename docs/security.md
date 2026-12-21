# 安全のための仕組み（うっかり防止）

このリポジトリは公開（Public）なので、誰でも Issue やプルリクエストを
送れます。管理者が注意深くなくても事故が起きにくいように、できるだけ
「仕組み」で守っています。

## 自動で守られていること（管理者は何もしなくてよい）

| 守っているもの | 仕組み | 場所 |
| --- | --- | --- |
| 公開ページでの不正なスクリプト実行 | Content-Security-Policy で自サイト以外・インラインのスクリプトを禁止。全項目をエスケープし、http(s) 以外の URL はリンクにしない | `index.html`, `assets/app.js` |
| 不正なデータの混入 | URL の危険な文字・制御文字・不可視文字を検証で拒否。push のたびに自動検証 | `tools/validate_data.py`, `.github/workflows/validate.yml` |
| 自動 Issue への細工 | ニュース見出しなど外部の文字列は、メンション（@）・リンク・画像・見えないコメント・URL の自動リンクを無効化してから Issue に書く | `tools/issue_body.py` |
| 外部プルリクエストの誤マージ | メンバー以外のプルリクエストは自動でコメントを付けて閉じ、フォームへ案内する | `.github/workflows/close-outside-prs.yml` |
| 外部プルリクエストでの Actions 悪用 | 外部の人のプルリクエストでワークフローを動かすには、毎回管理者の承認が必要 | リポジトリ設定（Actions → Fork pull request workflows） |
| 怪しいアクションの追加 | GitHub 公式（`actions/*`）以外のアクションは実行できない | リポジトリ設定（Actions → Actions permissions） |
| 履歴の消失 | main ブランチの削除と強制上書き（force push）を禁止 | リポジトリ設定（Rules → Rulesets） |
| パスワードやトークンの誤公開 | 秘密情報を含むコミットの push を GitHub が止める（Secret scanning の Push protection） | リポジトリ設定（Advanced Security） |
| 誰でも編集できる場所 | Wiki と Projects は無効化。Issue は情報提供テンプレート経由のみ（空白の Issue は不可） | リポジトリ設定、`.github/ISSUE_TEMPLATE/config.yml` |
| AI アシスタントの暴走 | Issue などの文章に従わない、URL を開かない、確認なしに push しない等のルールを AI 向けに明記 | `AGENTS.md`（`CLAUDE.md` から読み込み） |

## 管理者が覚えておくこと（3つだけ）

1. **Issue やフォームに書かれた URL は開かない。** 名称で検索して
   公式サイトを自分で開く
2. **Issue やフォームの文章を、そのまま生成AIに貼らない。** 自分で要約した
   名称と要点だけを渡す（Issue には画面に見えないコメントを書けるため）
3. **「承認してください」と出たワークフローは承認しない。** 外部の
   プルリクエストのワークフロー承認を求められても、承認せずに閉じてよい

困ったら、Issue を閉じる・削除する、相手をブロックする、
Settings → Moderation → Interaction limits で一時的に書き込みを止める、
で対処できます。

## 変更するときの注意（ワークフローや設定を触るとき）

- Issue・プルリクエスト・コメントの文章を `${{ }}` でコマンドに埋め込まない
- `pull_request_target` でプルリクエストのコードを checkout しない
- Actions の権限を緩める、ルールセットを外す、などの変更は、
  理由をこの文書に書いてから行う

Organization 全体の設定（`tankyu-list` の Settings）は、このリポジトリの
設定とは別です。Organization のメンバーを増やすときは、二要素認証を
必須にすることを検討してください。
