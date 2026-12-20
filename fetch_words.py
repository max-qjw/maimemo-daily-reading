#!/usr/bin/env python3
"""从墨墨背单词开放 API 拉取当天的复习词与新词，输出 JSON。

用法:
    python3 fetch_words.py [输出路径]

默认输出: words/YYYY-MM-DD.json
环境变量: MAIMEMO_TOKEN (必填)
"""
import json
import os
import sys
from datetime import datetime, timezone, timedelta

BASE = "https://open.maimemo.com/open/api/v1"
TOKEN = os.environ.get("MAIMEMO_TOKEN", "")
TZ_CN = timezone(timedelta(hours=8))


def api(path: str, body: dict) -> dict:
    import urllib.request
    req = urllib.request.Request(
        f"{BASE}/{path}",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def parse_dt(s):
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def fetch_all_records() -> list:
    """分页拉取全部学习记录（按 next_study_date 滑动窗口）。"""
    all_records = []
    start = None
    seen = set()
    for _ in range(50):  # 安全上限
        body = {"limit": 1000}
        if start:
            body["next_study_date"] = {"start": start}
        data = api("study/query_study_records", body).get("data", {})
        records = data.get("records", [])
        if not records:
            break
        new_batch = 0
        for r in records:
            key = r.get("voc_id")
            if key in seen:
                continue
            seen.add(key)
            all_records.append(r)
            new_batch += 1
        if new_batch == 0 or len(records) < 1000:
            break
        # 用最后一条的 next_study_date 作为下一页起点
        last = records[-1].get("next_study_date")
        if not last or last == start:
            break
        start = last
    return all_records


def simplify(r: dict) -> dict:
    return {
        "voc_id": r.get("voc_id"),
        "spelling": r.get("voc_spelling"),
        "add_date": r.get("add_date"),
        "first_study_date": r.get("first_study_date"),
        "last_study_date": r.get("last_study_date"),
        "next_study_date": r.get("next_study_date"),
        "last_response": r.get("last_response"),
        "study_count": r.get("study_count", 0),
        "tags": r.get("tags", []),
    }


def main():
    if not TOKEN:
        print("错误: 未设置 MAIMEMO_TOKEN", file=sys.stderr)
        sys.exit(1)

    records = fetch_all_records()
    now = datetime.now(timezone.utc)

    review = []  # 到期需复习
    new_words = []  # 从未学过的新词
    for r in records:
        nd = parse_dt(r.get("next_study_date"))
        if r.get("study_count", 0) == 0 or not r.get("first_study_date"):
            new_words.append(r)
        elif nd and nd <= now:
            review.append(r)

    # 兜底：复习词不足，用最近复习过的词补充
    if len(review) < 10:
        studied = [r for r in records if r.get("last_study_date")]
        studied.sort(key=lambda x: x["last_study_date"], reverse=True)
        have = {r["voc_id"] for r in review}
        for r in studied:
            if r["voc_id"] not in have:
                review.append(r)
                have.add(r["voc_id"])
            if len(review) >= 15:
                break

    # 兜底：新词不足，用最近加入计划的词补充
    if len(new_words) < 10:
        by_add = sorted(records, key=lambda x: x.get("add_date") or "", reverse=True)
        have = {r["voc_id"] for r in new_words}
        for r in by_add:
            if r["voc_id"] not in have:
                new_words.append(r)
                have.add(r["voc_id"])
            if len(new_words) >= 15:
                break

    today = datetime.now(TZ_CN).strftime("%Y-%m-%d")
    result = {
        "date": today,
        "generated_at": datetime.now(TZ_CN).isoformat(),
        "total_in_plan": len(records),
        "review_count": len(review),
        "new_count": len(new_words),
        "review_words": [simplify(r) for r in review[:30]],
        "new_words": [simplify(r) for r in new_words[:30]],
    }

    out = sys.argv[1] if len(sys.argv) > 1 else f"words/{today}.json"
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"日期: {today}")
    print(f"计划内总词数: {len(records)}")
    print(f"复习词: {len(review)} -> {[r['voc_spelling'] for r in review[:15]]}")
    print(f"新词: {len(new_words)} -> {[r['voc_spelling'] for r in new_words[:15]]}")
    print(f"已写入: {out}")


if __name__ == "__main__":
    main()
