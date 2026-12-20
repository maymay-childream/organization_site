# CLAUDE.md

特定非営利活動法人「ちゃいるどりいむ MayMay」の公式サイトプロジェクト
CLAUDE.mdはミニマムに記載し、新たな章は作成しないこと

## 技術スタック

- **静的サイト**: HTML / CSS / JavaScript
- **ホスティング**：Cloudflare Workers

## ディレクトリ構成

```
public/                 配信されるファイル一式（Workers の静的アセット）
  index.html            トップページ
  users/                ご利用をお考えの方へ
  survey/               公表資料（アンケート結果など）
  blog/                 お知らせ・ブログ（記事は blog/<yyyymmdd-0x>/index.html、一覧データは blog/posts.json）
  recruit/              採用情報（エントリーフォーム含む。職種ページは recruit/<slug>/index.html）
  about/                法人概要・アクセス
  contact/              お問い合わせ
  privacy/              プライバシーポリシー
  assets/css/style.css  共通スタイル
  assets/js/main.js     共通スクリプト
  images/               画像
uploads/                ブログ用の写真を職員が一時的に置く場所（公開されない。記事作成後に削除）
src/index.js            Worker（Basic 認証 → 静的アセットを返す → 共通部分を差し込む）
src/partials/           共通部分の HTML（header.html＝ヘッダーとスマホメニュー、footer.html＝フッター・TOP ボタン）
wrangler.jsonc          Cloudflare Workers の設定
.claude/skills/design-system/  デザインシステムの Skill（色・文字・余白・角丸・影・動き・アイコンの指針）
.claude/skills/blog-post/       ブログ記事の投稿・修正・削除の Skill（scripts/new_post.py で追加・削除、scripts/preview_url.py で確認用ページの URL を作る）
.claude/skills/proofread/       文章校正の Skill（表記ルールの確認・修正は scripts/proofread.py、ルールは references/rules.md）
```

## コマンド

| コマンド | 説明 |
| --- | --- |
| `npx wrangler dev` | ローカルで確認 |
| `npx wrangler versions upload --preview-alias <エイリアス>` | プレビューに反映（本番は変わらない）。URL は `<エイリアス>-childream.<サブドメイン>.workers.dev` |
| `npx wrangler deploy` | 本番にデプロイ |
| `npx wrangler secret put BASIC_AUTH_USER` / `BASIC_AUTH_PASSWORD` | Basic 認証の ID・パスワードを Cloudflare に登録 |
| `npx wrangler tail` | 本番のログをリアルタイムで表示 |

## 機密情報の扱い

- パスワード、APIトークン、認証情報、`.dev.vars` の中身はコミットしない
