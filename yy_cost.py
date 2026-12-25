"""算她每条消息的真实花费（token + 估算钱）。"""

from __future__ import annotations

import json
import time
from collections import defaultdict
from pathlib import Path

LOG = Path(r"C:\bot\usage_msg.jsonl")

# 便宜口径（元/百万 token），可在 C:\bot\price.json 覆盖
DEFAULT_PRICE = {"in": 2.0, "cache": 0.2, "out": 8.0}


def _price() -> dict:
    p = Path(r"C:\bot\price.json")
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8")) or {}
            return {**DEFAULT_PRICE, **{k: float(v) for k, v in d.items() if k in DEFAULT_PRICE}}
        except Exception:
            pass
    return DEFAULT_PRICE


def rows() -> list:
    out = []
    try:
        for line in LOG.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line:
                out.append(json.loads(line))
    except Exception:
        pass
    return out


def summary(days: int = 3) -> str:
    pr = _price()
    data = rows()
    if not data:
        return "还没有记录（从今天开始记，跑几条就有了）"
    now = time.time()
    per_day = defaultdict(lambda: {"n": 0, "in": 0, "cache": 0, "out": 0, "cost": 0.0})
    for r in data:
        if now - float(r.get("ts") or 0) > days * 86400:
            continue
        day = time.strftime("%m-%d", time.localtime(float(r.get("ts") or 0)))
        d = per_day[day]
        d["n"] += 1
        d["in"] += int(r.get("in") or 0)
        d["cache"] += int(r.get("cache") or 0)
        d["out"] += int(r.get("out") or 0)
        d["cost"] += (int(r.get("in") or 0) / 1e6 * pr["in"]
                      + int(r.get("cache") or 0) / 1e6 * pr["cache"]
                      + int(r.get("out") or 0) / 1e6 * pr["out"])
    lines = [f"最近 {days} 天（单价：输入 {pr['in']} / 缓存 {pr['cache']} / 输出 {pr['out']} 元每百万）"]
    total_n = total_cost = 0
    for day in sorted(per_day):
        d = per_day[day]
        avg = d["cost"] / max(1, d["n"])
        lines.append(f"· {day}  {d['n']} 条  输入 {d['in']:,} 缓存 {d['cache']:,} 输出 {d['out']:,}  "
                     f"≈ {d['cost']:.2f} 元（每条 {avg:.3f} 元）")
        total_n += d["n"]
        total_cost += d["cost"]
    # 按用途分（她真说话的 vs 我调试的）
    per_kind = defaultdict(lambda: [0, 0.0])
    for r in data:
        if now - float(r.get("ts") or 0) > days * 86400:
            continue
        k = str(r.get("kind") or "?")
        cost = (int(r.get("in") or 0) / 1e6 * pr["in"]
                + int(r.get("cache") or 0) / 1e6 * pr["cache"]
                + int(r.get("out") or 0) / 1e6 * pr["out"])
        per_kind[k][0] += 1
        per_kind[k][1] += cost
    if per_kind:
        lines.append("")
        lines.append("按用途：")
        for k in sorted(per_kind):
            n, c = per_kind[k]
            lines.append(f"  {k:10} {n:4d} 条  ≈ {c:.2f} 元")

    if total_n:
        lines.append(f"合计 {total_n} 条 ≈ {total_cost:.2f} 元，平均每条 {total_cost / total_n:.3f} 元")
    return "\n".join(lines)


def write_report(days: int = 1) -> None:
    """把账单写进 reports，供每天看。"""
    try:
        d = Path(r"C:\bot\reports")
        d.mkdir(parents=True, exist_ok=True)
        txt = summary(days)
        (d / ("cost-" + time.strftime("%Y-%m-%d") + ".txt")).write_text(txt + "\n", encoding="utf-8")
    except Exception:
        pass


if __name__ == "__main__":
    import sys

    _d = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    print(summary(_d))
    write_report(_d)
