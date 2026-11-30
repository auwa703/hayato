#!/usr/bin/env python3
"""あうわ インスタ自動投稿スクリプト

instagram/posts.csv を読み、投稿時刻を過ぎた未投稿の投稿を Instagram に公開する。
投稿済みの記録は instagram/posted.json に残す（二重投稿防止）。

使い方:
  python scripts/instagram_post.py check   # トークンの確認だけ（投稿しない）
  python scripts/instagram_post.py dry     # 投稿予定の確認だけ（投稿しない）
  python scripts/instagram_post.py run     # 本番（投稿する）

必要な環境変数:
  IG_ACCESS_TOKEN  … GitHub Secrets に保管したトークン
  IG_USER_ID       … インスタのアカウント番号
  IMAGE_BASE_URL   … 画像を置いた場所のURL（末尾 / なし）
"""
import csv

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from datetime import datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))
API_VERSION = "v25.0"
HOSTS = ["graph.instagram.com", "graph.facebook.com"]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POSTS_CSV = os.path.join(ROOT, "instagram", "posts.csv")
POSTED_JSON = os.path.join(ROOT, "instagram", "posted.json")
IMAGES_DIR = os.path.join(ROOT, "instagram", "images")
# 投稿時刻からこの時間を過ぎたものは、古くなるので投稿しない
LATE_LIMIT = timedelta(hours=3)


class ApiError(Exception):
    pass


def api(host, method, path, params):
    url = f"https://{host}/{API_VERSION}/{path}"
    data = urllib.parse.urlencode(params).encode()
    if method == "GET":
        req = urllib.request.Request(url + "?" + data.decode(), method="GET")
    else:
        req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            return json.loads(res.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:
            msg = json.loads(body).get("error", {}).get("message", body)
        except ValueError:
            msg = body
        raise ApiError(f"HTTP {e.code}: {msg}") from None


def find_host(token, ig_id):
    """トークンが使える接続先を探す（トークンの種類で接続先が違うため）"""
    errors = []
    for host in HOSTS:
        try:
            info = api(host, "GET", ig_id, {"fields": "username", "access_token": token})
            return host, info.get("username", "?")
        except ApiError as e:
            errors.append(f"{host}: {e}")
    raise ApiError("トークンが使えませんでした\n" + "\n".join(errors))


def load_posts():
    with open(POSTS_CSV, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    posts = []
    for i, r in enumerate(rows, start=2):
        if not (r.get("日付") or "").strip():
            continue
        when = datetime.strptime(f"{r['日付'].strip()} {r['時間'].strip()}", "%Y-%m-%d %H:%M").replace(tzinfo=JST)
        caption = r["投稿文"].replace("\\n", "\n").strip()
        tags = (r.get("ハッシュタグ") or "").strip()
        if tags:
            caption += "\n\n" + tags
        kind = (r.get("種類") or "フィード").strip()
        posts.append({
            "行": i,
            "kind": kind,
            "key": f"{r['日付'].strip()} {r['時間'].strip()} {kind} {r['店舗'].strip()}",
            "when": when,
            "image": r["画像ファイル名"].strip(),
            "caption": caption,
        })
    return posts


def load_posted():
    if not os.path.exists(POSTED_JSON):
        return {}
    with open(POSTED_JSON, encoding="utf-8") as f:
        return json.load(f)


def save_posted(posted):
    with open(POSTED_JSON, "w", encoding="utf-8") as f:
        json.dump(posted, f, ensure_ascii=False, indent=2)
        f.write("\n")


def problems(post):
    """投稿してはいけない理由を返す（なければ空）"""
    out = []
    if post["kind"] not in ("フィード", "ストーリー"):
        out.append("種類は「フィード」か「ストーリー」にしてください")
    if post["kind"] == "フィード" and ("【" in post["caption"] or "】" in post["caption"]):
        out.append("投稿文に【　】の未記入部分が残っています")
    if not post["image"]:
        out.append("画像ファイル名が空です")
    elif not os.path.exists(os.path.join(IMAGES_DIR, post["image"])):
        out.append(f"画像 instagram/images/{post['image']} がありません")
    elif not post["image"].lower().endswith((".jpg", ".jpeg")):
        out.append("画像はJPEG（.jpg）にしてください")
    if len(post["caption"]) > 2200:
        out.append("投稿文が2200文字を超えています")
    return out


def publish(host, token, ig_id, image_url, caption, kind="フィード"):
    params = {"image_url": image_url, "access_token": token}
    if kind == "ストーリー":
        params["media_type"] = "STORIES"  # ストーリーには文章が表示されない
    else:
        params["caption"] = caption
    c = api(host, "POST", f"{ig_id}/media", params)
    cid = c["id"]
    for _ in range(30):  # 最大約5分待つ
        st = api(host, "GET", cid, {"fields": "status_code", "access_token": token})
        code = st.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise ApiError(f"画像の処理に失敗しました（{code}）")
        time.sleep(10)
    else:
        raise ApiError("画像の処理が時間内に終わりませんでした")
    res = api(host, "POST", f"{ig_id}/media_publish",
              {"creation_id": cid, "access_token": token})
    return res["id"]


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "dry"
    token = os.environ.get("IG_ACCESS_TOKEN", "")
    ig_id = os.environ.get("IG_USER_ID", "")
    base = os.environ.get("IMAGE_BASE_URL", "").rstrip("/")
    now = datetime.now(JST)
    print(f"現在時刻（日本）: {now:%Y-%m-%d %H:%M}　モード: {mode}")

    if mode in ("check", "run"):
        if not token or not ig_id:
            print("❌ IG_ACCESS_TOKEN または IG_USER_ID が設定されていません")
            return 1
        try:
            host, username = find_host(token, ig_id)
        except ApiError as e:
            print(f"❌ {e}")
            return 1
        print(f"✅ トークンOK：@{username} に投稿できます（接続先 {host}）")
        if mode == "check":
            return 0

    posts = load_posts()
    posted = load_posted()
    due = [p for p in posts if p["key"] not in posted and p["when"] <= now]
    failed = False

    if mode == "dry":
        print(f"\n投稿リスト {len(posts)} 件／投稿済み {len(posted)} 件")
        for p in posts:
            mark = "済" if p["key"] in posted else "  "
            ng = problems(p)
            print(f"[{mark}] {p['key']}  画像:{p['image'] or '-'}  {'⚠ ' + ' / '.join(ng) if ng else 'OK'}")
        return 0

    if not due:
        print("今の時間に投稿するものはありません")
        return 0

    need_ok = os.environ.get("REQUIRE_APPROVAL") == "1"
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    answers = {}
    for p in sorted(due, key=lambda x: x["when"]):
        if need_ok and now - p["when"] <= LATE_LIMIT:
            day = p["when"].strftime("%Y-%m-%d")
            if day not in answers:
                import github_issue as gh
                try:
                    answers[day] = gh.approval(repo, day)
                except Exception as e:
                    print(f"⚠ 確認ページを読めませんでした（{e}）。念のため投稿しません")
                    answers[day] = "error"
            ans = answers[day]
            if ans == "ng":
                print(f"🛑 {p['key']}：NGの返事があったので投稿しません")
                posted[p["key"]] = {"status": "rejected", "at": now.isoformat()}
                continue
            if ans != "ok":
                print(f"⏸ {p['key']}：まだOKの返事がないので待ちます")
                continue
        if now - p["when"] > LATE_LIMIT:
            print(f"⏭ {p['key']}：予定時刻を3時間以上過ぎたので投稿しません")
            posted[p["key"]] = {"status": "skipped_late", "at": now.isoformat()}
            continue
        ng = problems(p)
        if ng:
            print(f"❌ {p['key']}：投稿を中止しました → " + " / ".join(ng))
            failed = True
            continue
        url = f"{base}/{urllib.parse.quote(p['image'])}"
        try:
            media_id = publish(host, token, ig_id, url, p["caption"], p["kind"])
        except ApiError as e:
            print(f"❌ {p['key']}：投稿に失敗しました → {e}")
            failed = True
            continue
        print(f"✅ {p['key']}：投稿しました（ID {media_id}）")
        posted[p["key"]] = {"status": "posted", "media_id": media_id, "at": now.isoformat()}
        save_posted(posted)

    save_posted(posted)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
