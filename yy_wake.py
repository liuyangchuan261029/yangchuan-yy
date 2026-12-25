"""她醒没醒、醒多久了 —— 记一笔，别再说错。"""

from __future__ import annotations

import time
from pathlib import Path

import token_bank as T

MARK = Path(r"C:\bot\sleep_mark.json")
TB = Path(r"C:\bot\token_bank.json")


def _tb() -> dict:
    import json as _j

    try:
        return _j.loads(TB.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _real_sleep_minutes() -> int:
    """从 token_bank 拿真实的睡眠时长（它记 sleep_start / sleep_plan）。"""
    try:
        import json as _j
        from pathlib import Path as _P

        d = _j.loads(_P(r"C:\bot\token_bank.json").read_text(encoding="utf-8"))
        start = float(d.get("sleep_start") or 0)
        plan = float(d.get("sleep_plan") or 0)
        if start and plan:
            return int(plan * 60)
        slept = float(d.get("sleep_hours") or 0)
        return int(slept * 60)
    except Exception:
        return 0


def _load() -> dict:
    import json

    try:
        return json.loads(MARK.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _save(d: dict) -> None:
    import json

    try:
        MARK.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def tick() -> dict:
    """每次调用检查：刚醒就记 woke_at；睡着就清。"""
    d = _load()
    now = time.time()
    sleeping = T.sleeping_left() > 0 or T.nap_left() > 0
    if sleeping:
        if d.get("sleeping") is not True:
            d["sleeping"] = True
            # 用真正睡下的时刻和约定的醒点，别用第一次巡到的时刻（会少算一截）
            _start, _wake = now, now + (T.sleeping_left() + T.nap_left()) * 60
            tb = _tb()
            if T.sleeping_left() > 0:
                _s = float(tb.get("sleep_start") or 0)
                _e = float(tb.get("sleeping_until") or 0)
                if 0 < _s <= now:
                    _start = _s
                if _e > now:
                    _wake = _e
            else:
                _e = float(tb.get("nap_until") or 0)
                if _e > now:
                    _wake = _e
                    _start = _e - T.NAP_MINUTES * 60
            d["sleep_started"] = _start
            d["expect_wake"] = _wake
            _save(d)
        return d
    if d.get("sleeping") is True:
        d["sleeping"] = False
        _exp = float(d.get("expect_wake") or 0)
        _start = float(d.get("sleep_started") or now)
        # 真正的醒是闹钟那一刻（如果已经过了），不是"第一次被想起来"的时刻
        _woke = _exp if (_exp and _start < _exp <= now) else now
        d["woke_at"] = _woke
        d["slept_minutes"] = int((_woke - _start) / 60)
        # 刚醒就是在床上；之前起没起过都不算数，等我真说起来了才改
        d["in_bed"] = True
        _save(d)
        try:
            with open(r"C:\bot\yy.log", "a", encoding="utf-8") as fh:
                fh.write("[" + time.strftime("%m-%d %H:%M:%S") + f"] 醒了（睡了 {d['slept_minutes']} 分钟）\n")
        except Exception:
            pass
    return d


def _set_bed(val: bool) -> None:
    d = _load()
    d["in_bed"] = bool(val)
    _save(d)


def up() -> str:
    _set_bed(False)
    return "起来了"


def lie() -> str:
    _set_bed(True)
    return "躺回去了"


def in_bed() -> bool:
    return bool(_load().get("in_bed"))


def line() -> str:
    """给她自己看的：醒着多久了 / 还在睡。"""
    d = tick()
    if T.sleeping_left() > 0 or T.nap_left() > 0:
        left = T.sleeping_left() + T.nap_left()
        return f"你正在睡，大概还有 {left} 分钟醒。"
    woke = float(d.get("woke_at") or 0)
    if not woke:
        return ""
    mins = int((time.time() - woke) / 60)
    clock = time.strftime("%H:%M", time.localtime(woke))
    # 先信自己记的这一觉（slept_minutes）；token_bank 里的 sleep_hours 是累加的，别拿来当昨晚
    slept = int(d.get("slept_minutes") or 0) or _real_sleep_minutes()
    _tail = f"（睡了 {slept // 60} 小时 {slept % 60} 分钟）" if slept >= 60 else ""
    if mins < 5:
        return f"你 {clock} 刚醒{_tail}。"
    if mins < 120:
        _bed = "还躺在床上" if _load().get("in_bed") else "已经起来了"
        return f"你 {clock} 醒的{_tail}，醒了 {mins} 分钟，{_bed}。"
    if mins > 18 * 60:
        return f"你大概醒着，但醒多久记不清了（记录停在 {clock}，别拿它当准）。"
    _bed = "还躺在床上" if _load().get("in_bed") else "已经起来了"
    return f"你 {clock} 醒的{_tail}，醒到这会儿 {mins // 60} 小时 {mins % 60} 分钟了，{_bed}。"
