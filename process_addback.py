#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""处理 GitHub 上的「加回请求」Issue：读取词 -> 调墨墨 API 加回 -> 关闭并留言。

由每日定时任务在生成文章后调用。凭据：
  - GitHub Token: /root/.gh_token_classic（读/写 Issue）
  - 墨墨 Token: 环境变量 MAIMEMO_TOKEN（~/.zshenv 自动加载）
"""
import os
import re
import json
import urllib.request
import urllib.error

REPO = "max-qjw/maimemo-daily-reading"
API = "https://api.github.com"
LABEL = "加回请求"
MAIMEMO_API = "https://open.maimemo.com/open/api/v1"


def gh(method, path, body=None):
    token = os.environ.get("GH_TOKEN_CLASSIC", "")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{API}{path}", data=data, method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "maimemo-addback",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def maimemo_add(words):
    """words: [{id, spelling}]"""
    token = os.environ.get("MAIMEMO_TOKEN", "")
    body = {"words": [{"id": w["id"]} for w in words if w.get("id")], "advance": False}
    if not body["words"]:
        return {"success": False, "msg": "无有效词ID"}
    req = urllib.request.Request(
        f"{MAIMEMO_API}/study/add_words", data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def parse_issue(body):
    """从 Issue 正文解析 -v- 开头的行：格式 ' spelling | voc_id'。"""
    words = []
    for line in (body or "").splitlines():
        line = line.strip()
        if not line.startswith("-v-"):
            continue
        payload = line[3:].strip()
        parts = [p.strip() for p in payload.split("|")]
        if len(parts) >= 2:
            words.append({"spelling": parts[0], "id": parts[1]})
    return words


def main():
    # 读所有开放的、标题含「加回请求」的 Issue
    issues = gh("GET", f"/repos/{REPO}/issues?state=open&per_page=100")
    targets = [i for i in issues if LABEL in i.get("title", "") or any(
        l.get("name") == LABEL for l in i.get("labels", []))]
    if not targets:
        print("没有待处理的加回请求")
        return

    print(f"找到 {len(targets)} 个加回请求")
    for issue in targets:
        words = parse_issue(issue.get("body", ""))
        if not words:
            print(f"  #{issue['number']} 无有效词，跳过")
            continue
        try:
            result = maimemo_add(words)
            added = (result.get("data") or {}).get("added_count", 0) if result.get("success") else 0
            if result.get("success"):
                msg = f"✅ 已处理加回请求：请求 {len(words)} 词，成功加入 {added} 个（已在计划中的不会重复）。"
                gh("POST", f"/repos/{REPO}/issues/{issue['number']}/comments", {"body": msg})
                gh("PATCH", f"/repos/{REPO}/issues/{issue['number']}", {"state": "closed"})
                print(f"  #{issue['number']} 完成：加入 {added} 词，已关闭")
            else:
                msg = f"❌ 加回失败：{result.get('msg') or result}"
                gh("POST", f"/repos/{REPO}/issues/{issue['number']}/comments", {"body": msg})
                print(f"  #{issue['number']} 失败：{msg[:60]}")
        except Exception as e:
            print(f"  #{issue['number']} 异常：{e}")


if __name__ == "__main__":
    main()
