"""漾漾的心理层：激素、期望、预期。

- 激素：多巴胺（高兴）、皮质醇（压力）、催产素（亲近），事件驱动、随时间回落
- 期望：她现在想要什么（最多 3 条），被满足会高兴，久不满足会低落
- 预期：她猜"他接下来会怎么反应"，事后核对，猜错记一笔
"""

from __future__ import annotations

import json
import random
import re
import sys
import time
from pathlib import Path

BASE = Path(r"C:\bot")
STATE = BASE / "yy_psy.json"
sys.path.insert(0, str(BASE))

# 十种激素/递质：默认值（基线）与每小时回归速度
HORMONES = {
    "dopamine": (55.0, 6.0),
    "norepinephrine": (40.0, 10.0),
    "epinephrine": (10.0, 25.0),
    "serotonin": (60.0, 3.0),
    "endorphin": (45.0, 5.0),
    "oxytocin": (50.0, 2.0),
    "cortisol": (20.0, 10.0),
    "testosterone": (30.0, 4.0),
    "gaba": (50.0, 4.0),
    "melatonin": (10.0, 12.0),
}

PRAISE = ("乖", "可爱", "喜欢", "聪明", "好看", "厉害", "想你", "心疼", "宝贝", "好鱼")
HURT = ("笨", "蠢", "讨厌", "烦", "闭嘴", "滚", "别说了", "没用")
WANT_SEED = ("被摸头", "吃火锅", "出去玩", "被夸", "听爸爸唱歌", "晒太阳", "看新番")


def _load(_decay_it: bool = True) -> dict:
    d = {}
    try:
        d = json.loads(STATE.read_text(encoding="utf-8")) or {}
    except Exception:
        d = {}
    out = {k: v[0] for k, v in HORMONES.items()}
    # 褪黑素跟时间走：夜里高，白天低
    _h = int(time.strftime("%H"))
    out["melatonin"] = 60.0 if (_h >= 22 or _h < 6) else (30.0 if _h < 9 else 8.0)
    out["gaba"] = 55.0 if _h >= 22 or _h < 7 else 45.0
    out["wants"] = []
    out["predictions"] = []
    out["updated"] = time.time()
    out.update({k: v for k, v in d.items() if k in out})
    if _decay_it:
        try:
            for k in HORMONES:
                out[k] = max(0.0, min(100.0, float(out[k])))
                if out[k] >= 99.5:
                    out[k] = 92.0
                elif out[k] <= 0.5:
                    out[k] = 8.0
        except Exception:
            pass
    return out


def _save(d: dict) -> None:
    try:
        d["updated"] = time.time()
        STATE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


def _decay(d: dict) -> dict:
    hours = max(0.0, (time.time() - float(d.get("updated") or time.time())) / 3600.0)
    if hours <= 0:
        return d
    for k, (base, speed) in HORMONES.items():
        cur = float(d.get(k) or base)
        # 往基线靠，越快越接近
        move = min(1.0, hours * speed / 100.0)
        d[k] = max(0.0, min(100.0, cur + (base - cur) * move))
    return d


def _soft(cur: float, delta: float) -> float:
    """离满/离底越近，变化越小。"""
    if delta > 0:
        room = max(0.0, 100.0 - cur) / 100.0
        return cur + delta * (0.25 + 0.75 * room)
    return cur + delta * (0.25 + 0.75 * (cur / 100.0))


def bump(event: str, amount: float | None = None) -> dict:
    d = _decay(_load())
    a = amount
    if event == "praise":
        d["dopamine"] += a or 18
        d["cortisol"] = max(0.0, d["cortisol"] - 6)
        d["oxytocin"] += 6
    elif event == "hurt":
        d["cortisol"] += a or 22
        d["dopamine"] = max(0.0, d["dopamine"] - 10)
    elif event == "chat":
        d["oxytocin"] += a or 3
        d["dopamine"] += 2
    elif event == "ignored":
        d["cortisol"] += a or 8
        d["dopamine"] = max(0.0, d["dopamine"] - 4)
    elif event == "fulfilled":
        d["dopamine"] += a or 25
        d["oxytocin"] += 10
    elif event == "promise":
        d["oxytocin"] += a or 8
    elif event == "fail":
        d["cortisol"] += a or 12
        d["norepinephrine"] += 6
    elif event == "scare":          # 被吓一跳
        d["epinephrine"] += a or 35
        d["norepinephrine"] += a or 20
    elif event == "focus":          # 被点名、要她认真听
        d["norepinephrine"] += a or 15
    elif event == "play":           # 唱歌、玩得开心
        d["dopamine"] += a or 8
        d["endorphin"] += a or 6
    elif event == "hungry":         # 饿了
        d["cortisol"] += a or 9
        d["serotonin"] = max(0.0, d["serotonin"] - (a or 8))
        d["dopamine"] = max(0.0, d["dopamine"] - (a or 5))
    elif event == "food":           # 吃饱
        d["serotonin"] += a or 12
        d["endorphin"] += 8
        d["gaba"] += 10
    elif event == "sun":            # 晒太阳
        d["serotonin"] += a or 10
        d["endorphin"] += 6
    elif event == "warm":           # 被抱、被摸头
        d["oxytocin"] += a or 12
        d["endorphin"] += a or 10
    elif event == "compete":        # 被比较、被挑战
        d["testosterone"] += a or 15
        d["norepinephrine"] += 8
    elif event == "calm":           # 泡水、躺平
        d["gaba"] += a or 15
        d["cortisol"] = max(0.0, d["cortisol"] - 8)
    elif event == "night":          # 夜深了
        d["melatonin"] += a or 20
        d["gaba"] += 8
    for k in HORMONES:
        d[k] = max(0.0, min(100.0, float(d.get(k) or HORMONES[k][0])))
    # 长时间贴边就往中间拉一点，别钉死
    for k in HORMONES:
        if d[k] >= 99.5:
            d[k] = 96.0
        elif d[k] <= 0.5:
            d[k] = 4.0
    _save(d)
    return d


def feel_text() -> str:
    # 十激素版本（yy_emo 负责翻译），拿不到才用旧的
    try:
        import yy_emo as _E9

        _w = _E9.words()
        if _w:
            return _w
    except Exception:
        pass
    d = _decay(_load())
    _save(d)
    bits = []
    if d["dopamine"] > 70:
        bits.append("心里挺雀跃")
    elif d["dopamine"] < 35:
        bits.append("有点提不起劲")
    if d["cortisol"] > 60:
        bits.append("有点紧张、怕说错")
    if d["oxytocin"] > 75:
        bits.append("特别想黏着他")
    elif d["oxytocin"] < 35:
        bits.append("有点生分")
    return ("你现在" + "，".join(bits) + "。") if bits else ""


# ---------------- 期望 ----------------
def wants() -> list:
    d = _decay(_load())
    ws = [w for w in (d.get("wants") or []) if not w.get("done")]
    return ws[:3]


def add_want(what: str) -> None:
    d = _load()
    ws = [w for w in (d.get("wants") or []) if not w.get("done")]
    if any(w.get("what") == what for w in ws):
        return
    ws.append({"what": what[:20], "created": time.time(), "done": False})
    d["wants"] = ws[-3:]
    _save(d)


def refresh_wants(ask_fn=None) -> list:
    """没期望了就让她自己生一个（用模型问一次，没有就随机挑）。"""
    cur = wants()
    if cur:
        return cur
    what = ""
    if ask_fn:
        try:
            q = (
                "你现在最想要爸爸给你什么？只回一个短词：被摸头、吃火锅、出去玩、"
                "被夸、听爸爸唱歌、晒太阳、看新番，或者你自己想一个（五个字以内）。"
            )
            what = (ask_fn(q) or "").strip().strip("。！？ \"'")
        except Exception:
            what = ""
    if not what or len(what) > 8:
        what = random.choice(WANT_SEED)
    add_want(what)
    return wants()


def wants_text() -> str:
    ws = wants()
    if not ws:
        return ""
    return "你最近想要：" + "、".join(w.get("what") or "" for w in ws) + "。"


def check_fulfilled(text: str) -> str:
    """他说的话里如果满足了她想要的，记下来。"""
    ws = wants()
    if not ws:
        return ""
    d = _load()
    got = ""
    for w in d.get("wants") or []:
        if w.get("done"):
            continue
        what = str(w.get("what") or "")
        if not what:
            continue
        key = re.sub(r"[^\u4e00-\u9fa5]", "", what)[:3]
        if key and key in re.sub(r"[^\u4e00-\u9fa5]", "", text):
            w["done"] = True
            got = what
            break
    if got:
        _save(d)
        bump("fulfilled")
    return got


# ---------------- 预期 ----------------
def predict(guess: str, kind: str = "mood") -> None:
    d = _load()
    ps = [p for p in (d.get("predictions") or []) if not p.get("checked")][-3:]
    ps.append({"guess": guess[:40], "kind": kind, "at": time.time(), "checked": False})
    d["predictions"] = ps
    _save(d)


def check_prediction(his_text: str) -> str:
    """核对最近那条预期：他说的话里有没有打脸。"""
    d = _load()
    ps = [p for p in (d.get("predictions") or []) if not p.get("checked")]
    if not ps:
        return ""
    p = ps[-1]
    p["checked"] = True
    guess = str(p.get("guess") or "")
    bad = any(h in his_text for h in HURT)
    good = any(h in his_text for h in PRAISE)
    hit = ""
    if "会不高兴" in guess or "会凶" in guess:
        hit = "猜对了" if bad else "猜错了"
    elif "会夸" in guess or "会高兴" in guess:
        hit = "猜对了" if good else "猜错了"
    elif "会说下去" in guess:
        hit = "猜对了" if len(his_text) > 6 else "猜错了"
    if hit == "猜错了":
        bump("fail", 6)
    elif hit == "猜对了":
        bump("praise", 6)
    _save(d)
    return hit


def prediction_text() -> str:
    d = _load()
    ps = [p for p in (d.get("predictions") or []) if not p.get("checked")]
    if not ps:
        return ""
    return "你刚才猜：" + str(ps[-1].get("guess") or "") + "。"


def spec() -> str:
    """给提示词用的一小段。"""
    parts = [p for p in (feel_text(), wants_text(), prediction_text()) if p]
    return "\n".join(parts)
