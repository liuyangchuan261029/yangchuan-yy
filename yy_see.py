"""让她看懂图片/表情包：拿图 → 视觉模型描述 → 一句话。"""

from __future__ import annotations

import base64
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

BASE = Path(r"C:\bot")
KEY = BASE / "siliconflow.key"
CACHE = BASE / "home" / "inbox"


def _key() -> str:
    try:
        return KEY.read_text(encoding="utf-8").strip()
    except Exception:
        return ""


def _download(url: str, name: str) -> Path | None:
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        p = CACHE / name
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=25) as r:
            p.write_bytes(r.read())
        return p if p.stat().st_size > 500 else None
    except Exception:
        return None


def describe(image_path: str, hint: str = "") -> str:
    k = _key()
    if not k:
        return ""
    p = Path(image_path)
    if not p.exists():
        return ""
    try:
        b64 = base64.b64encode(p.read_bytes()).decode()
        prompt = (
            "这是一个 QQ 聊天里发的图片。用一句话（25 字内）说清它是什么/想表达什么情绪。"
            + ((" 上下文：" + hint) if hint else "")
            + " 只输出这一句。"
        )
        body = {
            "model": "Qwen/Qwen3-VL-8B-Instruct",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}},
                    ],
                }
            ],
            "max_tokens": 100,
        }
        with httpx_client() as c:
            r = c.post(
                "https://api.siliconflow.cn/v1/chat/completions",
                headers={"Authorization": "Bearer " + k},
                json=body,
            )
            d = r.json()
        return (d["choices"][0]["message"].get("content") or "").strip()[:80]
    except Exception:
        return ""


def httpx_client(timeout: float = 40.0):
    import httpx

    return httpx.Client(timeout=timeout)


if __name__ == "__main__":
    print(describe(sys.argv[1] if len(sys.argv) > 1 else ""))
