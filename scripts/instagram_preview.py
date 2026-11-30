#!/usr/bin/env python3
"""翌日の投稿予定を GitHub の Issue に書き出して、確認をお願いする"""
import os, sys, urllib.parse
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import instagram_post as ig
import github_issue as gh


def main():
    repo = os.environ["GITHUB_REPOSITORY"]
    base = os.environ.get("IMAGE_BASE_URL", "").rstrip("/")
    target = os.environ.get("TARGET_DATE") or (datetime.now(ig.JST) + timedelta(days=1)).strftime("%Y-%m-%d")
    posts = [p for p in ig.load_posts() if p["when"].strftime("%Y-%m-%d") == target]
    if not posts:
        print(f"{target} の投稿予定はありません")
        return 0
    if gh.find_issue(repo, target):
        print("確認ページはすでにあります")
        return 0
    lines = [f"## {target} に投稿する予定（{len(posts)}件）", ""]
    for p in sorted(posts, key=lambda x: x["when"]):
        lines.append(f"### {p['when']:%H:%M}　{p['kind']}（{p['key'].split()[-1]}）")
        ng = ig.problems(p)
        if ng:
            lines.append("⚠️ **このままでは投稿されません：** " + " / ".join(ng))
        lines.append(f"![{p['image']}]({base}/{urllib.parse.quote(p['image'])})")
        if p["kind"] == "フィード":
            lines += ["", "**投稿文**", "", "> " + p["caption"].replace("\n", "\n> ")]
        lines.append("")
    lines += ["---",
              "✅ **問題なければ、コメントに「OK」と書いてください。** OKがあれば予定どおり投稿します。",
              "🛑 **やめたい場合は「NG」**と書いてください。この日は1件も投稿しません。",
              "返事がない場合も、この日は投稿しません。"]
    it = gh.create_issue(repo, target, "\n".join(lines))
    print("確認ページを作りました：", it.get("html_url"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
