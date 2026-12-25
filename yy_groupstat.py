"""看她在群里说话的频率（统一口径：群开口）。"""

from __future__ import annotations

import sys
import time
from collections import Counter
from pathlib import Path

LOG = Path(r"C:\bot\yy.log")


def rows() -> list:
    return LOG.read_text(encoding="utf-8", errors="ignore").splitlines()


def today() -> str:
    day = time.strftime("%m-%d")
    out = [l for l in rows() if l.startswith("[" + day) and "群开口" in l]
    print(f"今天（{day}）群里开口 {len(out)} 次")
    by_hour = Counter(l[7:9] for l in out)
    for h in sorted(by_hour):
        print(f"  {h} 点：{by_hour[h]} 次")
    for l in out[-6:]:
        print("   ", l[:90])


def last_days(n: int = 5) -> None:
    all_rows = rows()
    days = sorted({l[1:6] for l in all_rows if "群开口" in l})[-n:]
    print("\n最近几天：")
    for d in days:
        cnt = sum(1 for l in all_rows if l.startswith("[" + d) and "群开口" in l)
        no = sum(1 for l in all_rows if l.startswith("[" + d) and "她这次不说" in l)
        skip = sum(1 for l in all_rows if l.startswith("[" + d) and "群略过" in l)
        print(f"  {d}  开口 {cnt:2d} | 看了不说 {no:2d} | 太水略过 {skip:2d}")


if __name__ == "__main__":
    today()
    last_days(5)
