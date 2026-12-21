# 墨墨每日阅读

每天自动读取墨墨背单词的「复习词 + 新词」，生成一篇**六级 / 考研兼顾**的英语阅读文章，并发布到交互式学习网页。

**在线阅读**：https://max-qjw.github.io/maimemo-daily-reading/

## 学习功能

- 🔊 **音频跟读**：每篇文章配英文朗读 MP3，边听边读
- ✍️ **交互自测**：六级仔细阅读点击判分即时出解析；译文/翻译折叠，先自己译再对照
- 📖 **真题题型**：六级仔细阅读 + 考研七选五 + 考研英译汉，两种考试都覆盖
- 🔤 **点词发音**：点文中加粗词或词汇表单词即发音（Web Speech API）
- 📕 **熟词僻义 + 词根词缀**：词汇表专列，直击考研词汇考点
- ✏️ **写作句型**：每篇提炼可背诵句型，标注适用话题
- 📌 **错词加回**：点 ＋ 收藏没记住的词 → 点「提交加回请求」→ 次日定时任务自动加回墨墨（走 GitHub Issue 中转，网页零 Token）
- 📊 **学习统计**：正确率、错题本、打卡热力图（保存在浏览器本地）

## 目录

- `fetch_words.py` — 从墨墨 API 拉当天词，输出 `words/YYYY-MM-DD.json`
- `ARTICLE_FORMAT.md` — 文章格式规范（网页渲染依赖的标记）
- `DAILY_TASK.md` — 每日生成流程
- `articles/` — 每日文章
- `audio/` — 每日朗读 MP3
- `build_site.py` — 把文章渲染成交互式 `index.html`
- `generate_audio.py` — TTS 生成朗读音频
- `index.html` — GitHub Pages 首页

## 自动化

每天北京时间 08:00：取词 → 写文章 → 生成音频 → 生成网页 → 推送 → Pages 自动更新。

## 说明

仓库为公开仓库（Pages 免费版要求），仅含英语学习材料；墨墨 Token 在 `~/.zshenv`、GitHub Token 在 `/root/.gh_token_classic`，均不入库。学习记录存浏览器 localStorage，不上传。
