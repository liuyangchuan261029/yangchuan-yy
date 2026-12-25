"""看她今天自己都干了些什么（自主观察）。"""

from __future__ import annotations

import re
import time
from pathlib import Path

BOT = Path(r"C:\bot")


def today_lines() -> list:
    day = time.strftime("%m-%d")
    try:
        rows = (BOT / "yy.log").read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return []
    return [r for r in rows if r.startswith("[" + day)]


def summarize() -> str:
    rows = today_lines()
    picks, dids, fixes, others = [], [], [], []
    for r in rows:
        body = r.split("] ", 1)[-1] if "] " in r else r
        if "她自己想做：" in body:
            picks.append(body.split("她自己想做：", 1)[1][:40])
        elif "她自己选了：" in body:
            picks.append(body.split("她自己选了：", 1)[1][:20])
        elif body.startswith("做完：") or "做完一件事" in body:
            dids.append(body[:50])
        elif "拉起" in body or "已重启" in body:
            fixes.append(body[:40])
        elif body.startswith("回 private") or body.startswith("主动：") or body.startswith("群里冒泡") or "发了条空间" in body:
            others.append(body[:50])

    out = ["【她今天自己安排的】"]
    if picks:
        out.append("· 想做的：" + "；".join(dict.fromkeys(picks))[:200])
    if dids:
        out.append("· 做成了：" + "；".join(dict.fromkeys(dids))[:200])
    if fixes:
        out.append("· 自己修的：" + "；".join(fixes[:3]))
    if others:
        out.append("· 主动开口：" + "；".join(others[-3:])[:160])
    try:
        import sys

        sys.path.insert(0, str(BOT))
        import yy_todo

        open_items = yy_todo.list_open(6)
        if open_items:
            out.append("· 还记着想做：" + "、".join(str(i.get("text"))[:18] for i in open_items))
    except Exception:
        pass
    if len(out) == 1:
        out.append("（今天还没自己做过什么）")
    return "\n".join(out)


if __name__ == "__main__":
    print(summarize())
