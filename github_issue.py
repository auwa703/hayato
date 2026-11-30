"""GitHub の Issue（連絡ページ）を読み書きする小さな道具"""
import json, os, urllib.request, urllib.parse, urllib.error

API = "https://api.github.com"


def _req(method, path, data=None):
    token = os.environ.get("GITHUB_TOKEN", "")
    req = urllib.request.Request(API + path, method=method,
                                 data=json.dumps(data).encode() if data is not None else None)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode() or "null")


def title_for(date):
    return f"【確認】{date} の投稿予定"


def find_issue(repo, date):
    t = title_for(date)
    for page in (1, 2, 3):
        items = _req("GET", f"/repos/{repo}/issues?state=all&per_page=100&page={page}")
        for it in items:
            if it.get("title") == t and "pull_request" not in it:
                return it
        if len(items) < 100:
            break
    return None


def create_issue(repo, date, body):
    return _req("POST", f"/repos/{repo}/issues", {"title": title_for(date), "body": body})


def approval(repo, date):
    """'ok' / 'ng' / 'none' を返す（オーナーや共同編集者の返事だけ数える）"""
    it = find_issue(repo, date)
    if not it:
        return "none"
    comments = _req("GET", f"/repos/{repo}/issues/{it['number']}/comments?per_page=100")
    result = "none"
    for c in comments:  # 古い順。最後の返事を採用
        if c.get("author_association") not in ("OWNER", "MEMBER", "COLLABORATOR"):
            continue
        text = (c.get("body") or "").strip().upper().replace("ＯＫ", "OK").replace("ＮＧ", "NG")
        if text.startswith("NG"):
            result = "ng"
        elif text.startswith("OK"):
            result = "ok"
    return result
