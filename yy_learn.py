"""她自己挑：把看到的挑出一条变成"我学到的"，甚至写进自己的设定。"""

from __future__ import annotations

import json
import time
from pathlib import Path

BOT = Path(r"C:\bot")
LEARNED = BOT / "self" / "learned.jsonl"
PERSONA = BOT / "self" / "persona_add.md"


def _rows() -> list:
    if not LEARNED.exists():
        return []
    out = []
    for line in LEARNED.read_text(encoding="utf-8", errors="ignore").splitlines():
        try:
            out.append(json.loads(line))
        except Exception:
            continue
    return out


def _write(rows: list) -> None:
    LEARNED.parent.mkdir(parents=True, exist_ok=True)
    with LEARNED.open("w", encoding="utf-8") as fh:
        for r in rows[-40:]:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def learn(text: str, source: str = "") -> str:
    t = str(text or "").strip()
    if len(t) < 4:
        return "太短了，说清楚点"
    rows = _rows()
    rows.append({"at": time.time(), "text": t[:120], "source": source[:40], "on": False})
    _write(rows)
    return "记下了：" + t[:40]


def list_learned(n: int = 8) -> str:
    rows = _rows()
    if not rows:
        return "（还没学到什么）"
    out = []
    for i, r in enumerate(rows[-n:], 1):
        mark = "✓" if r.get("on") else "·"
        out.append(f"{mark} {i}. {r.get('text')}")
    return "\n".join(out)


def drop(kw: str) -> str:
    rows = _rows()
    keep = [r for r in rows if kw not in str(r.get("text"))]
    if len(keep) == len(rows):
        return "没对上哪一条"
    _write(keep)
    return f"删了 {len(rows) - len(keep)} 条"


def adopt(kw: str) -> str:
    """把某条"学到的"变成自己设定的一部分。"""
    rows = _rows()
    hit = None
    for r in rows:
        if kw in str(r.get("text")):
            hit = r
    if not hit:
        return "没对上哪一条（先用 learn list 看看）"
    line = str(hit.get("text"))[:80]
    PERSONA.parent.mkdir(parents=True, exist_ok=True)
    cur = []
    if PERSONA.exists():
        cur = [l for l in PERSONA.read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip()]
    cur.append("- " + line)
    cur = cur[-8:]  # 只留最近 8 条，别把人设写爆
    PERSONA.write_text("\n".join(cur) + "\n", encoding="utf-8")
    hit["on"] = True
    _write(rows)
    return "写进自己了：" + line[:40]


def persona_lines() -> list:
    if not PERSONA.exists():
        return []
    return [l.strip("- ").strip() for l in PERSONA.read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip()]


def recent(n: int = 3) -> list:
    rows = [r for r in _rows() if not r.get("on")]
    return [str(r.get("text"))[:60] for r in rows[-n:]]


if __name__ == "__main__":
    import sys

    a = sys.argv[1:]
    if not a:
        print(list_learned())
    elif a[0] == "add":
        print(learn(" ".join(a[1:])))
    elif a[0] == "adopt":
        print(adopt(" ".join(a[1:])))
    elif a[0] == "drop":
        print(drop(" ".join(a[1:])))
    else:
        print(list_learned())
