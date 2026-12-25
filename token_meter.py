"""自己直接调模型时用的计数器（不进 provider_stats 的那部分）。

每次调用后 add(input+output)，按天存。
"""

from __future__ import annotations

import json
import time
from pathlib import Path

F = Path(r"C:\bot\token_meter.json")


def _load() -> dict:
    try:
        d = json.loads(F.read_text(encoding="utf-8")) or {}
    except Exception:
        d = {}
    if d.get("date") != time.strftime("%Y-%m-%d"):
        d = {"date": time.strftime("%Y-%m-%d"), "n": 0}
    return d


def add(n: int) -> None:
    import os

    if os.environ.get("DSH_DEBUG"):
        return
    if not n or n <= 0:
        return
    d = _load()
    d["n"] = int(d.get("n") or 0) + int(n)
    try:
        F.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def today() -> int:
    return int(_load().get("n") or 0)


def estimate(sys_p: str, user_p: str, out: str) -> int:
    """没拿到 usage 时的粗估（中文大概 1 字 ≈ 1.6 token）。"""
    return int((len(sys_p or "") + len(user_p or "") + len(out or "")) / 1.6)


if __name__ == "__main__":
    print(json.dumps({"today": today()}, ensure_ascii=False))
