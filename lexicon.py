"""她的词汇本：学新词，自己往话里用。

存的是一条一条的词 + 她理解的意思 + 用过几次。
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

FILE = Path(r"C:\bot\lexicon.json")


def _load() -> dict:
    try:
        d = json.loads(FILE.read_text(encoding="utf-8")) or {}
    except Exception:
        d = {}
    d.setdefault("words", {})
    return d


def _save(d: dict) -> None:
    try:
        FILE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


def learn(word: str, meaning: str = "", source: str = "", tone: str = "中") -> bool:
    """记一个新词。"""
    w = (word or "").strip()
    if not w or len(w) > 12:
        return False
    d = _load()
    words = d["words"]
    if w in words:
        words[w]["seen"] = int(words[w].get("seen") or 0) + 1
        if meaning and not words[w].get("meaning"):
            words[w]["meaning"] = meaning[:60]
        if tone and tone in ("好", "坏") and words[w].get("tone") != tone:
            words[w]["tone"] = tone
    else:
        words[w] = {
            "meaning": (meaning or "")[:60],
            "tone": (tone or "中")[:2],
            "source": (source or "")[:30],
            "learned_at": time.time(),
            "used": 0,
            "seen": 1,
        }
    _save(d)
    return True


def all_words() -> dict:
    return _load()["words"]


def fresh(limit: int = 5, days: float = 14) -> list:
    """最近学的、还没怎么用过的词。"""
    d = _load()["words"]
    cut = time.time() - days * 86400
    rows = [
        (w, v) for w, v in d.items()
        if float(v.get("learned_at") or 0) > cut
    ]
    rows.sort(key=lambda x: (int(x[1].get("used") or 0), -float(x[1].get("learned_at") or 0)))
    return rows[:limit]


def mark_used(text: str) -> list:
    """她说的话里用到哪些词就记一笔。"""
    hit = []
    if not text:
        return hit
    d = _load()
    words = d["words"]
    for w in list(words.keys()):
        if w and w in text:
            words[w]["used"] = int(words[w].get("used") or 0) + 1
            words[w]["last_used"] = time.time()
            hit.append(w)
    if hit:
        _save(d)
    return hit


def by_tone(tone: str, limit: int = 6) -> list:
    """按褒贬挑词。"""
    rows = [(w, v) for w, v in _load()["words"].items() if str(v.get("tone") or "中") == tone]
    rows.sort(key=lambda x: -float(x[1].get("learned_at") or 0))
    return rows[:limit]


def looks_known(word: str) -> bool:
    return word in _load()["words"]


def suggest_from_text(text: str, skip: set | None = None) -> list:
    """从一段话里挑可能的"新词"：连着 2~4 个汉字、不是常见虚词。"""
    skip = skip or set()
    stop = {
        "我们", "你们", "他们", "什么", "怎么", "就是", "这个", "那个",
        "现在", "今天", "明天", "昨天", "可以", "没有", "知道", "觉得",
        "自己", "东西", "时候", "一个", "不是", "还是", "但是", "所以",
        "因为", "而且", "然后", "如果", "虽然", "已经", "真的", "有点",
    }
    out = []
    for m in re.finditer(r"[\u4e00-\u9fa5]{2,4}", text or ""):
        w = m.group(0)
        if w in stop or w in skip or w in out:
            continue
        out.append(w)
    return out
