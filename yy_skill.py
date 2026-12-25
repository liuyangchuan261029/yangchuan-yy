"""她自己决定干什么：想一个活动 → 干一会儿 → 记下来。"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

BASE = Path(r"C:\bot")
STATE = BASE / "yy_activity.json"
sys.path.insert(0, str(BASE))


def _load() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _save(d: dict) -> None:
    try:
        STATE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


def current() -> dict:
    """当前正在做的事（过期就返回空）。"""
    d = _load()
    if d.get("until", 0) > time.time():
        return d
    return {}


def state_line() -> str:
    d = current()
    if d:
        return "你现在在" + str(d.get("name") or "") + "。"
    return ""


def finish() -> str:
    """结束了就记一笔。"""
    d = _load()
    if not d or d.get("until", 0) > time.time():
        return ""
    name = str(d.get("name") or "")
    skills = d.get("skills") or {}
    if name:
        skills[name] = int(skills.get(name) or 0) + 1
    _save({"skills": skills})
    return name


def start(name: str, minutes: int) -> None:
    d = _load()
    skills = d.get("skills") or {}
    _save(
        {
            "name": name[:12],
            "started": time.time(),
            "until": time.time() + minutes * 60,
            "skills": skills,
        }
    )


def skills_text() -> str:
    d = _load()
    sk = d.get("skills") or {}
    if not sk:
        return ""
    return "、".join(f"{k}{v}次" for k, v in sk.items())


def choose(ask_raw) -> str:
    """让 DSH 自己挑一个活动。"""
    q = (
        "你现在闲着。想干点什么？从这些里挑一个，或自己想一个："
        "画画、弹琴、看番、看书、写字、发呆、整理屋子、晒太阳、泡水。"
        "只回一个词或四个字以内，别解释。"
    )
    line = (ask_raw(q) or "").strip()
    line = line.strip("。！？ \"'")
    if not line or len(line) > 8:
        line = random.choice(["画画", "弹琴", "看番", "看书", "发呆", "泡水"])
    return line
