# 每日生成流程（供定时任务读取执行）

每天北京时间 08:00 执行以下流程。工作目录：`/workspace/maimemo-daily-reading`

## 步骤

1. **取词**：`python3 fetch_words.py`
   - 读取 `words/当天日期.json`，拿到复习词与新词的 spelling 列表。
   - 注意复习词里的 `last_response`（VAGUE/FAMILIAR/KNOW）和 `tags`（含 STICKING 为顽固词）：顽固词/VAGUE 多 → 文章难度标 4-5，否则 3-4。

2. **写文章**：严格按 `ARTICLE_FORMAT.md` 的格式，把当天所有单词自然融入，生成 `articles/当天日期.md`。必须包含全部区块：
   - 头部元信息（风格 / 难度 / 词源）
   - 英文正文（3-4 段，350-450 词，当天词用 `**加粗**`）
   - 参考译文
   - 核心词汇表（5 列：单词 / 释义 / 文中用法 / 熟词僻义 / 词根词缀）
   - 长难句解析
   - 写作句型（3-5 条，标注适用话题）
   - 六级仔细阅读（2-3 题，每题带 `<!-- ANSWER: X -->` 和 `<!-- ANALYSIS: ... -->`）
   - 考研新题型·七选五（带 `<!-- ANSWER: 1-C,2-A,... -->`）
   - 考研英译汉（带 `<!-- TRANS: 译文 -->`）
   - 兼顾六级与考研：题型两者都覆盖，词汇难度适中偏上。

3. **生成音频**：`python3 generate_audio.py 当天日期` → `audio/当天日期.mp3`

4. **生成网页**：`python3 build_site.py` → 重新生成 `index.html`（含所有文章 + 交互功能）

5. **处理错词加回**：`python3 process_addback.py`（读 GitHub 上开放的「加回请求」Issue → 调墨墨 API 加回 → 留言并关闭）。没有请求时会提示"没有待处理的加回请求"，属正常。凭据：GitHub Token 在 `/root/.gh_token_classic`，墨墨 Token 在 `~/.zshenv`。

6. **推送**：`./push.sh "Daily reading $(date +%F)"` → GitHub Pages 自动更新

7. **呈现**：用 present_files 展示 `index.html` 和当天文章 markdown，回复说明：复习词数、新词数、文章标题、网页地址 https://max-qjw.github.io/maimemo-daily-reading/ 、推送状态、加回请求处理结果。

## 任何一步失败
在结果里说明原因，但不影响其他步骤继续。凭据：墨墨 Token 在 `~/.zshenv`，GitHub Token 在 `/root/.gh_token_classic`。
