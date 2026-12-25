"""记忆系统补充：情境召回、时间轴、沉淀池、冲突裁决、镜检。

在 yy_mem.py 的基础上加：
- recall_ctx(query, recent)：带情境线索的召回
- timeline(days)：自传体时间轴
- stage(kind, text, source)：先沉淀，重复出现才转正
- resolve(kind, text)：矛盾时按来源可信度裁决
- checkup()：查重复/矛盾/坏行
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
import time
from difflib import SequenceMatcher
from pathlib import Path

DB = Path(r"C:\Users\user\.astrbot_launcher\instances\3811c59b-3360-47bc-bb3f-3db2f101f09d\core\data\plugin_data\astrbot_plugin_memory_brain\brain.db")

SOURCE_TRUST = {"owner": 1.0, "town": 0.8, "douyin": 0.7, "group": 0.55, "self": 0.6}


def conn() -> sqlite3.Connection:
    c = sqlite3.connect(str(DB), timeout=10)
    c.row_factory = sqlite3.Row
    return c


def ensure() -> None:
    with conn() as c:
        c.execute(
            "create table if not exists staging ("
            "id integer primary key autoincrement, kind text, text text, source text, "
            "seen integer default 1, first_seen real, last_seen real, status text default 'pending')"
        )
        c.commit()


def _clean(text: str) -> str:
    t = str(text or "")
    t = re.sub(r"\[MSG_ID:[^\]]*\]", "", t)
    t = re.sub(r"（[^）]{0,40}）", "", t)
    t = " ".join(t.split())
    return t.strip()


def _sim(a: str, b: str) -> float:
    return SequenceMatcher(None, _clean(a)[:80], _clean(b)[:80]).ratio()


def stage(kind: str, text: str, source: str = "owner", promote_at: int = 2) -> str:
    """先放沉淀池；同样的话出现够次数就转正。"""
    ensure()
    txt = _clean(text)
    if len(txt) < 4:
        return "too-short"
    with conn() as c:
        rows = c.execute("select id, text, seen from staging where status='pending' and kind=?", (kind,)).fetchall()
        for r in rows:
            if _sim(r["text"], txt) > 0.82:
                seen = int(r["seen"] or 1) + 1
                c.execute("update staging set seen=?, last_seen=?, text=? where id=?", (seen, time.time(), txt, r["id"]))
                c.commit()
                if seen >= promote_at:
                    c.execute("update staging set status='promoted' where id=?", (r["id"],))
                    c.commit()
                    _insert(kind, txt, source)
                    return "promoted"
                return "seen-again"
        c.execute(
            "insert into staging (kind, text, source, seen, first_seen, last_seen) values (?,?,?,1,?,?)",
            (kind, txt, source, time.time(), time.time()),
        )
        c.commit()
    return "staged"


def was_forgotten(text: str) -> bool:
    """遗忘防复学：已经归档/判过时/被取代的类似内容，不再当新记忆收回来。"""
    t = _clean(text)
    if len(t) < 6:
        return False
    try:
        with conn() as c:
            rows = c.execute(
                "select text from memories where status in ('archived','superseded','disputed') limit 3000"
            ).fetchall()
    except Exception:
        return False
    for r in rows:
        if _sim(r["text"], t) > 0.9:
            return True
    return False


def _insert(kind: str, text: str, source: str) -> None:
    if was_forgotten(text):
        return
    trust = SOURCE_TRUST.get(source, 0.6)
    try:
        with conn() as c:
            c.execute(
                "insert into memories (kind, text, importance, valence, arousal, created_at, last_access, "
                "access_count, source, status, visibility) values (?,?,?,0,0,?,?,0,?,'active','private')",
                (kind, text[:500], min(1.0, 0.4 + 0.5 * trust), time.time(), time.time(), source),
            )
            c.commit()
    except Exception:
        pass


def resolve(kind: str, text: str, source: str = "owner") -> str:
    """和已有记忆冲突时，按来源可信度 + 新近度裁决。"""
    txt = _clean(text)
    if len(txt) < 6:
        return "skip"
    try:
        with conn() as c:
            rows = c.execute(
                "select id, text, source, created_at, importance from memories "
                "where kind=? and (status is null or status!='archived') order by created_at desc limit 60",
                (kind,),
            ).fetchall()
    except Exception:
        return "skip"
    for r in rows:
        s = _sim(r["text"], txt)
        if s < 0.72:
            continue
        old_trust = SOURCE_TRUST.get(str(r["source"] or "owner"), 0.6)
        new_trust = SOURCE_TRUST.get(source, 0.6)
        if new_trust + 0.05 >= old_trust:
            try:
                with conn() as c:
                    c.execute("update memories set status='disputed' where id=?", (r["id"],))
                    c.commit()
            except Exception:
                pass
            _insert(kind, txt, source)
            return "marked-old-disputed"
        return "kept-old"
    return "no-conflict"


def fuzzy_hint(query: str) -> str:
    """没有确切命中时，给一个“有点熟/记不清”的提示——不许编细节。"""
    q = _clean(query)
    if len(q) < 4:
        return ""
    qb = {q[i:i + 2] for i in range(len(q) - 1)}
    if not qb:
        return ""
    best = 0.0
    bt = ""
    try:
        with conn() as c:
            rows = c.execute(
                "select text from memories where status is null or status not in ('archived','superseded','disputed') limit 600"
            ).fetchall()
    except Exception:
        return ""
    for r in rows:
        tt = _clean(r["text"])
        tb = {tt[i:i + 2] for i in range(len(tt) - 1)}
        if not tb:
            continue
        ov = len(qb & tb) / len(qb)
        if ov > best:
            best, bt = ov, tt
    if best >= 0.45:
        return "（你隐约记得有这件事，但细节记不清了：大概和「" + bt[:24] + "」有关——记不清就说记不清，别补细节）"
    if best >= 0.25:
        return "（这话有点熟，但想不清是哪一次）"
    return ""


def recall_ctx(query: str, recent: str = "", limit: int = 5) -> list:
    """带情境线索的召回：他这句话 + 最近在聊什么，一起当线索。"""
    q = (query or "").strip()
    ctx = (recent or "").strip()
    segs = [w for w in re.split(r"[\s，。！？,.!?]+", q + " " + ctx) if len(w) >= 2][:8]
    bigr = []
    for seg in segs:
        for i in range(len(seg) - 1):
            bigr.append(seg[i:i + 2])
    words = list(dict.fromkeys(segs + bigr))[:24]
    if not words:
        return []
    try:
        with conn() as c:
            rows = c.execute(
                "select id, kind, text, importance, created_at, last_access, access_count, source, status "
                "from memories where kind != 'intention' and (status is null or status not in ('archived','superseded')) limit 400"
            ).fetchall()
    except Exception:
        return []
    now = time.time()
    scored = []
    for r in rows:
        d = dict(r)
        txt = _clean(d["text"])
        if len(txt) < 4:
            continue
        hit = sum(1 for w in words if w in txt)
        if not hit:
            continue
        imp = float(d.get("importance") or 0.5)
        days = max(0.0, (now - float(d.get("last_access") or d.get("created_at") or now)) / 86400.0)
        fresh = math.exp(-days / (1.0 + 20.0 * imp))
        sc = 0.45 * min(1.0, hit / 3.0) + 0.35 * imp + 0.2 * fresh
        scored.append((sc, txt, d["kind"], d.get("source", ""), d.get("created_at") or 0, str(d.get("status") or "")))
    scored.sort(key=lambda x: -x[0])
    out = []
    for item in scored[:limit]:
        sc, txt, kind = item[0], item[1], item[2]
        src = item[3] if len(item) > 3 else ""
        ca = item[4] if len(item) > 4 else 0
        st = item[5] if len(item) > 5 else ""
        out.append({"kind": kind, "text": ("（可能过时）" if st == "disputed" else "") + txt[:120],
                    "score": round(sc, 2), "status": st,
                    "source": src, "date": time.strftime("%m-%d", time.localtime(float(ca or 0)))})
    return out


def timeline(days: int = 7, limit: int = 12) -> str:
    """自传体时间轴：这几天发生过什么（按天）。"""
    since = time.time() - days * 86400
    try:
        with conn() as c:
            rows = c.execute(
                "select kind, text, created_at from memories "
                "where created_at > ? and (status is null or status not in ('archived','superseded')) "
                "and kind in ('fact','relation') order by created_at asc limit 200",
                (since,),
            ).fetchall()
    except Exception:
        return ""
    by_day: dict[str, list] = {}
    for r in rows:
        day = time.strftime("%m-%d", time.localtime(float(r["created_at"] or 0)))
        by_day.setdefault(day, []).append(_clean(r["text"])[:48])
    lines = []
    for day in sorted(by_day):
        items = by_day[day][:3]
        lines.append(day + "：" + "；".join(items))
    return "\n".join(lines[-limit:])


def checkup() -> dict:
    """镜检：重复、矛盾、坏行。"""
    ensure()
    dups = 0
    bad = 0
    merged = 0
    try:
        with conn() as c:
            rows = c.execute("select id, kind, text from memories where status is null or status not in ('archived','superseded')").fetchall()
            seen: list = []
            for r in rows:
                t = _clean(r["text"])
                if len(t) < 3:
                    bad += 1
                    continue
                dup_id = None
                for sid, stext in seen:
                    if _sim(stext, t) > 0.93:
                        dup_id = sid
                        break
                if dup_id:
                    dups += 1
                    try:
                        c.execute("update memories set status='archived', archived_at=? where id=?", (time.time(), r["id"]))
                        merged += 1
                    except Exception:
                        pass
                else:
                    seen.append((r["id"], t))
            pend = c.execute("select count(*) from staging where status='pending'").fetchone()[0]
            c.commit()
    except Exception as exc:
        return {"ok": False, "why": type(exc).__name__}
    return {"ok": True, "dups_removed": merged, "pending": pend}
