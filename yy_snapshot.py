"""生成漾漾的记忆大脑 3D 快照（照鱼儿那份模板）。"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path

BOT = Path(r"C:\bot")
DB = Path(r"C:\Users\user\.astrbot_launcher\instances\3811c59b-3360-47bc-bb3f-3db2f101f09d\core\data\plugin_data\astrbot_plugin_memory_brain\brain.db")
TPL = BOT / "template_3d.html"
OUT = BOT / "快照"

OWNER = "爸爸"
SELF_ALIASES = {"漾漾", "漾川", "大肥鱼", "小鲸鱼", "小鲸鱼（小柒）", "白米饭", "蓝色金尾鱼", "鱼"}

GROUPS = [
    ("g_bond", "和他的事", ("爸爸", "亲", "抱", "摸头", "想你", "等你", "撒娇", "他")),
    ("g_self", "她自己", ("自己", "性格", "喜欢", "讨厌", "心里", "睡", "吃", "怕")),
    ("g_make", "画画和片子", ("画", "视频", "抖音", "剪", "配乐", "字幕", "图")),
    ("g_learn", "学到的", ("查", "搜", "学", "懂", "资料", "工具", "python", "命令")),
    ("g_daily", "日子", ("今天", "昨天", "早上", "晚上", "饭", "出门", "天气", "洗")),
]


def _kw(text: str, n: int = 3) -> list:
    words = re.findall(r"[\u4e00-\u9fa5]{2,4}", str(text))
    stop = {"爸爸", "漾漾", "什么", "自己", "就是", "一个", "这个", "那个", "时候", "可以", "已经"}
    out = []
    for w in words:
        if w in stop or w in out:
            continue
        out.append(w)
        if len(out) >= n:
            break
    return out


HINT = ("（他刚", "(他刚", "（他连", "(他连", "（爸爸最近说过", "(爸爸最近说过",
        "（他连着", "（别抱怨", "（记得", "（可能")


def _clean(text: str) -> str:
    t = re.sub(r"[\[［]MSG_ID[^\]］]*[\]］]", "", str(text or ""))
    # 记忆里混进来的提示语：从最早出现的那个括号开始，后面全切掉
    cut = len(t)
    for h in HINT:
        i = t.find(h)
        if i >= 0:
            cut = min(cut, i)
    t = t[:cut]
    t = t.rstrip("（( \t，,。;；:：-")
    t = re.sub(r"\s+", " ", t).strip()
    return t[:110]


def _group_of(text: str, kind: str) -> str:
    if kind in ("reflection", "profile"):
        return "g_self"
    for gid, _name, words in GROUPS:
        if any(w in text for w in words):
            return gid
    return "g_daily"


def build() -> dict:
    c = sqlite3.connect(str(DB), timeout=20)
    c.row_factory = sqlite3.Row
    rows = c.execute(
        "select id, kind, text, importance, created_at, last_access, status "
        "from memories where coalesce(status,'') not in ('archived','superseded') "
        "order by importance desc, created_at desc limit 260"
    ).fetchall()
    ents = c.execute(
        "select name, mention_count from entities order by mention_count desc limit 40"
    ).fetchall()
    c.close()

    nodes = [{"id": "self", "kind": "self", "text": "漾漾", "r": 26, "tier": "self"}]

    persons = []
    for e in ents:
        nm = str(e["name"] or "").strip()
        if (not nm or nm in SELF_ALIASES or nm == "升官发财" or len(nm) < 2 or "?" in nm
                or len(nm) > 6 or any(ch in nm for ch in "鱼鲸漾") or "MSG" in nm):
            continue
        persons.append(nm)
        if len(persons) >= 6:
            break
    if OWNER not in persons:
        persons = [OWNER] + persons[:5]

    pids = {}
    for nm in persons:
        pid = "p_" + nm
        pids[nm] = pid
        nodes.append({"id": pid, "kind": "person", "text": nm, "r": 15, "tier": "person"})

    for gid, gname, _ in GROUPS:
        nodes.append({"id": gid, "kind": "group", "text": gname, "tier": "group",
                      "imp": 5, "tags": [], "strength": 9.0, "last": 0, "created": 0, "r": 20})

    links = [{"a": "self", "b": pids[OWNER], "len": 260, "k": 0.020, "w": 4}]
    for nm in persons:
        if nm != OWNER:
            links.append({"a": "self", "b": pids[nm], "len": 320, "k": 0.014, "w": 2})
            links.append({"a": pids[OWNER], "b": pids[nm], "len": 300, "k": 0.010, "w": 1})
    for gid, _g, _w in GROUPS:
        links.append({"a": "self", "b": gid, "len": 380, "k": 0.010, "w": 2})

    now = time.time()
    i = 0
    for r in rows:
        text = _clean(r["text"])
        if not text:
            continue
        i += 1
        imp = float(r["importance"] or 0.3)
        tier = "core" if imp >= 0.75 else ("important" if imp >= 0.5 else ("daily" if imp >= 0.3 else "temp"))
        mid = "m%d" % i
        nodes.append({
            "id": mid, "kind": "memory", "text": text, "tier": tier,
            "imp": round(imp * 5, 1), "held": False, "tags": _kw(text),
            "strength": 60.0 + 20.0 * imp * 5,
            "last": float(r["last_access"] or r["created_at"] or now),
            "created": float(r["created_at"] or now),
            "r": round(6 + min(6, imp * 6), 1),
        })
        gid = _group_of(text, str(r["kind"] or ""))
        links.append({"a": mid, "b": gid, "len": 140 + (i * 37) % 200, "k": 0.008, "w": 1})
        if OWNER in text or "他" in text[:10]:
            links.append({"a": mid, "b": pids[OWNER], "len": 200 + (i * 29) % 130, "k": 0.009, "w": 1})
        else:
            for nm in persons:
                if nm != OWNER and nm != "主人" and nm in text:
                    links.append({"a": mid, "b": pids[nm], "len": 140, "k": 0.015, "w": 1})
                    break
    return {"nodes": nodes, "links": links, "memory_count": i, "person_count": len(persons)}


def render(data: dict) -> Path:
    html = TPL.read_text(encoding="utf-8")
    html = html.replace("鱼的记忆大脑 · 3D", "漾漾的记忆大脑 · 3D").replace("鱼（她自己）", "漾漾（她自己）")
    nodes_js = "const NODES = " + json.dumps(data["nodes"], ensure_ascii=False) + ";"
    links_js = "const LINKS = " + json.dumps(data["links"], ensure_ascii=False) + ";"
    html = re.sub(r"const NODES = \[.*?\];", lambda _m: nodes_js, html, count=1, flags=re.S)
    html = re.sub(r"const LINKS = \[.*?\];", lambda _m: links_js, html, count=1, flags=re.S)

    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / ("3d-" + time.strftime("%Y-%m-%d-%H%M") + ".html")
    p.write_text(html, encoding="utf-8")
    return p


if __name__ == "__main__":
    d = build()
    p = render(d)
    print(json.dumps({"文件": str(p), "节点": len(d["nodes"]), "连线": len(d["links"]),
                      "记忆": d["memory_count"], "人物": d["person_count"]}, ensure_ascii=False))
