#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 articles/*.md 渲染成一个自包含的交互式学习网页 index.html。

每天定时任务在生成文章后调用本脚本，重新生成首页，推送到仓库后
GitHub Pages 自动更新。功能：
  - 音频跟读播放器
  - 交互题（点击判分 + 解析）
  - 译文 / 翻译折叠
  - 核心词汇表（熟词僻义 / 词根词缀）
  - 点词发音 + 释义（Web Speech API + 词汇表数据）
  - 错词加回清单（localStorage + 一键复制）
  - 错题本 + 正确率统计（localStorage）
  - 学习打卡日历热力图（localStorage）
"""
import os
import re
import json
import glob
import html as html_mod
from datetime import datetime

import markdown

ROOT = os.path.dirname(os.path.abspath(__file__))
ARTICLES_DIR = os.path.join(ROOT, "articles")
WORDS_DIR = os.path.join(ROOT, "words")
OUTPUT = os.path.join(ROOT, "index.html")

MD_EXTS = ["tables", "fenced_code", "sane_lists"]


# ---------- 文章解析 ----------

def split_sections(md_text: str):
    """按 ## 标题切分文章，返回 [(标题, 内容), ...]。"""
    parts = re.split(r"(?m)^##\s+", md_text)
    out = []
    for p in parts[1:]:
        lines = p.split("\n", 1)
        title = lines[0].strip()
        body = lines[1] if len(lines) > 1 else ""
        out.append((title, body))
    return out


def parse_meta(md_text: str) -> dict:
    def grab(key):
        m = re.search(rf"\*\*{key}\*\*[：:]\s*(.+)", md_text)
        return m.group(1).strip() if m else ""
    return {
        "style": grab("风格"),
        "difficulty": grab("难度"),
        "source": grab("今日词源"),
    }


def parse_single_questions(body: str):
    """解析六级仔细阅读：按 **N.** 拆成多道独立单选题。"""
    chunks = re.split(r"(?m)^\*\*(\d+)\.\*\*\s*", body)
    questions = []
    i = 1
    while i < len(chunks) - 1:
        num = chunks[i].strip()
        content = chunks[i + 1]
        i += 2
        stem = content.split("\n", 1)[0].strip()
        options = re.findall(r"(?m)^-\s+([A-G])\.\s*(.+)$", content)
        ans_m = re.search(r"<!--\s*ANSWER:\s*(.+?)\s*-->", content)
        ana_m = re.search(r"<!--\s*ANALYSIS:\s*(.+?)\s*-->", content)
        questions.append({
            "num": num,
            "stem": stem,
            "options": [(o[0].strip(), o[1].strip()) for o in options],
            "answer": ans_m.group(1).strip() if ans_m else "",
            "analysis": ana_m.group(1).strip() if ana_m else "",
        })
    return questions


def parse_sevenfive(body: str):
    """解析考研七选五：整块作为一道多选题。
    选项兼容两种写法：`- A. xxx` 与 `A. xxx`（后者为文章常用格式）。
    """
    ans_m = re.search(r"<!--\s*ANSWER:\s*(.+?)\s*-->", body)
    ana_m = re.search(r"<!--\s*ANALYSIS:\s*(.+?)\s*-->", body)
    opt_re = re.compile(r"^\s*-?\s*([A-G])\.\s+(.+)$")
    options, stem_lines = [], []
    for ln in body.splitlines():
        s = ln.strip()
        if not s:
            continue
        m = opt_re.match(s)
        if m:
            options.append((m.group(1).strip(), m.group(2).strip()))
        elif not s.startswith("<!--") and not set(s) <= {"-"}:
            stem_lines.append(s)
    return {
        "stem": "<br><br>".join(html_mod.escape(s) for s in stem_lines),
        "options": options,
        "answer": ans_m.group(1).strip() if ans_m else "",
        "analysis": ana_m.group(1).strip() if ana_m else "",
    }


def render_blanks(answer: str) -> str:
    """按答案里的空号生成填空输入框，框数永远与题目数一致。"""
    nums = []
    for part in answer.split(","):
        n = part.split("-")[0].strip()
        if n.isdigit():
            nums.append(int(n))
    nums = sorted(set(nums))
    return " ".join(
        f'{n}.<input maxlength="2" class="blank" data-n="{n}">' for n in nums
    )


def parse_translation(body: str):
    m = re.search(r"<!--\s*TRANS:\s*(.+?)\s*-->", body, re.S)
    orig = re.search(r"\*\*原句\*\*[：:]\s*(.+)", body)
    return {
        "orig": orig.group(1).strip() if orig else "",
        "trans": m.group(1).strip() if m else "",
    }


def parse_vocab(body: str):
    """解析核心词汇表为 [{word, def, usage, rare, root}]。"""
    rows = []
    for line in body.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 5:
            continue
        if cells[0] in ("单词", "------", "---") or set(cells[0]) <= {"-"}:
            continue
        rows.append({
            "word": cells[0], "def": cells[1], "usage": cells[2],
            "rare": cells[3], "root": cells[4],
        })
    return rows


def clean_body(body: str) -> str:
    """去掉答案注释后转 HTML，供普通内容区块使用。"""
    body = re.sub(r"<!--\s*(ANSWER|ANALYSIS|TRANS):.*?-->", "", body, flags=re.S)
    return markdown.markdown(body, extensions=MD_EXTS)


# ---------- 文章聚合 ----------

def load_word_id_map():
    """从 words/*.json 构建 spelling(lower) -> voc_id 映射，供网页直接加回墨墨。"""
    mapping = {}
    for f in glob.glob(os.path.join(WORDS_DIR, "*.json")):
        try:
            d = json.load(open(f, encoding="utf-8"))
            for w in d.get("review_words", []) + d.get("new_words", []):
                sp, vid = w.get("spelling"), w.get("voc_id")
                if sp and vid:
                    mapping[sp.lower()] = vid
        except Exception:
            pass
    return mapping


def load_articles():
    files = sorted(glob.glob(os.path.join(ARTICLES_DIR, "*.md")), reverse=True)
    word_id_map = load_word_id_map()
    items = []
    for f in files:
        date = os.path.basename(f)[:-3]
        raw = open(f, encoding="utf-8").read()
        meta = parse_meta(raw)
        sections = split_sections(raw)
        sec = {t: b for t, b in sections}

        # 英文正文：第一个 ## 区块
        english = sections[0][1] if sections else ""
        english_html = clean_body(english).replace("<strong>", '<strong class="hit" onclick="hitWord(this)" title="点击发音">')

        article = {
            "date": date,
            "meta": meta,
            "english": english_html,
            "has_audio": os.path.exists(os.path.join(ROOT, "audio", date + ".mp3")),
            "vocab": [],
            "translation": "",
            "longsentence": "",
            "questions": [],
            "sevenfive": None,
            "translation_exercise": None,
            "vocab_map": {},
        }

        for title, body in sections:
            if title.startswith("参考译文"):
                article["translation"] = clean_body(body)
            elif title.startswith("核心词汇"):
                article["vocab"] = parse_vocab(body)
                article["vocab_map"] = {v["word"].lower(): v for v in article["vocab"]}
            elif title.startswith("长难句"):
                article["longsentence"] = clean_body(body)
            elif ("六级" in title and "仔细阅读" in title) or "阅读理解" in title:
                article["questions"].extend(parse_single_questions(body))
            elif "新题型" in title or "七选五" in title:
                article["sevenfive"] = parse_sevenfive(body)
            elif "英译汉" in title or "翻译" in title:
                article["translation_exercise"] = parse_translation(body)
        # 给词汇表条目补上 voc_id（从词表 JSON 映射）
        for v in article["vocab"]:
            vid = word_id_map.get(v["word"].lower(), "")
            v["voc_id"] = vid
            article["vocab_map"][v["word"].lower()]["voc_id"] = vid

        items.append(article)
    return items


def word_stats(date: str):
    path = os.path.join(WORDS_DIR, date + ".json")
    if not os.path.exists(path):
        return ""
    try:
        d = json.load(open(path, encoding="utf-8"))
        return f"复习词 {d.get('review_count', 0)} · 新词 {d.get('new_count', 0)}"
    except Exception:
        return ""


# ---------- 渲染单个文章 ----------

def render_article(a: dict) -> str:
    date = a["date"]
    stats = word_stats(date)
    diff = a["meta"].get("difficulty", "")
    diff_cls = "diff-hard" if diff.startswith(("4", "5")) else "diff-mid"

    parts = [f"""
    <article class="post" id="post-{date}" data-date="{date}">
      <div class="meta">
        <span class="date">{date}</span>
        <span class="tag">{html_mod.escape(a['meta'].get('style',''))}</span>
        <span class="tag {diff_cls}">难度 {html_mod.escape(diff)}</span>
        {f'<span class="tag">{stats}</span>' if stats else ''}
      </div>
      <div class="audio-bar">
        <button class="play-btn" onclick="toggleAudio(this,'{date}')">▶ 播放朗读</button>
        <span class="audio-hint">听两遍再跟读，效果更好</span>
      </div>
      <div class="body english" data-date="{date}">{a['english']}</div>
"""]

    # 译文折叠
    if a["translation"]:
        parts.append(f"""
      <details class="fold"><summary>参考译文（先自己译，再对照）</summary>
        <div class="body">{a['translation']}</div>
      </details>""")

    # 核心词汇表（点词发音 + 加回清单）
    if a["vocab"]:
        rows = []
        for v in a["vocab"]:
            vid = a["vocab_map"].get(v["word"].lower(), {}).get("voc_id", "")
            rows.append(
                "<tr>"
                f'<td><span class="word" onclick="speak(\'{html_mod.escape(v["word"])}\')" title="点击发音">{html_mod.escape(v["word"])} 🔊</span>'
                f'<button class="add-btn" onclick="addWord(\'{html_mod.escape(v["word"])}\',\'{vid}\',this)" title="加入错词清单">＋</button></td>'
                f'<td>{html_mod.escape(v["def"])}</td>'
                f'<td>{html_mod.escape(v["usage"])}</td>'
                f'<td>{html_mod.escape(v["rare"])}</td>'
                f'<td>{html_mod.escape(v["root"])}</td>'
                "</tr>"
            )
        parts.append(f"""
      <h2>核心词汇 <span class="h2-tip">点单词发音 · 点＋加入复习清单</span></h2>
      <div class="table-wrap"><table class="vocab">
        <thead><tr><th>单词</th><th>释义</th><th>文中用法</th><th>熟词僻义</th><th>词根词缀</th></tr></thead>
        <tbody>{''.join(rows)}</tbody>
      </table></div>""")

    # 长难句
    if a["longsentence"]:
        parts.append(f'<h2>长难句解析</h2><div class="body">{a["longsentence"]}</div>')

    # 六级交互题（每题独立区块）
    if a["questions"]:
        parts.append('<h2>六级仔细阅读 <span class="h2-tip">点击选项即时判分</span></h2>')
    for i, q in enumerate(a["questions"]):
        opts = "".join(
            f'<label class="opt"><input type="radio" name="q-{date}-{i}" value="{k}"> <b>{k}.</b> {html_mod.escape(t)}</label>'
            for k, t in q["options"]
        )
        parts.append(f"""
      <div class="quiz" data-answer="{html_mod.escape(q['answer'])}" data-analysis="{html_mod.escape(q['analysis'])}">
        <p class="stem"><b>{q['num']}.</b> {html_mod.escape(q['stem'])}</p>
        {opts}
        <div class="quiz-result"></div>
      </div>""")

    # 考研七选五
    if a["sevenfive"]:
        q = a["sevenfive"]
        opts = "".join(
            f'<label class="opt opt-pick" onclick="pickOption(this,\'{k}\')"><b>{k}.</b> {html_mod.escape(t)}</label>'
            for k, t in q["options"]
        )
        parts.append(f"""
      <h2>考研新题型 · 七选五 <span class="h2-tip">点选项填入空格，也可直接输入字母（如 1-C）</span></h2>
      <div class="quiz multi" data-answer="{html_mod.escape(q['answer'])}" data-analysis="{html_mod.escape(q['analysis'])}">
        <p class="stem">{q['stem']}</p>
        <div class="opt-hint">↓ 点一个选项，会自动填入下方第一个空；点空格可清除重填</div>
        {opts}
        <div class="blank-inputs">{render_blanks(q['answer'])}</div>
        <button class="check-btn" onclick="checkSevenFive(this)">提交答案</button>
        <div class="quiz-result"></div>
      </div>""")

    # 考研英译汉
    if a["translation_exercise"]:
        t = a["translation_exercise"]
        parts.append(f"""
      <h2>考研英译汉 <span class="h2-tip">先自己译，再看参考</span></h2>
      <div class="trans-ex">
        <p class="orig">{html_mod.escape(t['orig'])}</p>
        <textarea class="mytrans" placeholder="在这里写下你的译文…"></textarea>
        <details class="fold"><summary>参考答案</summary><p>{html_mod.escape(t['trans'])}</p></details>
      </div>""")

    parts.append("</article>")
    return "".join(parts)


# ---------- 页面组装 ----------

CSS = r"""
:root{
  --bg:#f5f6f8; --card:#fff; --ink:#1f2733; --muted:#6b7684; --line:#e6e9ee;
  --accent:#c0392b; --accent-soft:#fdecea; --brand:#2c3e50; --brand2:#34495e;
  --ok:#1e8449; --ok-soft:#e8f6ee; --blue:#2471a3; --blue-soft:#eaf2f8; --gold:#b7950b;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;line-height:1.75;font-size:16px}
.wrap{max-width:900px;margin:0 auto;padding:0 20px 70px}
header.top{background:linear-gradient(135deg,var(--brand),var(--brand2));color:#fff;padding:34px 20px 26px;border-radius:0 0 18px 18px;box-shadow:0 6px 20px rgba(44,62,80,.15)}
header.top .inner{max-width:900px;margin:0 auto}
header.top h1{margin:0;font-size:25px;letter-spacing:.5px}
header.top p{margin:8px 0 0;opacity:.85;font-size:14px}
.stat-bar{margin-top:16px;display:flex;gap:10px;flex-wrap:wrap;font-size:13px}
.stat-bar span{background:rgba(255,255,255,.12);padding:4px 12px;border-radius:20px}
.dash{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:22px 0 8px}
.dash-card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;box-shadow:0 2px 8px rgba(0,0,0,.03)}
.dash-card .k{font-size:12px;color:var(--muted)}
.dash-card .v{font-size:24px;font-weight:700;color:var(--brand);margin-top:2px}
.dash-card .v small{font-size:13px;color:var(--muted);font-weight:400}
.heat-title{font-size:13px;color:var(--muted);margin:14px 0 6px}
.heat{display:flex;gap:3px;flex-wrap:wrap}
.heat i{width:13px;height:13px;border-radius:3px;background:#e8ebef;display:block;cursor:default}
.heat i.l1{background:#c8e6c9}.heat i.l2{background:#81c784}.heat i.l3{background:#4caf50}.heat i.l4{background:#2e7d32}
.wordlist-box{background:var(--blue-soft);border:1px solid #cfe2f3;border-radius:12px;padding:12px 16px;margin:14px 0;font-size:13px}
.wordlist-box .words{color:var(--blue);font-weight:600;margin:6px 0}
.wordlist-box button{background:var(--blue);color:#fff;border:0;border-radius:8px;padding:6px 14px;cursor:pointer;font-size:13px}
.wordlist-box button:hover{background:#1a5276}
nav.toc{margin:20px 0 8px;display:flex;gap:8px;flex-wrap:wrap}
nav.toc a{color:var(--brand);text-decoration:none;font-size:13px;background:var(--card);border:1px solid var(--line);padding:6px 12px;border-radius:20px;transition:.2s}
nav.toc a:hover{border-color:var(--accent);color:var(--accent)}
article.post{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:26px 30px;margin-top:20px;box-shadow:0 2px 10px rgba(0,0,0,.03)}
article.post .meta{display:flex;gap:10px;align-items:center;flex-wrap:wrap;border-bottom:1px solid var(--line);padding-bottom:14px;margin-bottom:16px}
article.post .meta .date{font-size:19px;font-weight:700;color:var(--brand)}
.tag{font-size:12px;color:var(--muted);background:var(--bg);padding:3px 10px;border-radius:12px}
.tag.diff-hard{background:var(--accent-soft);color:var(--accent)}
.tag.diff-mid{background:var(--blue-soft);color:var(--blue)}
.audio-bar{display:flex;align-items:center;gap:12px;background:var(--accent-soft);border-radius:10px;padding:10px 14px;margin-bottom:16px}
.play-btn{background:var(--accent);color:#fff;border:0;border-radius:8px;padding:7px 16px;cursor:pointer;font-size:14px;font-weight:600}
.play-btn:hover{background:#a93226}
.audio-hint{font-size:12px;color:var(--muted)}
article.post h2{font-size:19px;color:var(--brand);margin:26px 0 12px;padding-left:12px;border-left:4px solid var(--accent)}
.h2-tip{font-size:12px;color:var(--muted);font-weight:400;margin-left:8px}
article.post p{margin:12px 0}
.body.english p{font-size:16px;line-height:1.9}
strong.hit{color:var(--accent);background:var(--accent-soft);padding:0 3px;border-radius:3px;cursor:pointer;border-bottom:1px dashed var(--accent)}
.word{color:var(--blue);cursor:pointer;font-weight:600}
.word:hover{text-decoration:underline}
.add-btn{background:var(--ok-soft);color:var(--ok);border:0;border-radius:5px;cursor:pointer;margin-left:4px;font-size:13px;padding:0 6px}
.add-btn.added{background:var(--ok);color:#fff}
.fold{background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:10px 16px;margin:16px 0}
.fold summary{cursor:pointer;font-weight:600;color:var(--brand)}
.table-wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;margin:14px 0;font-size:13px}
th,td{border:1px solid var(--line);padding:7px 9px;text-align:left;vertical-align:top}
th{background:var(--brand);color:#fff;font-weight:600;white-space:nowrap}
tr:nth-child(even) td{background:#fafbfc}
td:first-child{white-space:nowrap}
code{background:var(--code,#f2f4f7);padding:2px 6px;border-radius:4px;font-size:12px}
.quiz{background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:14px 18px;margin:12px 0}
.quiz .stem{font-weight:600;margin-bottom:10px}
.opt{display:block;padding:7px 12px;margin:5px 0;border:1px solid var(--line);border-radius:8px;cursor:pointer;background:#fff;transition:.15s}
.opt:hover{border-color:var(--blue)}
.opt-pick{cursor:pointer;user-select:none}
.opt-pick.picked{background:var(--blue-soft);border-color:var(--blue);box-shadow:inset 3px 0 0 var(--blue)}
.opt-hint{font-size:12px;color:var(--muted);margin:2px 0 8px}
.opt.correct{background:var(--ok-soft);border-color:var(--ok)}
.opt.wrong{background:var(--accent-soft);border-color:var(--accent)}
.quiz-result{margin-top:10px;font-size:14px;display:none}
.quiz-result.show{display:block;padding:10px 14px;border-radius:8px;background:var(--blue-soft);color:#1a5276}
.quiz-result .verdict{font-weight:700}
.blank-inputs{margin:12px 0}
.blank{width:36px;padding:4px;border:1px solid var(--line);border-radius:6px;text-align:center;text-transform:uppercase}
.check-btn{background:var(--blue);color:#fff;border:0;border-radius:8px;padding:7px 16px;cursor:pointer}
.trans-ex .orig{background:var(--bg);padding:12px 16px;border-radius:8px;font-style:italic}
.mytrans{width:100%;min-height:90px;padding:10px;border:1px solid var(--line);border-radius:8px;margin:10px 0;font-family:inherit;font-size:14px}
.toast{position:fixed;bottom:26px;left:50%;transform:translateX(-50%);background:#2c3e50;color:#fff;padding:10px 20px;border-radius:24px;font-size:14px;opacity:0;pointer-events:none;transition:.3s;z-index:99}
.toast.show{opacity:1}
footer{text-align:center;color:var(--muted);font-size:12px;margin-top:34px}
@media(max-width:600px){article.post{padding:20px 16px}header.top h1{font-size:21px}}
"""


def render_dashboard(articles) -> str:
    total = len(articles)
    latest = articles[0]["date"] if articles else "—"
    # 累计词汇量（去重）
    allwords = set()
    for a in articles:
        allwords.update(v["word"].lower() for v in a["vocab"])
    return f"""
    <div class="dash">
      <div class="dash-card"><div class="k">文章总数</div><div class="v">{total} <small>篇</small></div></div>
      <div class="dash-card"><div class="k">累计词汇</div><div class="v">{len(allwords)} <small>词</small></div></div>
      <div class="dash-card"><div class="k">最近更新</div><div class="v" style="font-size:16px">{latest}</div></div>
      <div class="dash-card"><div class="k">今日正确率</div><div class="v" id="acc-val">— <small>答题后显示</small></div></div>
    </div>
    <div class="heat-title">学习打卡（有答题记录的天数会点亮）</div>
    <div class="heat" id="heatmap"></div>
    <div class="wordlist-box">
      <div>📌 <b>错词复习清单</b>：点文章词汇表里的 ＋ 收藏没记住的词，然后提交加回请求，次日自动加入墨墨。</div>
      <div class="words" id="wordlist">（空）</div>
      <button onclick="submitAddback()" style="background:var(--ok)">✓ 提交加回请求</button>
      <button onclick="copyWordlist()">复制清单</button>
      <button onclick="clearWordlist()" style="background:#95a5a6">清空</button>
      <div id="addback-result" style="margin-top:8px;font-size:13px"></div>
    </div>
    <div class="wordlist-box" style="background:var(--accent-soft);border-color:#f5c6c2">
      <div>📕 <b>错题本</b>：<span id="wrong-count">0</span> 道错题已记录。点错过的题会在这里累计。</div>
      <button onclick="clearWrong()" style="background:var(--accent)">清空错题本</button>
    </div>
    """


JS = r"""
<script>
// ===== 点词发音（Web Speech API）=====
function speak(word){
  if(!('speechSynthesis' in window)){toast('浏览器不支持语音');return;}
  speechSynthesis.cancel();
  const u=new SpeechSynthesisUtterance(word.replace(/🔊/g,'').trim());
  u.lang='en-US'; u.rate=0.85;
  speechSynthesis.speak(u);
}
function hitWord(el){ speak(el.textContent); }

// ===== Toast =====
let toastTimer;
function toast(msg){
  const t=document.getElementById('toast');
  t.textContent=msg; t.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>t.classList.remove('show'),1800);
}

// ===== 音频播放 =====
let curAudio=null, curBtn=null;
function toggleAudio(btn,date){
  if(curAudio){curAudio.pause();curAudio=null;}
  if(curBtn && curBtn!==btn){curBtn.textContent='▶ 播放朗读';curBtn.dataset.playing='0';}
  if(btn.dataset.playing==='1'){
    btn.dataset.playing='0'; btn.textContent='▶ 播放朗读'; return;
  }
  curAudio=new Audio('audio/'+date+'.mp3');
  curAudio.onended=()=>{btn.dataset.playing='0';btn.textContent='▶ 播放朗读';};
  curAudio.play();
  btn.dataset.playing='1'; btn.textContent='⏸ 暂停';
  curBtn=btn;
}

// ===== 本地存储工具 =====
function getJSON(k,d){try{return JSON.parse(localStorage.getItem(k))||d;}catch(e){return d;}}
function setJSON(k,v){localStorage.setItem(k,JSON.stringify(v));}

// ===== 错词清单（存 spelling + voc_id）=====
function getWords(){return getJSON('memo_words',[]);} // [{w,id}]
function addWord(w,vid,btn){
  w=w.replace('🔊','').trim();
  let arr=getWords();
  if(!arr.some(x=>x.w===w)){arr.push({w:w,id:vid});setJSON('memo_words',arr);toast('已加入清单：'+w);}
  else toast('清单里已有：'+w);
  btn.classList.add('added'); btn.textContent='✓';
  renderWordlist();
}
function renderWordlist(){
  const arr=getWords();
  document.getElementById('wordlist').textContent=arr.length?arr.map(x=>x.w).join(' · '):'（空）';
  document.querySelectorAll('.add-btn').forEach(b=>{
    const w=b.getAttribute('onclick').match(/addWord\('([^']+)'/);
    if(w&&arr.some(x=>x.w===w[1])){b.classList.add('added');b.textContent='✓';}
  });
}
function copyWordlist(){
  const arr=getWords();
  if(!arr.length){toast('清单是空的');return;}
  const text='把这几个词加回墨墨复习计划：'+arr.map(x=>x.w).join('、');
  navigator.clipboard.writeText(text).then(()=>toast('已复制')).catch(()=>toast('复制失败，请手动选择'));
}
// ===== 提交加回请求（生成预填 GitHub Issue，无需 Token）=====
function submitAddback(){
  const arr=getWords();
  const box=document.getElementById('addback-result');
  if(!arr.length){toast('清单是空的，先点几个 ＋');return;}
  const withId=arr.filter(x=>x.id);
  if(!withId.length){box.innerHTML='<span style="color:var(--accent)">清单里的词没有词ID，请用「复制清单」。</span>';return;}
  const date=new Date().toISOString().slice(0,10);
  const title='加回请求 '+date;
  const body='以下单词加回墨墨复习计划（请勿修改 -v- 行）：\n\n'
    +withId.map(x=>'-v- '+x.w+' | '+x.id).join('\n')
    +'\n\n（由每日阅读网页生成，定时任务会自动处理并关闭本 Issue）';
  const url='https://github.com/max-qjw/maimemo-daily-reading/issues/new'
    +'?title='+encodeURIComponent(title)+'&body='+encodeURIComponent(body);
  box.innerHTML='<span style="color:var(--blue)">已打开 GitHub 提交页，点「Submit new issue」即可；次日自动加回并关闭。</span>';
  window.open(url,'_blank');
}
function clearWordlist(){
  if(!confirm('清空错词清单？'))return;
  setJSON('memo_words',[]);renderWordlist();
  document.querySelectorAll('.add-btn').forEach(b=>{b.classList.remove('added');b.textContent='＋';});
}

// ===== 单选题判分 =====
document.querySelectorAll('.quiz:not(.multi)').forEach(quiz=>{
  quiz.querySelectorAll('input[type=radio]').forEach(inp=>{
    inp.addEventListener('change',()=>{
      const ans=quiz.dataset.answer.trim();
      const ok=inp.value===ans;
      quiz.querySelectorAll('.opt').forEach(o=>o.classList.remove('correct','wrong'));
      inp.closest('.opt').classList.add(ok?'correct':'wrong');
      // 标出正确项
      if(!ok){
        quiz.querySelectorAll('input[type=radio]').forEach(r=>{
          if(r.value===ans)r.closest('.opt').classList.add('correct');
        });
      }
      const res=quiz.querySelector('.quiz-result');
      res.innerHTML='<span class="verdict">'+(ok?'✓ 正确':'✗ 错误，正确答案 '+ans)+'</span><br>'+quiz.dataset.analysis;
      res.classList.add('show');
      recordAnswer(ok, quiz.closest('article').dataset.date);
      if(!ok) recordWrong(quiz.dataset.answer, quiz.dataset.analysis);
    });
  });
});

// ===== 七选五：点选项填入空格 =====
function pickOption(el,k){
  const quiz=el.closest('.quiz');
  const blanks=[...quiz.querySelectorAll('.blank')];
  const target=blanks.find(b=>!b.value.trim());
  if(!target){toast('空格已填满，点空格可清除重填');return;}
  target.value=k;
  quiz.querySelectorAll('.opt-pick').forEach(o=>o.classList.remove('picked'));
  el.classList.add('picked');
  target.focus();
}
// 点已填的空格可清除；空格内容变化时移除选项高亮
document.addEventListener('click',e=>{
  if(e.target.classList && e.target.classList.contains('blank') && e.target.value.trim()){
    e.target.value='';
    e.target.closest('.quiz').querySelectorAll('.opt-pick').forEach(o=>o.classList.remove('picked'));
  }
});

// ===== 七选五判分 =====
function checkSevenFive(btn){
  const quiz=btn.closest('.quiz');
  const ansMap={};
  quiz.dataset.answer.split(',').forEach(p=>{const [n,v]=p.split('-');ansMap[n]=v.trim();});
  let correct=0,total=0;
  quiz.querySelectorAll('.blank').forEach(b=>{
    total++;
    const n=b.dataset.n, val=b.value.trim().toUpperCase();
    const ok=val===ansMap[n];
    if(ok)correct++;
    b.style.background=ok?'var(--ok-soft)':'var(--accent-soft)';
    b.style.borderColor=ok?'var(--ok)':'var(--accent)';
  });
  const res=quiz.querySelector('.quiz-result');
  res.innerHTML='<span class="verdict">答对 '+correct+'/'+total+'</span><br>'+quiz.dataset.analysis;
  res.classList.add('show');
  recordAnswer(correct===total, quiz.closest('article').dataset.date);
}

// ===== 正确率 / 打卡 / 错题本 =====
function getStats(){return getJSON('memo_stats',{correct:0,total:0,days:{}});}
function recordAnswer(ok,date){
  const s=getStats();
  s.total++; if(ok)s.correct++;
  const d=new Date().toISOString().slice(0,10);
  s.days[d]=(s.days[d]||0)+1;
  setJSON('memo_stats',s);
  updateDashboard();
}
function recordWrong(ans,analysis){
  const w=getJSON('memo_wrong',[]);
  w.push({ans,analysis,time:new Date().toISOString().slice(0,16)});
  setJSON('memo_wrong',w);
  document.getElementById('wrong-count').textContent=w.length;
}
function clearWrong(){
  if(!confirm('清空错题本？'))return;
  setJSON('memo_wrong',[]);document.getElementById('wrong-count').textContent=0;
}
function updateDashboard(){
  const s=getStats();
  const acc=s.total?Math.round(s.correct/s.total*100):null;
  document.getElementById('acc-val').innerHTML=acc!==null?acc+' <small>% ('+s.total+'题)</small>':'— <small>答题后显示</small>';
  // 热力图：最近 70 天
  const heat=document.getElementById('heatmap');
  let html='';
  const today=new Date();
  for(let i=69;i>=0;i--){
    const d=new Date(today); d.setDate(today.getDate()-i);
    const key=d.toISOString().slice(0,10);
    const n=s.days[key]||0;
    const lvl=n===0?'':n<2?'l1':n<4?'l2':n<6?'l3':'l4';
    html+='<i class="'+lvl+'" title="'+key+'：'+n+' 题"></i>';
  }
  heat.innerHTML=html;
}

// ===== 初始化 =====
renderWordlist();
updateDashboard();
document.getElementById('wrong-count').textContent=getJSON('memo_wrong',[]).length;
</script>
"""


def build():
    articles = load_articles()
    total = len(articles)
    latest = articles[0]["date"] if articles else "—"

    toc = "\n".join(
        f'<a href="#post-{a["date"]}">{a["date"]}</a>' for a in articles
    ) or '<span style="color:#6b7684">暂无文章</span>'

    posts = "".join(render_article(a) for a in articles) or \
        '<article class="post"><p>还没有文章，明天自动生成后会出现在这里。</p></article>'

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
  <p>每天自动读取墨墨背单词的复习词与新词，生成六级 / 考研风格英语阅读文章 · 听说读写练一体</p>
  <div class="stat-bar"><span>共 {total} 篇</span><span>最新 {latest}</span><span>每日 08:00 自动更新</span></div>
</div></header>
<div class="wrap">
  {render_dashboard(articles)}
  <nav class="toc">{toc}</nav>
  {posts}
  <footer>由墨墨背单词 Open API 自动生成 · 托管于 GitHub Pages · 学习数据保存在你的浏览器本地</footer>
</div>
<div id="toast" class="toast"></div>
{JS}
</body>
</html>
"""
    with open(OUTPUT, "w", encoding="utf-8") as f:
        f.write(doc)
    print(f"已生成 {OUTPUT}（{total} 篇文章，{len(doc)} 字节）")


if __name__ == "__main__":
    build()
