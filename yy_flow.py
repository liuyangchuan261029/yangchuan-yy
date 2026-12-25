"""合流（导入旧聊天）+ 事件溯源（这条记忆从哪来）。"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path

BASE = Path(r"C:\bot")
STREAM = BASE / "stream.jsonl"
DB = Path(r"C:\Users\user\.astrbot_launcher\instances\3811c59b-3360-47bc-bb3f-3db2f101f09d\core\data\plugin_data\astrbot_plugin_memory_brain\brain.db")

LINE_RE = re.compile(r"^\s*(?:(\d{4}[-/]\d{1,2}[-/]\d{1,2})\s*)?(\d{1,2}:\d{2}(?::\d{2})?)?\s*([^:：]{1,12})[:：]\s*(.+)$")


def _append(rec: dict) -> None:
    with STREAM.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def import_file(path: str, who_default: str = "爸爸") -> dict:
    """把导出的聊天文本灌进事件流（标记 ch=import，不直接进记忆）。"""
    p = Path(path)
    if not p.exists():
        return {"ok": False, "why": "no-file"}
    text = p.read_text(encoding="utf-8", errors="ignore")
    n = 0
    skipped = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = LINE_RE.match(line)
        if m:
            who = (m.group(3) or who_default).strip()
            body = (m.group(4) or "").strip()
        else:
            who, body = who_default, line
        if len(body) < 2:
            skipped += 1
            continue
        mine = who in ("她", "漾漾", "漾川", "bot", "我")
        _append({
            "ts": time.time(),
            "who": "她" if mine else who,
            "uid": "bot" if mine else "import",
            "gid": "",
            "ch": "import",
            "t": body[:200],
            "r": 1 if mine else 0,
        })
        n += 1
    return {"ok": True, "imported": n, "skipped": skipped, "file": p.name}


def _mem_meta(mid: int) -> dict:
    try:
        c = sqlite3.connect(str(DB), timeout=10)
        row = c.execute("select kind, text, meta, created_at from memories where id=?", (mid,)).fetchone()
        c.close()
        if not row:
            return {}
        return {"kind": row[0], "text": row[1], "meta": row[2], "created_at": row[3]}
    except Exception:
        return {}


def trace(keyword: str, limit: int = 8) -> str:
    """按关键词在事件流里找源头（她为什么记得这件事）。"""
    kw = str(keyword or "").strip()
    if not kw:
        return "要查什么？"
    hits = []
    try:
        lines = STREAM.read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return "事件流读不到"
    for ln in lines[-4000:]:
        if kw not in ln:
            continue
        try:
            d = json.loads(ln)
        except Exception:
            continue
        t = time.strftime("%m-%d %H:%M", time.localtime(float(d.get("ts") or 0)))
        who = str(d.get("who") or "?")
        body = str(d.get("t") or "")[:60]
        hits.append(f"{t} {who}：{body}")
    if not hits:
        return "事件流里没有这条"
    return "来源（最近几条）：\n" + "\n".join(hits[-limit:])


def recent_memories(n: int = 5) -> str:
    try:
        c = sqlite3.connect(str(DB), timeout=10)
        rows = c.execute(
            "select id, kind, text, created_at from memories where status is null or status not in ('archived','superseded') "
            "order by created_at desc limit ?",
            (n,),
        ).fetchall()
        c.close()
    except Exception:
        return ""
    out = []
    for r in rows:
        t = time.strftime("%m-%d %H:%M", time.localtime(float(r[3] or 0)))
        out.append(f"[{r[0]}] {t} {r[1]}：{str(r[2])[:60]}")
    return "\n".join(out)


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "import":
        print(import_file(sys.argv[2]))
    elif len(sys.argv) > 1 and sys.argv[1] == "trace":
        print(trace(" ".join(sys.argv[2:])))
    else:
        print(recent_memories())
