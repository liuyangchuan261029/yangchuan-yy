"""一天想十五到二十次，其中三到五次是反思。

思考：想到什么、不懂什么，都可以想，也可以去查（上网搜、翻资料、看日志）。
反思：想自己哪里说得不好、做得不对，下次怎么做。反思算在思考里。
"""

from __future__ import annotations

import json
import os
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, r"C:\bot")
import dsh_bridge  # noqa: E402
import yy_brain  # noqa: E402

STATE = Path(r"C:\bot\reflect_state.json")


def _load() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _save(d: dict) -> None:
    try:
        STATE.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def log(msg: str) -> None:
    try:
        with Path(r"C:\bot\yy_reflect.log").open("a", encoding="utf-8") as fh:
            fh.write("[" + time.strftime("%m-%d %H:%M:%S") + "] " + msg + "\n")
    except Exception:
        pass


def _recent_text() -> str:
    try:
        return yy_brain._recent(1, 60)
    except Exception:
        return ""


THREAD = Path(r"C:\bot\self\thinking_thread.json")


def _thread_load() -> dict:
    try:
        return json.loads(THREAD.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _thread_save(d: dict) -> None:
    try:
        THREAD.parent.mkdir(parents=True, exist_ok=True)
        THREAD.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _threads_load() -> list:
    d = _thread_load()
    if isinstance(d, dict):
        if d.get("q"):
            return [d]
        return []
    if isinstance(d, list):
        return [x for x in d if isinstance(x, dict) and x.get("q")]
    return []


def _threads_save(lst: list) -> None:
    try:
        THREAD.parent.mkdir(parents=True, exist_ok=True)
        THREAD.write_text(json.dumps(lst[-3:], ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def think(use_tools: bool = True) -> int:
    """随便想点什么；没想完的挂着（不清理），下次接着想。"""
    now = time.time()
    threads = _threads_load()
    active = None
    for th in threads:
        if float(th.get("paused_until", 0) or 0) <= now:
            active = th
            break

    if active:
        lead = ("你上回有件事还没想完：\n" + str(active.get("q") or "")[:400] + "\n"
                "这回想接着弄明白它；想明白就写结论，还没想好就接着想（结尾加「未完成：…」）。\n")
    else:
        lead = ("这会儿静下来想想。这段时间的事、你不懂的、想弄明白的、心里过不去的——挑一件。\n"
                "想查就查：网页可以 web_search，命令在 python C:\\bot\\yy_cmd.py help，"
                "日志在 C:\\bot\\yy.log，资料库 python C:\\bot\\yy_cmd.py motion 关键词。"
                "想动一动、逛逛也行。\n")

    try:
        import yy_curious as _CU

        _cur = _CU.line()
        _cv = _CU.score().get("value", 0)
        if _cv >= 60:
            _cur += " 想弄明白点什么，去搜、去翻都行。"
        elif _cv < 20:
            _cur += " 提不起劲的话，不必查，随便想想也行。"
        lead = "（" + _cur + "）\n" + lead
    except Exception:
        pass
    ask = (
        lead
        + "用你自己的话写下来，两句话以内，第一人称，100 字以内。"
          "要是这次还没弄明白，就在结尾加一行「未完成：还差什么」。\n\n"
        + _recent_text()[-1800:]
    )
    try:
        out, _ = dsh_bridge.call(ask, 300.0, "reflect")
    except Exception:
        out = ""
    out = (out or "").strip()
    unfinished = "未完成" in out or "还没想完" in out or "还没弄明白" in out

    if unfinished:
        if active:
            active["q"] = out[:400]
            active["at"] = now
            active["rounds"] = int(active.get("rounds", 0)) + 1
            if active["rounds"] >= 20:
                # 想了 20 回还没懂：挂着，明天接着想（不清理）
                active["rounds"] = 0
                active["paused_until"] = now + 12 * 3600
                log("一条还没想完的，挂到明天接着想")
        else:
            threads.append({"q": out[:400], "at": now, "rounds": 1, "paused_until": 0})
        _threads_save(threads)
    else:
        if active:
            threads = [x for x in threads if x is not active]
            _threads_save(threads)

    if 8 <= len(out) <= 500 and yy_brain._insert("thought", out, 0.6):
        return 1
    return 0


def reflect() -> int:
    """想想自己哪里做得不对、下次怎么做。"""
    ask = (
        "回头看这段时间，挑一件你觉得不对劲的事（自己哪句话没说好、哪里做得不对、"
        "系统是不是有毛病），先去查清楚再写下来。\n"
        "你能用的：python C:\\bot\\yy_cmd.py doctor 自查、读 C:\\bot\\yy.log 里相关几行、"
        "看 C:\\bot\\画布、python C:\\bot\\yy_cmd.py motion 关键词、网页 web_search。\n"
        "查完写两句话：查到什么原因、下次怎么做。第一人称，100 字以内，只输出这两句。\n\n"
        + _recent_text()[-1800:]
    )
    try:
        out, _ = dsh_bridge.call(ask, 300.0, "reflect")
    except Exception:
        out = ""
    out = (out or "").strip()
    try:
        import re as _re

        _sents = _re.split(r"(?<=[。！？\n])", out)
        _nx = [s.strip() for s in _sents if "下次" in s]
        if _nx:
            with open(r"C:\bot\self\next_time.jsonl", "a", encoding="utf-8") as _fh:
                for _s in _nx[:2]:
                    _fh.write(json.dumps({"ts": time.time(), "text": _s[:100]}, ensure_ascii=False) + "\n")
    except Exception:
        pass
    if 10 <= len(out) <= 400 and yy_brain._insert("reflection", out, 0.7):
        return 1
    return 0


def free_time() -> int:
    """想动的时候，自己想干什么就干什么。"""
    ask = (
        "现在有一段空。这阵子你想做什么？做什么都行——\n"
        "想动一动，命令在 python C:\\bot\\yy_cmd.py help 里（刷抖音、看贴吧、画画、做视频、翻资料……）；"
        "不想动就待着，也行。\n"
        "用一句你自己的话说你想干什么、干了什么；真不想动就说「先不动」。只回一句。"
    )
    try:
        out, _ = dsh_bridge.call(ask, 300.0, "reflect")
    except Exception:
        out = ""
    out = (out or "").strip()
    if out:
        try:
            with open(r"C:\bot\self\free_time_log.md", "a", encoding="utf-8") as fh:
                fh.write("[" + time.strftime("%m-%d %H:%M") + "] " + out[:200] + "\n")
        except Exception:
            pass
    if out and not out.startswith("先不动") and not out.startswith("不动"):
        return 1
    return 0


def main() -> None:
    force = os.environ.get("YY_REFLECT_FORCE") == "1"
    d = _load()
    today = time.strftime("%Y-%m-%d")
    if d.get("day") != today:
        d = {
            "day": today,
            "times": 0,
            "target": random.randint(15, 20),
            "reflects": 0,
            "reflect_target": random.randint(3, 5),
        }
        _save(d)

    hour = int(time.strftime("%H"))
    if 2 <= hour < 6:
        return

    if not force:
        remaining_hours = max(0.0, 24 - (hour + int(time.strftime("%M")) / 60.0))
        left = max(0, int(d.get("target", 18)) - int(d.get("times", 0)))
        if left <= 0 or remaining_hours <= 0.2:
            return
        p = min(0.9, left / max(1.0, remaining_hours * 2.0))
        if random.random() > p:
            return

    # 不想动脑：不是固定的概率，看好奇心和激素
    _skip_prob = 0.0
    _why_skip = ""
    _cv = 50.0
    try:
        import yy_curious as _CU
        import yy_horm as _HH
        import yy_psy as _PP

        _cv = float(_CU.score().get("value") or 0)
        _hv = _HH.profile() or {}
        _psy = _PP._load() or {}
        _sleepy = float(_hv.get("sleepy") or 0)
        _dop = float(_psy.get("dopamine") or 50)
        _nor = float(_psy.get("norepinephrine") or 40)
        _drive = _HH.drive() or {}
        if _drive.get("skip"):
            _skip_prob = 0.9
            _why_skip = "困"
        elif _cv < 20:
            _skip_prob = 0.85
            _why_skip = "好奇很低"
        elif _cv < 35:
            _skip_prob = 0.6
            _why_skip = "好奇低"
        elif _cv < 50:
            _skip_prob = 0.35
            _why_skip = "好奇不太高"
        elif _cv < 65:
            _skip_prob = 0.1
            _why_skip = "好奇一般"
        if _sleepy >= 60:
            _skip_prob = max(_skip_prob, 0.9)
            _why_skip = _why_skip or "困"
        elif _sleepy >= 50:
            _skip_prob = max(_skip_prob, 0.5)
            _why_skip = _why_skip or "有点困"
        if _dop < 25 or _nor < 15:
            _skip_prob = max(_skip_prob, 0.6)
            _why_skip = _why_skip or "激素不够"
        if _dop < 15 or _nor < 10:
            _skip_prob = max(_skip_prob, 0.85)
    except Exception:
        _skip_prob = 0.2
        _why_skip = "读不到状态"
    if not force and random.random() < _skip_prob:
        log("不想动脑：" + _why_skip + f"（好奇 {_cv:.0f}，概率 {_skip_prob:.2f}）")
        return
    think_left = max(0, int(d.get("target", 18)) - int(d.get("times", 0)))
    reflect_left = max(0, int(d.get("reflect_target", 4)) - int(d.get("reflects", 0)))

    kind = "think"
    if reflect_left > 0 and (think_left <= reflect_left or random.random() < (reflect_left / max(1, think_left))):
        kind = "reflect"

    n = 0
    if kind == "reflect":
        n = reflect()
        if n:
            d["reflects"] = int(d.get("reflects", 0)) + 1
    else:
        # 偶尔这次是"想干点什么"
        if random.random() < 0.15:
            n = free_time()
            kind = "free"
        else:
            n = think()

    if n:
        d["times"] = int(d.get("times", 0)) + 1
        _save(d)
        label = {"reflect": "反思", "think": "思考", "free": "自由时间"}.get(kind, kind)
        log(f"{label}（今天第 {d['times']}/{d.get('target')} 次；反思 {d.get('reflects', 0)}/{d.get('reflect_target', 4)}）")
    else:
        log(f"{kind} 写了但没存进去")


if __name__ == "__main__":
    main()
