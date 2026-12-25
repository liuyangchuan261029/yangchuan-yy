"""记忆的衰减、归档、检索、加固。

- 衰减：越久没被想起越淡（艾宾浩斯），重要的事衰减慢
- 加固：每被取用一次就加深一点（间隔重复）
- 归档：淡到一定程度且很老的，移出常用池
"""

from __future__ import annotations

import math
import re
import sqlite3
import time
from pathlib import Path

DB = Path(r"C:\Users\user\.astrbot_launcher\instances\3811c59b-3360-47bc-bb3f-3db2f101f09d\core\data\plugin_data\astrbot_plugin_memory_brain\brain.db")


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(str(DB), timeout=10)
    c.row_factory = sqlite3.Row
    return c


def _clean(text: str) -> str:
    t = str(text or "")
    t = re.sub(r"\[MSG_ID:[^\]]*\]", "", t)
    t = re.sub(r"（[^）]{0,40}）", "", t)
    t = re.sub(r"\([^)]{0,40}\)", "", t)
    t = " ".join(t.split())
    return t.strip()


def strength(row: dict, now: float | None = None) -> float:
    """一条记忆现在的强度（0~1）。"""
    now = now or time.time()
    imp = float(row.get("importance") or 0.5)
    last = float(row.get("last_access") or row.get("created_at") or now)
    days = max(0.0, (now - last) / 86400.0)
    # 重要的事半衰期长：1 天到 21 天
    half = 1.0 + 20.0 * imp
    try:
        half *= 1.0 + 0.6 * min(1.0, abs(float(row.get("valence") or 0)))
    except Exception:
        pass
    decay = math.exp(-days * math.log(2) / half)
    boost = min(0.35, 0.06 * math.log(1 + int(row.get("access_count") or 0)))
    return max(0.0, min(1.0, imp * decay + boost))


SKIP_KINDS = ("intention",)
GOOD_KINDS = ("episode", "fact", "profile", "reflection", "relation")


def recall(query: str, limit: int = 6, kind_ok: tuple = ()) -> list:
    """按关键词取记忆，按强度排序，并顺手加固。"""
    if not query.strip():
        return []
    out = []
    try:
        with _conn() as c:
            seen = set()
            words = [w for w in query.replace("，", " ").replace("。", " ").split() if len(w) >= 2][:4]
            rows = []
            for w in words or [query[:8]]:
                try:
                    hit = c.execute(
                        "select id, kind, text, importance, created_at, last_access, access_count "
                        "from memories where status is null or status != 'archived' "
                        "and text like ? order by importance desc limit 30",
                        (f"%{w}%",),
                    ).fetchall()
                except Exception:
                    hit = []
                rows.extend(hit)
            scored = []
            for r in rows:
                if r["id"] in seen:
                    continue
                seen.add(r["id"])
                d = dict(r)
                if str(d.get("kind")) in SKIP_KINDS and not any(k in query for k in ("约定", "答应", "说好")):
                    continue
                sc = strength(d)
                if str(d.get("kind")) in GOOD_KINDS:
                    sc += 0.08
                scored.append((sc, d))
            scored.sort(key=lambda x: -x[0])
            for s, d in scored[:limit]:
                ct = _clean(d["text"])
                if len(ct) < 4:
                    continue
                out.append({"id": d["id"], "kind": d["kind"], "text": ct[:120], "strength": round(s, 2)})
                try:
                    c.execute(
                        "update memories set last_access=?, access_count=coalesce(access_count,0)+1, "
                        "importance=min(1.0, coalesce(importance,0.5)+0.03) where id=?",
                        (time.time(), d["id"]),
                    )
                except Exception:
                    pass
            c.commit()
    except Exception:
        return []
    return out


def decay_and_archive(archive_below: float = 0.12, older_than_days: float = 10.0) -> dict:
    """跑一遍衰减：太淡又太老的归档。返回统计。"""
    now = time.time()
    archived = 0
    total = 0
    try:
        with _conn() as c:
            rows = c.execute(
                "select id, kind, text, importance, created_at, last_access, access_count "
                "from memories where status is null or status != 'archived'"
            ).fetchall()
            for r in rows:
                total += 1
                d = dict(r)
                age_days = (now - float(d.get("created_at") or now)) / 86400.0
                if strength(d, now) < archive_below and age_days > older_than_days:
                    try:
                        c.execute("update memories set status='archived', archived_at=? where id=?", (now, d["id"]))
                        archived += 1
                    except Exception:
                        pass
            c.commit()
    except Exception as exc:
        return {"ok": False, "why": type(exc).__name__}
    return {"ok": True, "total": total, "archived": archived}


def stats() -> dict:
    try:
        with _conn() as c:
            total = c.execute("select count(*) from memories").fetchone()[0]
            arch = c.execute("select count(*) from memories where status='archived'").fetchone()[0]
            kinds = dict(c.execute("select kind, count(*) from memories group by kind").fetchall())
        return {"total": total, "archived": arch, "kinds": kinds}
    except Exception as exc:
        return {"ok": False, "why": type(exc).__name__}
