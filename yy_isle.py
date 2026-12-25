"""她在小镇/岛上的"地盘"和"我刚干了什么"，从镇上发来的记录里拼出来。"""

from __future__ import annotations

import json
from pathlib import Path

BASE = Path(r"C:\bot")
EVENTS = BASE / "town_events.jsonl"


def _rows(n: int = 400) -> list:
    try:
        lines = EVENTS.read_text(encoding="utf-8", errors="ignore").splitlines()[-n:]
    except Exception:
        return []
    out = []
    for ln in lines:
        try:
            out.append(json.loads(ln))
        except Exception:
            continue
    return out


def isle_line(limit: int = 6) -> str:
    rows = _rows(600)
    if not rows:
        return ""

    places: list[str] = []
    did: list[str] = []
    owner: list[str] = []

    for d in reversed(rows):
        data = d.get("data") or {}
        kind = str(d.get("kind") or "")
        place = str(data.get("place_name") or data.get("place") or "").strip()
        if place and place not in places:
            places.append(place)
        txt = str(data.get("facts") or data.get("text") or "").strip()
        if any(k in txt for k in ("http", "插件", "更新方法")):
            continue
        if kind in ("digest", "service") and txt and txt not in did:
            did.append(txt[:28])
        if kind == "isle_owner_act" and txt and txt not in owner:
            owner.append(txt[:32])
        if len(places) >= 3 and len(did) >= limit and len(owner) >= 2:
            break

    parts = []
    if places:
        parts.append("你去过的地方：" + "、".join(places[:3]))
    if did:
        parts.append("你最近在镇上：" + "；".join(did[:limit]))
    if owner:
        parts.append("爸爸在岛上替你做的：" + "；".join(owner[:2]))
    out = "。".join(parts) + "。"
    # 插件原文叫「主人」，漾漾只叫爸爸
    out = out.replace("主人", "爸爸")
    if len(out) > 260:
        cut = out[:260].rfind("。")
        out = out[: cut + 1] if cut > 60 else out[:260]
    return out if parts else ""
