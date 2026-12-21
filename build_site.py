#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 articles/*.md 渲染成一个自包含的 index.html（GitHub Pages 站点）。

每天定时任务在生成文章后调用本脚本，重新生成首页，推送到仓库后
GitHub Pages 自动更新。打开 index.html 即可看到所有文章，最新在最上。
"""
import os
import re
import json
import glob
from datetime import datetime

import markdown

ROOT = os.path.dirname(os.path.abspath(__file__))
ARTICLES_DIR = os.path.join(ROOT, "articles")
WORDS_DIR = os.path.join(ROOT, "words")
OUTPUT = os.path.join(ROOT, "index.html")

MD_EXTS = ["tables", "fenced_code", "sane_lists"]


def render_details(text: str) -> str:
    """让 <details> 内的 Markdown 也被渲染（答案与解析区）。"""
    def _inner(m):
        inner = m.group(1)
        sm = re.match(r"\s*<summary>(.*?)</summary>(.*)", inner, re.S)
        if not sm:
            return m.group(0)
        summary, rest = sm.group(1), sm.group(2)
        rest_html = markdown.markdown(rest, extensions=MD_EXTS)
        return f'<details><summary>{summary}</summary>{rest_html}</details>'
    return re.sub(r"<details>(.*?)</details>", _inner, text, flags=re.S)


def to_html(md_text: str) -> str:
    # 去掉原标题行 "# Daily Reading · YYYY-MM-DD"（页面已用日期导航）
    md_text = re.sub(r"^#\s*Daily Reading.*\n", "", md_text, count=1)
    md_text = render_details(md_text)
    html = markdown.markdown(md_text, extensions=MD_EXTS)
    # 加粗的今日词高亮：给 strong 加 class，便于 CSS 着色
    html = html.replace("<strong>", '<strong class="hit">')
    return html


def word_stats(date: str) -> str:
    path = os.path.join(WORDS_DIR, date + ".json")
    if not os.path.exists(path):
        return ""
    try:
        d = json.load(open(path, encoding="utf-8"))
        return f"复习词 {d.get('review_count', 0)} · 新词 {d.get('new_count', 0)}"
    except Exception:
        return ""


def article_title(md_text: str, date: str) -> str:
    m = re.search(r"^##\s+(.+)$", md_text, re.M)
    return m.group(1).strip() if m else date


def load_articles():
    files = sorted(glob.glob(os.path.join(ARTICLES_DIR, "*.md")), reverse=True)
    items = []
    for f in files:
        date = os.path.basename(f)[:-3]
        raw = open(f, encoding="utf-8").read()
        items.append({
            "date": date,
            "title": article_title(raw, date),
            "stats": word_stats(date),
            "html": to_html(raw),
        })
    return items


CSS = r"""
:root{
  --bg:#f5f6f8; --card:#ffffff; --ink:#1f2733; --muted:#6b7684;
  --line:#e6e9ee; --accent:#c0392b; --accent-soft:#fdecea; --brand:#2c3e50;
  --brand2:#34495e; --code:#f2f4f7;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
  line-height:1.75;font-size:16px}
.wrap{max-width:860px;margin:0 auto;padding:0 20px 60px}
header.top{background:linear-gradient(135deg,var(--brand),var(--brand2));color:#fff;
  padding:38px 20px 30px;border-radius:0 0 18px 18px;box-shadow:0 6px 20px rgba(44,62,80,.15)}
header.top .inner{max-width:860px;margin:0 auto}
header.top h1{margin:0;font-size:26px;letter-spacing:.5px}
header.top p{margin:8px 0 0;opacity:.85;font-size:14px}
.stat-bar{margin-top:18px;display:flex;gap:18px;flex-wrap:wrap;font-size:13px;opacity:.9}
.stat-bar span{background:rgba(255,255,255,.12);padding:4px 12px;border-radius:20px}
nav.toc{margin:24px 0 8px;display:flex;gap:8px;flex-wrap:wrap}
nav.toc a{color:var(--brand);text-decoration:none;font-size:13px;background:var(--card);
  border:1px solid var(--line);padding:6px 12px;border-radius:20px;transition:.2s}
nav.toc a:hover{border-color:var(--accent);color:var(--accent)}
article.post{background:var(--card);border:1px solid var(--line);border-radius:14px;
  padding:28px 30px;margin-top:22px;box-shadow:0 2px 10px rgba(0,0,0,.03)}
article.post .meta{display:flex;gap:14px;align-items:center;flex-wrap:wrap;
  border-bottom:1px solid var(--line);padding-bottom:14px;margin-bottom:20px}
article.post .meta .date{font-size:20px;font-weight:700;color:var(--brand)}
article.post .meta .tag{font-size:12px;color:var(--muted);background:var(--bg);
  padding:3px 10px;border-radius:12px}
article.post h2{font-size:21px;color:var(--brand);margin:26px 0 12px;
  padding-left:12px;border-left:4px solid var(--accent)}
article.post p{margin:12px 0}
strong.hit{color:var(--accent);background:var(--accent-soft);
  padding:0 3px;border-radius:3px;font-weight:700}
table{border-collapse:collapse;width:100%;margin:14px 0;font-size:14px}
th,td{border:1px solid var(--line);padding:8px 11px;text-align:left}
th{background:var(--brand);color:#fff;font-weight:600}
tr:nth-child(even) td{background:#fafbfc}
td:first-child{font-weight:600;color:var(--accent)}
code{background:var(--code);padding:2px 6px;border-radius:4px;font-size:13px}
details{background:var(--bg);border:1px solid var(--line);border-radius:10px;
  padding:10px 16px;margin:16px 0}
details summary{cursor:pointer;font-weight:600;color:var(--brand)}
ol,ul{padding-left:24px}
footer{text-align:center;color:var(--muted);font-size:12px;margin-top:34px}
@media(max-width:600px){article.post{padding:20px 18px}header.top h1{font-size:22px}}
"""


def build():
    articles = load_articles()
    total = len(articles)
    latest = articles[0]["date"] if articles else "—"

    toc = "\n".join(
        f'<a href="#post-{a["date"]}">{a["date"]}</a>' for a in articles
    ) or '<span style="color:#6b7684">暂无文章</span>'

    posts = []
    for a in articles:
        tags = f'<span class="tag">{a["stats"]}</span>' if a["stats"] else ""
        posts.append(f"""
    <article class="post" id="post-{a['date']}">
      <div class="meta">
        <span class="date">{a['date']}</span>
        <span class="tag">六级 / 考研阅读</span>
        {tags}
      </div>
      <div class="body">
{a['html']}
      </div>
    </article>""")

    if not posts:
        posts.append('<article class="post"><p>还没有文章，明天自动生成后会出现在这里。</p></article>')

    doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>墨墨每日阅读 · 六级/考研</title>
<style>{CSS}</style>
</head>
<body>
<header class="top"><div class="inner">
  <h1>墨墨每日阅读</h1>
  <p>每天自动读取墨墨背单词的复习词与新词，生成六级 / 考研风格英语阅读文章</p>
  <div class="stat-bar">
    <span>共 {total} 篇</span>
    <span>最新 {latest}</span>
    <span>每日 08:00 自动更新</span>
  </div>
</div></header>
<div class="wrap">
  <nav class="toc">{toc}</nav>
  {''.join(posts)}
  <footer>由墨墨背单词 Open API 自动生成 · 托管于 GitHub Pages</footer>
</div>
</body>
</html>
"""
    with open(OUTPUT, "w", encoding="utf-8") as f:
        f.write(doc)
    print(f"已生成 {OUTPUT}（{total} 篇文章，{len(doc)} 字节）")


if __name__ == "__main__":
    build()
