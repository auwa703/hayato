# インスタ自動投稿（隼人）

## しくみ
- `instagram/posts.csv` … 投稿リスト（日付・時間・店舗・画像ファイル名・投稿文・ハッシュタグ）
- `instagram/images/` … 投稿する写真（JPEG）。ファイル名は posts.csv の「画像ファイル名」と同じにする
- `instagram/posted.json` … 投稿済みの記録（自動で更新。手で触らない）
- `.github/workflows/instagram-post.yml` … 日本時間 9:00〜18:30 に30分ごとに起動
- `scripts/instagram_post.py` … 投稿プログラム

## 安全装置
- 投稿文に【　】が残っていたら投稿しない
- 画像がなければ投稿しない
- 予定時刻を3時間以上過ぎたものは投稿しない（古い内容を出さない）
- 一度投稿したものは二度と投稿しない
- 失敗するとGitHubからメールが届く

## 手動で動かす
GitHub の「Actions」→「インスタ自動投稿」→「Run workflow」
- check … トークンが使えるか確認（投稿しない）
- dry … 投稿予定と問題点の一覧（投稿しない）
- run … 本番

## トークン
GitHub の Settings → Secrets and variables → Actions に `IG_ACCESS_TOKEN` として保管。
コードやチャットには絶対に書かない。
