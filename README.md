# 墨墨每日阅读

每天自动读取墨墨背单词的「复习词 + 新词」，生成一篇六级 / 考研风格的英语阅读文章，并发布到 GitHub Pages 网页。

**在线阅读**：https://max-qjw.github.io/maimemo-daily-reading/

## 目录

- `fetch_words.py` — 从墨墨开放 API 拉取当天单词，输出到 `words/YYYY-MM-DD.json`
- `articles/` — 每日阅读文章（英文正文 + 中文译文 + 核心词汇 + 长难句 + 阅读理解题）
- `build_site.py` — 把所有文章渲染成自包含的 `index.html`（最新在最上）
- `index.html` — GitHub Pages 首页，即在线阅读页
- `push.sh` — 推送到本仓库（Token 从 `/root/.gh_token_classic` 读取，不入库）

## 自动化

每天北京时间 08:00 自动运行：取词 → 写文章 → 生成网页 → 推送到本仓库 → GitHub Pages 自动更新网页。

## 说明

文章仓库为公开仓库（GitHub Pages 免费版要求），仅含英语学习材料，不含任何 API 凭据。
