#!/usr/bin/env python3
"""把当天文章同步到 Szu 仓库的 maimemo-articles/，供邮件脚本读取。

Token 从 /root/.gh_token_classic 读取（权限 600），不会写进仓库。
用法: python3 sync_to_szu.py [YYYY-MM-DD]
"""
import base64
import json
import os
import sys
import urllib.request
import urllib.error

TOKEN_FILE = "/root/.gh_token_classic"
REPO = "max-qjw/Szu"
API = f"https://api.github.com/repos/{REPO}/contents/"
LOCAL_ARTICLES = "/workspace/maimemo-daily-reading/articles"


def get_token():
    with open(TOKEN_FILE, encoding="utf-8") as f:
        for line in f:
            if line.startswith("export GH_TOKEN_CLASSIC="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("未在 Token 文件中找到 GH_TOKEN_CLASSIC")


def get_sha(token, path):
    req = urllib.request.Request(
        API + path,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "memo-sync"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r).get("sha")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def put(token, path, content, msg):
    body = {"message": msg, "content": base64.b64encode(content).decode()}
    sha = get_sha(token, path)
    if sha:
        body["sha"] = sha
    req = urllib.request.Request(
        API + path,
        data=json.dumps(body).encode(),
        method="PUT",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "memo-sync",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["commit"]["sha"][:8]


def main():
    token = get_token()
    date = sys.argv[1] if len(sys.argv) > 1 else None
    if not date:
        from datetime import datetime, timezone, timedelta
        date = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")

    local = f"{LOCAL_ARTICLES}/{date}.md"
    if not os.path.exists(local):
        print(f"错误: 找不到本地文章 {local}", file=sys.stderr)
        sys.exit(1)

    content = open(local, "rb").read()
    sha = put(token, f"maimemo-articles/{date}.md", content, f"maimemo reading {date}")
    print(f"已同步 {date}.md 到 {REPO}/maimemo-articles/ (commit {sha})")


if __name__ == "__main__":
    main()
