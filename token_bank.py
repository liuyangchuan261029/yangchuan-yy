"""她的 token 额度池（事件式，边吃边睡边到账）。

规则：
  吃一顿        +100,000   要 20 分钟，吃完才到账
  中午小睡      +100,000   半小时，睡完到账
  晚上睡觉      +150,000/小时  一小时到账一次
  次数          不限（总额封顶 500 万）
额度就是她的精力：额度低就累，补给后就精神。
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

BANK = Path(r"C:\bot\token_bank.json")

DB = Path(
    r"C:\Users\user\.astrbot_launcher\instances"
    r"\3811c59b-3360-47bc-bb3f-3db2f101f09d\core\data\data_v4.db"
)

EAT_GRANT = 300_000    # 吃一顿 30 万
EAT_MINUTES = 20
NAP_GRANT = 100_000
NAP_MINUTES = 30
SLEEP_GRANT_CAP = 1_500_000   # 一次睡觉最多结算 150 万，到顶就自己醒
SLEEP_PER_HOUR = 100_000      # 前两小时
SLEEP_PER_HOUR_LATE = 150_000  # 之后每小时
SLEEP_MAX_HOURS = 12
SLEEP_PER_HOUR_EASY = 50_000    # 不困却去睡：前两小时
SLEEP_PER_HOUR_EASY_LATE = 100_000  # 不困却去睡：之后

HARD_CAP = 2_000_000   # 上限 200 万
STAMINA_SCALE = 1_500_000


def _today() -> str:
    return time.strftime("%Y-%m-%d")


def _meter_today() -> int:
    import os

    if os.environ.get("DSH_DEBUG"):
        return 0
    try:
        import sys as _s5

        if r"C:\bot" not in _s5.path:
            _s5.path.insert(0, r"C:\bot")
        import token_meter as _tm5

        return _tm5.today()
    except Exception:
        return 0


def used_today() -> int:
    # provider_stats（AstrBot 记的）+ meter（她直连的部分）
    try:
        start = time.strftime("%Y-%m-%d 00:00:00")
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=3)
        try:
            row = con.execute(
                "select coalesce(sum(token_input_other+token_input_cached+token_output),0) "
                "from provider_stats where created_at >= ?",
                (start,),
            ).fetchone()
            return int(row[0] or 0) + _meter_today()
        finally:
            con.close()
    except Exception:
        return _meter_today()


def _used_provider_only() -> int:
    try:
        start = time.strftime("%Y-%m-%d 00:00:00")
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=3)
        try:
            row = con.execute(
                "select coalesce(sum(token_input_other+token_input_cached+token_output),0) "
                "from provider_stats where created_at >= ?",
                (start,),
            ).fetchone()
            return int(row[0] or 0) + _meter_today()
        finally:
            con.close()
    except Exception:
        return _meter_today()


def _load() -> dict:
    try:
        d = json.loads(BANK.read_text(encoding="utf-8")) or {}
    except Exception:
        d = {}
    if d.get("date") != _today():
        # 跨天不清空：先看昨天收盘还剩多少（快照文件），带过来
        _old = d
        _carry = 0
        try:
            _snap = Path(r"C:\bot\bank_snapshot.json")
            if _snap.exists():
                _sd = json.loads(_snap.read_text(encoding="utf-8")) or {}
                if _sd.get("date") != _today():
                    _carry = max(0, int(_sd.get("left") or 0))
        except Exception:
            _carry = 0
        _carry = min(_carry, 500_000)   # 跨天最多带 50 万
        d = {
            "date": _today(),
            "granted": used_today() + _carry,  # 起步不给，跨天最多带 50 万
            "eat": 0,
            "nap": 0,
            "sleep_hours": 0,
            "eating_until": 0,
            "pending_eat": 0,
            "sleeping_until": 0,
            "sleep_start": 0,
            "sleep_paid_hours": 0,
            "wake_pings": 0,
            "satiety": 0.75,
            "satiety_at": time.time(),
            "log": [{"at": time.time(), "why": f"新的一天（带入昨天剩下的 {_carry}）", "n": _carry}],
        }
        # 跨零点还睡着的，别把这一觉截断在午夜：睡的那几项原样带过来
        for _k in ("sleeping_until", "sleep_start", "sleep_paid_hours", "sleep_granted",
                   "sleep_plan", "sleep_tired", "sleep_hours"):
            if _old.get(_k):
                d[_k] = _old[_k]
        _save(d)
    d.setdefault("log", [])
    return d


def _save(d: dict) -> None:
    BANK.parent.mkdir(parents=True, exist_ok=True)
    d["log"] = (d.get("log") or [])[-40:]
    if int(d.get("granted") or 0) > HARD_CAP:
        d["granted"] = HARD_CAP
    BANK.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def _grant(d: dict, why: str, n: int) -> None:
    d["granted"] = min(HARD_CAP, int(d.get("granted") or 0) + int(n))
    d["last_event"] = time.time()
    d.setdefault("log", []).append({"at": time.time(), "why": why, "n": int(n)})
    _save(d)


# ---------- 吃饭 ----------
MEAL_WINDOWS = [(7, 9), (11, 14), (17, 20)]   # 早/午/晚 饭点


def meal_window() -> bool:
    hour = time.localtime().tm_hour
    return any(a <= hour < b for a, b in MEAL_WINDOWS)


def eat(force: bool = False) -> dict:
    d = _load()
    # 饿了就能吃，不再卡饭点（只有"不饿"才拦）

    if sleeping_left() > 0 or nap_left() > 0:
        return {"ok": False, "reason": "睡着/打盹中，吃不下去"}
    if float(d.get("eating_until") or 0) > time.time():
        left_min = int((float(d["eating_until"]) - time.time()) / 60)
        return {"ok": False, "reason": f"还在吃，大概还有 {left_min} 分钟"}
    d["eat"] = int(d.get("eat") or 0) + 1
    d["eating_until"] = time.time() + EAT_MINUTES * 60
    d["pending_eat"] = int(d.get("pending_eat") or 0) + EAT_GRANT
    _save(d)
    return {"ok": True, "minutes": EAT_MINUTES, "count": d["eat"], "grant": EAT_GRANT}


def eating_left() -> int:
    d = _load()
    left_s = float(d.get("eating_until") or 0) - time.time()
    return max(0, int(left_s / 60)) if left_s > 0 else 0


# ---------- 小睡 ----------
def nap() -> dict:
    if eating_left() > 0:
        return {"ok": False, "reason": "正吃着饭，睡不下"}
    d = _load()
    d["nap"] = int(d.get("nap") or 0) + 1
    d["nap_until"] = time.time() + NAP_MINUTES * 60
    d["pending_nap"] = int(d.get("pending_nap") or 0) + NAP_GRANT
    _save(d)
    return {"ok": True, "minutes": NAP_MINUTES, "grant": NAP_GRANT}


def nap_left() -> int:
    d = _load()
    left_s = float(d.get("nap_until") or 0) - time.time()
    return max(0, int(left_s / 60)) if left_s > 0 else 0


# ---------- 睡觉（按小时到账）----------
def sleep(hours: float, tired: bool = True) -> dict:
    d = _load()
    now = time.time()
    if float(d.get("sleeping_until") or 0) > now:
        left_min = int((float(d["sleeping_until"]) - now) / 60)
        return {"ok": False, "reason": f"还在睡，大概还有 {left_min} 分钟"}
    if eating_left() > 0:
        return {"ok": False, "reason": "正吃着饭，睡不下"}
    h = max(0.5, min(float(hours), SLEEP_MAX_HOURS))
    _lt = time.localtime()
    _hr = _lt.tm_hour
    _hm = _hr + _lt.tm_min / 60.0
    # 白天（7~20:00）只能小睡；晚上八点后说去睡，就按晚觉睡到早上
    if 7 <= _hm < 20.0:
        h = min(h, 1.5)
    else:
        # 20:00 以后、或凌晨：睡到早上随机一个点（6:00~9:00 之间）
        import random as _rnd

        _wake = _rnd.uniform(6.0, 9.0)
        _until = _wake if _hm < _wake else 24 + _wake
        _long = max(5.0, min(11.0, _until - _hm))
        h = max(h, _long)
    # 睡晚觉不再清空昨天的余额（按用户要求保留）
    if False:
        d["granted"] = used_today()
        d.setdefault("log", []).append({"at": time.time(), "why": "睡晚觉，清掉没用完的额度", "n": 0})
        _save(d)
    d["sleep_start"] = now
    d["sleeping_until"] = now + h * 3600
    d["sleep_paid_hours"] = 0
    d["sleep_granted"] = 0
    d["sleep_plan"] = h
    d["sleep_tired"] = bool(tired)
    d["sleep_hours"] = float(d.get("sleep_hours") or 0) + h
    _save(d)
    return {"ok": True, "hours": h, "per_hour": SLEEP_PER_HOUR}


def sleeping_left() -> int:
    d = _load()
    left_s = float(d.get("sleeping_until") or 0) - time.time()
    return max(0, int(left_s / 60)) if left_s > 0 else 0


def settle() -> dict:
    """把已经结束的吃饭/小睡结算掉；睡觉按整小时逐笔到账。"""
    d = _load()
    now = time.time()
    changed = False

    if d.get("pending_eat") and float(d.get("eating_until") or 0) <= now:
        n = int(d.get("pending_eat") or 0)
        d["pending_eat"] = 0
        d["eating_until"] = 0
        _grant(d, "吃完饭了", n)
        # 直接改内存里的 d，别用 _set_satiety（会被后面的 _save 覆盖）
        _sat_now = satiety()
        d["satiety"] = max(0.0, min(1.0, _sat_now + 0.55))
        d["satiety_at"] = time.time()
        changed = True

    if d.get("pending_nap") and float(d.get("nap_until") or 0) <= now:
        n = int(d.get("pending_nap") or 0)
        d["pending_nap"] = 0
        d["nap_until"] = 0
        _grant(d, "小睡醒了", n)
        changed = True

    start = float(d.get("sleep_start") or 0)
    if start and float(d.get("sleeping_until") or 0) > 0:
        paid = int(d.get("sleep_paid_hours") or 0)
        elapsed_h = (now - start) / 3600.0
        plan = max(1, int(round(float(d.get("sleep_plan") or 1))))
        # 一次最多结算一小时，保证"一小时给一小时的账"
        due = min(int(elapsed_h), plan, paid + 1)
        if due > paid:
            got = int(d.get("sleep_granted") or 0)
            for i in range(paid, due):
                if got >= SLEEP_GRANT_CAP:
                    break
                if bool(d.get("sleep_tired", True)):
                    rate = SLEEP_PER_HOUR if i < 2 else SLEEP_PER_HOUR_LATE
                else:
                    rate = SLEEP_PER_HOUR_EASY if i < 2 else SLEEP_PER_HOUR_EASY_LATE
                rate = min(rate, SLEEP_GRANT_CAP - got)
                _grant(d, f"睡满第 {i + 1} 小时", rate)
                got += rate
                d["sleep_granted"] = got
            d["sleep_paid_hours"] = due
            if got >= SLEEP_GRANT_CAP:
                d["sleeping_until"] = 0
                d["sleep_start"] = 0
                d.setdefault("log", []).append({"at": time.time(), "why": "睡饱了，自己醒", "n": 0})
            changed = True
        if now >= float(d["sleeping_until"]):
            d["sleep_start"] = 0
            d["sleeping_until"] = 0
            d["awake_at"] = time.time()   # 醒来重新计精力
            changed = True

    if changed:
        _save(d)
    return {"settled": changed}


# ---------- 对外 ----------
def left() -> int:
    settle()
    d = _load()
    v = max(0, int(d.get("granted") or 0) - used_today())
    try:
        import json as _js

        Path(r"C:\bot\bank_snapshot.json").write_text(
            _js.dumps({"date": _today(), "left": v, "at": time.time()}, ensure_ascii=False),
            encoding="utf-8")
    except Exception:
        pass
    return v


def stamina() -> float:
    """精力 = 剩余额度/150万，再按醒着的时间自然消耗。"""
    v = max(0.0, min(1.0, left() / STAMINA_SCALE))
    try:
        d = _load()
        if int(d.get("sleeping_until") or 0) > time.time():
            return v   # 睡着不掉
        at = float(d.get("awake_at") or 0)
        if not at:
            at = time.time()
            d["awake_at"] = at
            _save(d)
            return v
        hours = max(0.0, (time.time() - at) / 3600.0)
        if hours > 12:  # 醒太久没记录，按刚醒来算
            d["awake_at"] = time.time()
            _save(d)
            return v
        hours = min(hours, 6.0)
        v = max(0.0, v - hours * 0.05)   # 醒着每小时 -0.05
        # 晚上 22 点后额外犯困：夜里醒着的小时数 × 0.12
        try:
            _lt = time.localtime()
            _h = _lt.hour
            if _h >= 22 or _h < 6:
                # 今晚 22 点（或昨晚 22 点）到现在
                _night_start = time.mktime((_lt.tm_year, _lt.tm_mon, _lt.tm_mday,
                                            22, 0, 0, 0, 0, -1))
                if _h < 6:
                    _night_start -= 86400
                _from = max(at, _night_start)
                _nh = max(0.0, (time.time() - _from) / 3600.0)
                v = max(0.0, v - _nh * 0.12)
        except Exception:
            pass
    except Exception:
        pass
    return max(0.0, min(1.0, v))


def describe() -> str:
    v = stamina()
    if v < 0.08:
        return "几乎没力气，只想睡"
    if v < 0.2:
        return "很累，说话断断续续"
    if v < 0.4:
        return "有点累，懒得动"
    if v < 0.7:
        return "还行"
    return "挺有精神的"


def daze_hint() -> str:
    v = stamina()
    if v < 0.08:
        return "你几乎睡着了：最多三五个字，或者只哼一声"
    if v < 0.2:
        return "你越来越困：句子很短、断断续续，别展开"
    if v < 0.4:
        return "你有点迷糊（像蒙了层水汽）：话短，反应慢半拍"
    return ""


def can_rest() -> bool:
    d = _load()
    now = time.time()
    if float(d.get("eating_until") or 0) > now or float(d.get("sleeping_until") or 0) > now:
        return False
    return True


def state() -> dict:
    settle()
    d = _load()
    return {
        "date": d.get("date"),
        "granted": int(d.get("granted") or 0),
        "used": used_today(),
        "left": left(),
        "stamina": round(stamina(), 3),
        "desc": describe(),
        "eat": int(d.get("eat") or 0),
        "nap": int(d.get("nap") or 0),
        "sleep_hours": d.get("sleep_hours") or 0,
        "eating_left": eating_left(),
        "nap_left": nap_left(),
        "sleeping_left": sleeping_left(),
        "sleep_plan": float(d.get("sleep_plan") or 0),
        "wake_pings": int(d.get("wake_pings") or 0),
        "sleep_paid_hours": int(d.get("sleep_paid_hours") or 0),
        "satiety": round(satiety(), 3),
        "satiety_desc": satiety_desc(),
        "skills": skills(),
        "activity": (activity() or {}).get("name", ""),
        "activity_left": (activity() or {}).get("left", 0),
        "log": (d.get("log") or [])[-5:],
    }


if __name__ == "__main__":
    print(json.dumps(state(), ensure_ascii=False, indent=1))

WAKE_PINGS = 15


def ping() -> dict:
    """睡觉时被找了一次；超过 15 次就被吵醒。"""
    d = _load()
    if float(d.get("sleeping_until") or 0) <= time.time():
        return {"sleeping": False}
    n = int(d.get("wake_pings") or 0) + 1
    d["wake_pings"] = n
    _save(d)
    if n > WAKE_PINGS:
        return wake()
    return {"sleeping": True, "pings": n, "left": max(0, WAKE_PINGS + 1 - n)}


def wake() -> dict:
    """被吵醒：结束睡觉，保留已经到账的部分。"""
    d = _load()
    if float(d.get("sleeping_until") or 0) <= time.time():
        return {"ok": False, "reason": "本来就没在睡"}
    settle()
    d = _load()
    d["sleeping_until"] = 0
    d["sleep_start"] = 0
    d["sleep_paid_hours"] = 0
    d["wake_pings"] = 0
    d.setdefault("log", []).append({"at": time.time(), "why": "被吵醒了", "n": 0})
    _save(d)
    return {"ok": True, "woke": True}

def mute() -> int:
    """睡觉时群里说的话：只计数，不说话。"""
    d = _load()
    n = int(d.get("muted") or 0) + 1
    d["muted"] = n
    _save(d)
    return n


def take_muted() -> int:
    """把睡着期间攒下的群聊条数取出来并清零。"""
    d = _load()
    n = int(d.get("muted") or 0)
    if n:
        d["muted"] = 0
        _save(d)
    return n

# ---------- 饱腹感 ----------
SATIETY_DECAY_PER_HOUR = 0.09   # 每小时饿一点
_SAT_AT = "satiety_at"


def satiety() -> float:
    """0 饿扁了 ~ 1 撑着了。"""
    d = _load()
    base = float(d.get("satiety") if d.get("satiety") is not None else 0.6)
    at = float(d.get(_SAT_AT) or 0)
    if not at:
        at = time.mktime(time.strptime(time.strftime("%Y-%m-%d"), "%Y-%m-%d"))
    hours = max(0.0, (time.time() - at) / 3600.0)
    return max(0.0, min(1.0, base - hours * SATIETY_DECAY_PER_HOUR))


def _set_satiety(v: float) -> None:
    d = _load()
    d["satiety"] = max(0.0, min(1.0, v))
    d[_SAT_AT] = time.time()
    _save(d)


def satiety_desc() -> str:
    s = satiety()
    if s < 0.15:
        return "饿得肚子叫"
    if s < 0.35:
        return "有点饿"
    if s < 0.7:
        return "不饿不饱"
    if s < 0.9:
        return "吃得挺饱"
    return "撑着了"

# ---------- 作息窗口 ----------
NIGHT_FROM, NIGHT_TO = 22, 12      # 晚觉：22:00 ~ 次日 12:00
NAP_FROM, NAP_TO = 12, 22          # 午觉：12:00 ~ 22:00


def _in_window(now_hour: int, frm: int, to: int) -> bool:
    if frm <= to:
        return frm <= now_hour < to
    return now_hour >= frm or now_hour < to


def night_window() -> bool:
    return _in_window(time.localtime().tm_hour, NIGHT_FROM, NIGHT_TO)


def nap_window() -> bool:
    return _in_window(time.localtime().tm_hour, NAP_FROM, NAP_TO)

def topup(n: int, why: str = "补额度") -> int:
    """直接在额度池里补一笔（读-改-写一次完成）。"""
    d = _load()
    d["granted"] = int(d.get("granted") or 0) + int(n)
    d["last_event"] = time.time()
    d.setdefault("log", []).append({"at": time.time(), "why": why, "n": int(n)})
    _save(d)
    return left()

# ---------- 她在忙自己的事 ----------
ACTIVITIES = {
    "画画": 40,
    "弹琴": 30,
    "看番": 45,
    "看书": 45,
    "写字": 30,
}


def activity() -> dict:
    """当前在忙什么（没有就返回空）。"""
    d = _load()
    name = str(d.get("activity_name") or "")
    until = float(d.get("activity_until") or 0)
    if not name or until <= time.time():
        return {}
    return {"name": name, "left": max(0, int((until - time.time()) / 60))}


def start_activity(name: str, minutes: int | None = None) -> dict:
    """开始干活，占一段时间。"""
    if sleeping_left() > 0 or nap_left() > 0:
        return {"ok": False, "reason": "睡着呢"}
    if eating_left() > 0:
        return {"ok": False, "reason": "正吃着饭"}
    if activity():
        return {"ok": False, "reason": "手上还有事没做完"}
    mins = int(minutes or ACTIVITIES.get(name, 30))
    d = _load()
    d["activity_name"] = name
    d["activity_until"] = time.time() + mins * 60
    d["activity_start"] = time.time()
    _save(d)
    return {"ok": True, "name": name, "minutes": mins}


def end_activity() -> dict:
    d = _load()
    name = str(d.get("activity_name") or "")
    if not name:
        return {"ok": False}
    started = float(d.get("activity_start") or 0)
    mins = max(1, int((time.time() - started) / 60)) if started else 0
    total = _add_skill_minutes(name, mins) if mins else 0
    d = _load()
    d["activity_name"] = ""
    d["activity_until"] = 0
    d["activity_start"] = 0
    _save(d)
    return {"ok": True, "name": name, "minutes": mins,
            "total": total, "level": skill_level(total)}

SKILL_FILE = None  # 技能存在 token_bank.json 里，字段 skills


def skills() -> dict:
    """各技能练了多久（分钟）。"""
    d = _load()
    return dict(d.get("skills") or {})


def _add_skill_minutes(name: str, minutes: int) -> int:
    d = _load()
    sk = dict(d.get("skills") or {})
    sk[name] = int(sk.get(name) or 0) + int(minutes)
    d["skills"] = sk
    _save(d)
    return sk[name]


def skill_level(minutes: int) -> int:
    """每 120 分钟升一级。"""
    return max(0, int(minutes) // 120)