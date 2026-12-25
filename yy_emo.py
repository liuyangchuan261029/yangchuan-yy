"""情绪的四件上层：情绪词、情绪记忆、长期心境、共情。"""

from __future__ import annotations

import json
import time
from collections import deque
from pathlib import Path

import yy_horm as H
import yy_psy as P

BASE = Path(r"C:\bot")
MOOD_FILE = BASE / "yy_mood.json"
EVENTS = BASE / "yy_mood_events.jsonl"


def _load_mood() -> dict:
    try:
        return json.loads(MOOD_FILE.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _save_mood(d: dict) -> None:
    try:
        MOOD_FILE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


# ---------- ① 情绪词：用十个激素说人话 ----------
def words() -> str:
    d = P._load()
    g = lambda k: float(d.get(k) or 0)  # noqa: E731
    p = H.profile()
    hour = int(time.strftime("%H"))
    bits = []

    if p["sleepy"] >= 55:
        bits.append("困得脑子里像塞了棉花")
    elif hour >= 23 or hour < 6:
        bits.append("夜里人软，说话没力气")
    if p["alert"] >= 62:
        bits.append("神经提着，一点动静都听得见")
    if p["curious"] >= 58:
        bits.append("心里痒痒的，想弄明白点什么")
    elif p["curious"] <= 22:
        bits.append("什么都提不起劲")
    if p["close"] >= 68:
        bits.append("特别想挨着他")
    elif p["close"] <= 28:
        bits.append("有点生分，不太敢闹")
    if p["rival"] >= 60:
        bits.append("有点不服气，想顶一句")
    if p["relaxed"] >= 60:
        bits.append("整个人是松的")
    if g("cortisol") >= 70:
        bits.append("心里发紧，怕说错话")
    elif g("serotonin") <= 30:
        bits.append("底子有点灰，笑不太出来")
    if g("endorphin") >= 70:
        bits.append("舒服得想哼两句")
    return "，".join(bits) + "。" if bits else ""


# ---------- ② 情绪记忆：这次为什么变形 ----------
def note_event(why: str, before: dict, after: dict) -> None:
    """把"因为什么，哪个激素动了"记一笔。"""
    try:
        deltas = {k: round(after.get(k, 0) - before.get(k, 0), 1) for k in P.HORMONES}
        big = sorted(deltas.items(), key=lambda kv: -abs(kv[1]))[:3]
        if not big or abs(big[0][1]) < 5:
            return
        rec = {"ts": time.time(), "why": str(why)[:40], "deltas": dict(big)}
        with EVENTS.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def recent_events(n: int = 3) -> str:
    try:
        rows = EVENTS.read_text(encoding="utf-8", errors="ignore").splitlines()[-n:]
    except Exception:
        return ""
    out = []
    for line in rows:
        try:
            d = json.loads(line)
        except Exception:
            continue
        t = time.strftime("%m-%d %H:%M", time.localtime(float(d.get("ts") or 0)))
        k, v = (list((d.get("deltas") or {}).items()) or [("?", 0)])[0]
        out.append(f"{t} {d.get('why')}（{k}{'+' if v >= 0 else ''}{v}）")
    return "\n".join(out)


# ---------- ③ 长期心境：最近几天的底色 ----------
def bank_mood() -> None:
    """每天记一次六维状态，算最近三天的底色。"""
    d = _load_mood()
    day = time.strftime("%Y-%m-%d")
    p = H.profile()
    d.setdefault("daily", {})[day] = {k: round(v, 1) for k, v in p.items()}
    for k in sorted(d.get("daily") or {})[:-10]:
        (d.get("daily") or {}).pop(k, None)
    _save_mood(d)


def mood_line() -> str:
    d = _load_mood()
    daily = d.get("daily") or {}
    if not daily:
        return ""
    keys = sorted(daily)[-3:]
    vals = {k: sum(float(daily[day].get(k) or 0) for day in keys) / len(keys) for k in H.profile()}
    bits = []
    if vals["sleepy"] >= 50:
        bits.append("这几天一直没睡够")
    if vals["curious"] >= 50:
        bits.append("这几天心里活跃")
    elif vals["curious"] <= 25:
        bits.append("这几天蔫蔫的")
    if vals["close"] >= 60:
        bits.append("跟他一直贴着")
    if vals["rival"] >= 55:
        bits.append("这几天有点冲")
    if vals["relaxed"] >= 55:
        bits.append("整体是松的")
    return ("这几天：" + "，".join(bits) + "。") if bits else ""


# ---------- ④ 共情：他的情绪传给她 ----------
def empathy(his_text: str) -> str:
    t = str(his_text or "")
    if not t:
        return ""
    sad = ("累", "烦", "难受", "不开心", "压力", "哭", "崩", "难受死", "分手")
    happy = ("哈哈", "开心", "太好了", "成啦", "过了", "考完")
    if any(w in t for w in sad):
        before = {k: float(P._load().get(k) or 0) for k in P.HORMONES}
        P.bump("hurt", 10)
        after = {k: float(P._load().get(k) or 0) for k in P.HORMONES}
        note_event("他说了难受的事", before, after)
        return "（他这会儿情绪不好，你会跟着沉一点，说话轻些。）"
    if any(w in t for w in happy):
        before = {k: float(P._load().get(k) or 0) for k in P.HORMONES}
        P.bump("praise", 8)
        after = {k: float(P._load().get(k) or 0) for k in P.HORMONES}
        note_event("他心情好", before, after)
        return "（他心情不错，你会跟着轻快一点。）"
    return ""


if __name__ == "__main__":
    print("情绪词:", words())
    print("心境:", mood_line())
    print("共情:", empathy("今天好累啊"))
    print("最近事件:", recent_events(3))
