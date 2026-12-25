"""她的配乐库：从免版权音源取，不再乱下。"""

from __future__ import annotations

import random
import urllib.request
from pathlib import Path

DIR = Path(r"C:\bot\music")

# Kevin MacLeod（incompetech.com），CC BY 4.0，免版权但要署名
CATALOG = {
    "轻快": [
        ("Carefree", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Carefree.mp3"),
        ("Life of Riley", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Life%20of%20Riley.mp3"),
    ],
    "温柔": [
        ("Wallpaper", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Wallpaper.mp3"),
        ("Heartbreaking", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Heartbreaking.mp3"),
    ],
    "安静": [
        ("Meditation Impromptu 01", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Meditation%20Impromptu%2001.mp3"),
        ("Ossuary 6 - Air", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Ossuary%206%20-%20Air.mp3"),
    ],
}


def _dl(name: str, url: str) -> Path | None:
    DIR.mkdir(parents=True, exist_ok=True)
    out = DIR / (name.replace(" ", "_").replace("/", "_") + ".mp3")
    if out.exists() and out.stat().st_size > 100_000:
        return out
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        if len(data) < 100_000:
            return None
        out.write_bytes(data)
        return out
    except Exception:
        return None


def get(mood: str = "") -> Path | None:
    """按心情取一段；没指定就随机。缺的先下。"""
    key = mood if mood in CATALOG else random.choice(list(CATALOG))
    items = list(CATALOG[key])
    random.shuffle(items)
    for name, url in items:
        p = _dl(name, url)
        if p:
            return p
    # 库里有就用
    have = sorted(DIR.glob("*.mp3"))
    return random.choice(have) if have else None


def info(p: Path) -> str:
    return f"{p.name}（{int(p.stat().st_size/1024)} KB，来自 Kevin MacLeod / CC BY）"


if __name__ == "__main__":
    import sys

    p = get(sys.argv[1] if len(sys.argv) > 1 else "")
    print("配乐:", info(p) if p else "取不到")
