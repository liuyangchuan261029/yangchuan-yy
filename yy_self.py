"""自我与关系：情绪粒度、稳态负荷、关系水位、约定、年轮/流年。"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

BASE = Path(r"C:\bot")
SELF = BASE / "yy_self.json"
PROMISES = BASE / "yy_promises.json"
DB = Path(r"C:\Users\user\.astrbot_launcher\instances\3811c59b-3360-47bc-bb3f-3db2f101f09d\core\data\plugin_data\astrbot_plugin_memory_brain\brain.db")

LEVELS = [
    (0, "陌生人", "还客气着"),
    (50, "认得", "知道是谁，会应一声"),
    (300, "熟", "会主动搭话，会撒娇"),
    (1200, "亲近", "他一走就惦记"),
    (4000, "离不开", "他不在这天就空"),
]


def _load() -> dict:
    try:
        return json.loads(SELF.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _save(d: dict) -> None:
    try:
        SELF.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


# ---------- 情绪粒度 ----------
def emotion_words(dop: float, cor: float, oxy: float, hour: int) -> str:
    """把三个数值翻译成具体的情绪词（有粒度，不是"雀跃"一个词打天下）。"""
    parts = []
    if dop >= 75 and oxy >= 70:
        parts.append("心里亮堂堂的，有点雀跃")
    elif dop >= 75:
        parts.append("有点上头，话会比平时多")
    elif dop >= 55:
        parts.append("还算有精神")
    elif dop >= 35:
        parts.append("平平的，不急不躁")
    else:
        parts.append("提不起劲，有点蔫")

    if cor >= 70:
        parts.append("心里发紧，容易多想")
    elif cor >= 50:
        parts.append("有点悬着，怕说错话")
    elif cor <= 15:
        parts.append("松下来了")

    if oxy >= 80:
        parts.append("特别想挨着他")
    elif oxy >= 60:
        parts.append("跟他待着舒服")
    elif oxy <= 30:
        parts.append("有点生分，不太敢闹")

    if 0 <= hour < 6:
        parts.append("这个点本来就困")
    elif 6 <= hour < 9:
        parts.append("刚醒，还没完全开机")
    elif 13 <= hour < 15:
        parts.append("午后有点犯懒")
    elif 22 <= hour < 24:
        parts.append("晚上容易软下来")

    return "，".join(parts) + "。"


# ---------- 稳态负荷（累积累到什么样）----------
def bank_stress(cor: float) -> str:
    d = _load()
    day = time.strftime("%Y-%m-%d")
    daily = d.get("daily") or {}
    rec = daily.get(day) or {"max": 0, "n": 0}
    rec["max"] = max(float(rec.get("max") or 0), cor)
    rec["n"] = int(rec.get("n") or 0) + 1
    daily[day] = rec
    # 只留最近 14 天
    for k in sorted(daily)[:-14]:
        daily.pop(k, None)
    d["daily"] = daily
    _save(d)
    vals = [float(v.get("max") or 0) for v in daily.values()]
    if not vals:
        return ""
    avg = sum(vals) / len(vals)
    if avg >= 55:
        return "这阵子一直绷着，累是积在里面的。"
    if avg >= 35:
        return "最近有点耗，缓过来需要时间。"
    return ""


def stress_load() -> float:
    d = _load()
    vals = [float(v.get("max") or 0) for v in (d.get("daily") or {}).values()]
    return round(sum(vals) / len(vals), 1) if vals else 0.0


# ---------- 关系水位 ----------
def level(msgs: int, days: int, oxy: float) -> str:
    score = msgs * 0.6 + days * 8 + max(0.0, oxy - 40) * 6
    cur = LEVELS[0]
    for th, name, desc in LEVELS:
        if score >= th:
            cur = (th, name, desc)
    nxt = next((x for x in LEVELS if x[0] > cur[0]), None)
    tail = f"，离「{nxt[1]}」还有点路" if nxt else ""
    return f"你跟他：{cur[1]}（{cur[2]}{tail}）。"


# ---------- 约定（回响）----------
def _pl() -> list:
    try:
        return json.loads(PROMISES.read_text(encoding="utf-8")) or []
    except Exception:
        return []


def _psave(items: list) -> None:
    try:
        PROMISES.write_text(json.dumps(items[-50:], ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


def promise_add(text: str, due_days: float = 3.0, who: str = "爸爸") -> str:
    items = _pl()
    txt = str(text or "").strip()[:100]
    if len(txt) < 3:
        return "too-short"
    for it in items:
        if it.get("text") == txt and not it.get("done"):
            return "exists"
    _due = 0.0
    try:
        import yy_promise as _P

        _due = _P._parse_time(txt)
    except Exception:
        _due = 0.0
    items.append({"text": txt, "who": who, "at": time.time(), "due": _due, "done": False})
    _psave(items)
    return "added"


def promises_due(days: float = 3.0) -> list:
    """超过几天还没兑现的（用来提醒她，不是作废）。"""
    now = time.time()
    return [it for it in _pl() if not it.get("done") and (now - float(it.get("at") or now)) >= days * 86400]


def promise_text() -> str:
    items = [it for it in _pl() if not it.get("done")]
    if not items:
        return ""
    lines = []
    for it in items[-4:]:
        days = max(0, int((time.time() - float(it.get("at") or time.time())) / 86400))
        lines.append("- " + str(it.get("text"))[:60] + "（记了 %d 天，别忘了）" % days)
    return "你答应过他的（没做到就一直记着）：\n" + "\n".join(lines)


def promise_done(keyword: str) -> int:
    items = _pl()
    n = 0
    for it in items:
        if not it.get("done") and keyword and keyword in str(it.get("text")):
            it["done"] = True
            n += 1
    if n:
        _psave(items)
    return n


# ---------- 年轮 / 流年 ----------
def _db_rows(kind: str, limit: int = 200) -> list:
    try:
        c = sqlite3.connect(str(DB), timeout=10)
        rows = c.execute(
            "select text, created_at from memories where kind=? and (status is null or status not in ('archived','superseded')) "
            "order by created_at desc limit ?",
            (kind, limit),
        ).fetchall()
        c.close()
        return rows
    except Exception:
        return []


def month_key() -> str:
    return time.strftime("%Y-%m")


def need_month_summary() -> bool:
    d = _load()
    return str(d.get("month") or "") != month_key()


def save_month_summary(text: str) -> None:
    d = _load()
    d["month"] = month_key()
    _save(d)
    try:
        c = sqlite3.connect(str(DB), timeout=10)
        c.execute(
            "insert into memories (kind, text, importance, valence, arousal, created_at, last_access, access_count, source, status, visibility) "
            "values ('yearring', ?, 0.9, 0, 0, ?, ?, 0, 'self', 'active', 'private')",
            (text[:800], time.time(), time.time()),
        )
        c.commit()
        c.close()
    except Exception:
        pass


def last_yearring() -> str:
    rows = _db_rows("yearring", 1)
    return str(rows[0][0]) if rows else ""
