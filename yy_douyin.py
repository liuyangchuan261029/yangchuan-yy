"""她会刷抖音：打开 App、看一会儿、把看到的记下来。"""

from __future__ import annotations

import base64
import json
import random
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(r"C:\bot")
sys.path.insert(0, str(BASE))

import httpx  # noqa: E402
import pc_hands as hs  # noqa: E402

SHOTS = BASE / "home" / "screens"
KEY = BASE / "siliconflow.key"
APP = r"C:\Program Files (x86)\ByteDance\douyin\douyin.exe"


def _key() -> str:
    try:
        return KEY.read_text(encoding="utf-8").strip()
    except Exception:
        return ""


def _app_window() -> dict | None:
    for w in hs.list_windows():
        t = (w.get("title") or "").lower()
        if "抖音" in (w.get("title") or "") or "douyin" in t:
            if w.get("w", 0) > 500:
                return w
    return None


def open_app() -> bool:
    if _app_window():
        return True
    try:
        subprocess.Popen([APP], close_fds=True)
    except Exception:
        return False
    for _ in range(20):
        time.sleep(1)
        if _app_window():
            return True
    return False


def _describe(shot: Path) -> str:
    k = _key()
    if not k:
        return ""
    try:
        b64 = base64.b64encode(shot.read_bytes()).decode()
        body = {
            "model": "Qwen/Qwen2.5-VL-7B-Instruct",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "这是一张抖音截图。用一句话（30 字内）说画面里是什么视频/在讲什么。只输出这一句。"},
                        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}},
                    ],
                }
            ],
            "max_tokens": 120,
        }
        with httpx.Client(timeout=40) as c:
            r = c.post(
                "https://api.siliconflow.cn/v1/chat/completions",
                headers={"Authorization": "Bearer " + k},
                json=body,
            )
            d = r.json()
        return (d["choices"][0]["message"].get("content") or "").strip()[:80]
    except Exception:
        return ""


def browse(minutes: int = 8, shots: int = 3) -> dict:
    """刷一会儿，返回看到了什么。"""
    if not open_app():
        return {"ok": False, "why": "打不开抖音"}
    w = _app_window()
    if w:
        try:
            hs.focus(w["hwnd"])
        except Exception:
            pass
    seen = []
    SHOTS.mkdir(parents=True, exist_ok=True)
    for i in range(max(1, shots)):
        time.sleep(max(20, int(minutes * 60 / max(1, shots))))
        try:
            hs.key("pagedown")  # 下一个视频
        except Exception:
            pass
        time.sleep(2)
        p = SHOTS / f"dy_{int(time.time())}.png"
        try:
            hs.screenshot(str(p))
        except Exception:
            continue
        d = _describe(p)
        if d:
            seen.append(d)
    return {"ok": bool(seen), "seen": seen}


if __name__ == "__main__":
    print(json.dumps(browse(1, 1), ensure_ascii=False))
