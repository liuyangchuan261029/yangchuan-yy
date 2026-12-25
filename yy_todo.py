"""她自己的待办：自己想做的事，自己记、自己做、自己划掉。"""

from __future__ import annotations

import json
import time
from pathlib import Path

FILE = Path(r"C:\bot\self\todo.jsonl")


def _rows() -> list:
    try:
        out = []
        for line in FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line:
                out.append(json.loads(line))
        return out
    except Exception:
        return []


def _save(rows: list) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with FILE.open("w", encoding="utf-8") as fh:
        for r in rows[-80:]:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def add(text: str) -> str:
    t = str(text or "").strip()[:120]
    if len(t) < 2:
        return "太短了"
    rows = _rows()
    for r in rows:
        if not r.get("done") and r.get("text") == t:
            return "已经记着了"
    rows.append({"text": t, "at": time.time(), "done": False})
    _save(rows)
    return "记下了"


def list_open(limit: int = 6) -> list:
    return [r for r in _rows() if not r.get("done")][-limit:]


def done(keyword: str) -> int:
    rows = _rows()
    n = 0
    for r in rows:
        if not r.get("done") and keyword and keyword in str(r.get("text")):
            r["done"] = True
            n += 1
    if n:
        _save(rows)
    return n


def text(limit: int = 6) -> str:
    items = list_open(limit)
    if not items:
        return ""
    return "你自己记着想做的事：\n" + "\n".join(
        "- " + str(i.get("text"))[:40] + "（第%d天）" % max(1, int((time.time() - float(i.get("at") or time.time())) / 86400) + 1)
        for i in items
    )
