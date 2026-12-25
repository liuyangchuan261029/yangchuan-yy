"""答应的事到点提醒她。"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import yy_self as S

FILE = Path(r"C:\bot\yy_promises.json")


def _parse_time(text: str) -> float:
    """从"早上喊我""今晚""明天下午"里猜一个到点时间（秒级时间戳）。"""
    now = time.localtime()
    hour = None
    day_shift = 0

    t = str(text)
    if re.search(r"明早|明天早", t):
        hour, day_shift = 7, 1
    elif "明天" in t and "下午" in t:
        hour, day_shift = 15, 1
    elif "明天" in t and "晚上" in t:
        hour, day_shift = 20, 1
    elif "明天" in t:
        hour, day_shift = 9, 1
    elif re.search(r"早上|早晨|早一点", t):
        hour, day_shift = 7, 0
    elif "中午" in t:
        hour, day_shift = 12, 0
    elif "下午" in t:
        hour, day_shift = 15, 0
    elif re.search(r"今晚|晚上|夜里|睡前", t):
        hour, day_shift = 21, 0
    else:
        m = re.search(r"(\d{1,2})\s*点", t)
        if m:
            hour = int(m.group(1))
            if 1 <= hour <= 6:
                hour += 12

    if hour is None:
        return 0.0
    base = time.mktime((now.tm_year, now.tm_mon, now.tm_mday, hour, 0, 0, 0, 0, -1))
    base += day_shift * 86400
    if base <= time.time() and day_shift == 0:
        base += 86400  # 今天的点已经过了，算明天
    return base


def stamp_due() -> int:
    """给没定过时间的约定补一个到点时间。"""
    items = S._pl() if hasattr(S, "_pl") else []
    n = 0
    for it in items:
        if it.get("done") or float(it.get("due") or 0):
            continue
        due = _parse_time(it.get("text") or "")
        if due:
            it["due"] = due
            n += 1
    if n:
        S._save_pl(items) if hasattr(S, "_save_pl") else FILE.write_text(
            json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    return n


def due_now() -> list:
    out = []
    for it in (S._pl() if hasattr(S, "_pl") else []):
        if it.get("done") or it.get("reminded"):
            continue
        due = float(it.get("due") or 0)
        if due and due <= time.time():
            out.append(it)
    return out


def nudge() -> str:
    items = due_now()
    if not items:
        return ""
    parts = []
    for it in items:
        parts.append("- " + str(it.get("text"))[:60])
        it["reminded"] = time.time()
    try:
        S._save_pl(items) if hasattr(S, "_save_pl") else FILE.write_text(
            json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass
    return "你答应过这些，时间到了：\n" + "\n".join(parts)


if __name__ == "__main__":
    print("补了到点时间:", stamp_due())
    t = nudge()
    print(t or "(现在没有到点的)")
