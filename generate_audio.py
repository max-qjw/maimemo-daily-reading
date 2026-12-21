#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把当天文章的英文正文合成 MP3 音频，供网页播放器跟读使用。

用法:
    python3 generate_audio.py [日期 YYYY-MM-DD]

依赖: edge-tts（走 /usr/bin/python3 解释器）。
输出: audio/YYYY-MM-DD.mp3
"""
import os
import re
import subprocess
import sys
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.abspath(__file__))
ARTICLES = os.path.join(ROOT, "articles")
AUDIO_DIR = os.path.join(ROOT, "audio")
TZ_CN = timezone(timedelta(hours=8))
VOICE = "en-US-AriaNeural"          # 清晰的美式女声，适合跟读
RATE = "-8%"                        # 略慢，便于听清


def extract_english(md: str) -> str:
    """提取第一个 ## 标题下的英文正文段落（到下一个 ## 之前）。"""
    lines = md.splitlines()
    capture = False
    body = []
    for ln in lines:
        if ln.startswith("## "):
            if capture:
                break
            capture = True
            continue
        if capture:
            if ln.strip() == "---":
                break
            if ln.strip().startswith("**") and ln.strip().endswith("**"):
                continue
            # 去掉加粗/行内代码标记，保留纯文本
            clean = ln.replace("**", "").replace("*", "").replace("`", "")
            if clean.strip():
                body.append(clean.strip())
    return "\n".join(body)


def main():
    date = sys.argv[1] if len(sys.argv) > 1 else datetime.now(TZ_CN).strftime("%Y-%m-%d")
    src = os.path.join(ARTICLES, date + ".md")
    if not os.path.exists(src):
        print(f"找不到文章: {src}")
        sys.exit(1)

    md = open(src, encoding="utf-8").read()
    text = extract_english(md)
    if not text:
        print("未提取到英文正文，跳过音频生成")
        sys.exit(0)

    os.makedirs(AUDIO_DIR, exist_ok=True)
    out = os.path.join(AUDIO_DIR, date + ".mp3")
    # 用 /usr/bin/python3（装了 edge-tts）运行
    cmd = [
        "/usr/bin/python3", "-m", "edge_tts",
        "--voice", VOICE, f"--rate={RATE}",
        "--text", text, "--write-media", out,
    ]
    print(f"合成音频: {date}（{len(text)} 字符）")
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if res.returncode != 0:
        print("音频合成失败:", res.stderr.strip()[:300])
        sys.exit(1)
    size = os.path.getsize(out)
    print(f"已生成: {out}（{size} 字节）")


if __name__ == "__main__":
    main()
