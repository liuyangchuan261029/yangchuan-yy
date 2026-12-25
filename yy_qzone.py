"""发空间：定位编辑器 → 聚焦 → 真输入 → 点发表。"""

from __future__ import annotations

import asyncio
import base64
import json
import sys
import time
import urllib.request
from pathlib import Path

import websockets

PORT = 9335
SHOTS = Path(r"C:\bot\home\screens")
LOG = Path(r"C:\bot\qzone_posts.jsonl")
HOME = "https://user.qzone.qq.com/100000001"


async def _post(text: str) -> bool:
    targets = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list", timeout=10).read())
    page = next((t for t in targets if "user.qzone.qq.com" in str(t.get("url"))), None)
    if not page:
        print("没有空间页")
        return False
    async with websockets.connect(page["webSocketDebuggerUrl"], max_size=64 * 1024 * 1024) as ws:
        n = 0

        async def send(m, p=None):
            nonlocal n
            n += 1
            await ws.send(json.dumps({"id": n, "method": m, "params": p or {}}))
            while True:
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=60))
                if msg.get("id") == n:
                    return msg

        async def js(expr: str) -> str:
            r = await send("Runtime.evaluate", {"expression": expr, "returnByValue": True})
            return str(r.get("result", {}).get("result", {}).get("value"))

        await send("Page.enable")
        await send("Page.bringToFront")
        await send("Page.navigate", {"url": HOME})
        await asyncio.sleep(8)

        # 等输入框出现
        for _ in range(8):
            found = await js("!!([...document.querySelectorAll('div,span,p')].find(e => (e.innerText||'').trim().startsWith('说点儿什么') && e.offsetParent !== null))")
            if str(found).lower() == "true":
                break
            await asyncio.sleep(3)
        print("有输入框:", found)

        # 点开并聚焦编辑器
        focus_js = """
        (() => {
          const els = [...document.querySelectorAll('div,span,p')];
          const hit = els.find(e => (e.innerText||'').trim().startsWith('说点儿什么') && e.offsetParent !== null);
          if (hit) hit.click();
          const eds = [...document.querySelectorAll('div[contenteditable=true]')].filter(e => e.offsetParent !== null);
          if (!eds.length) return 'no-editor';
          const ed = eds[0];
          ed.focus();
          const r = ed.getBoundingClientRect();
          return JSON.stringify({tag: ed.tagName, cls: String(ed.className).slice(0,40), x: Math.round(r.x+10), y: Math.round(r.y+12), n: eds.length});
        })()
        """
        info = await js(focus_js)
        print("编辑器:", info)
        if info in ("none", "no-editor"):
            return False
        d = json.loads(info)

        # 真鼠标点一下编辑器内部，确保有焦点
        for typ in ("mousePressed", "mouseReleased"):
            await send("Input.dispatchMouseEvent", {"type": typ, "x": d["x"], "y": d["y"], "button": "left", "clickCount": 1})
        await asyncio.sleep(0.8)
        # 真键盘逐字输入
        for ch in text:
            await send("Input.dispatchKeyEvent", {"type": "char", "text": ch})
            await asyncio.sleep(0.02)
        await asyncio.sleep(1.5)

        ok = await js("!!([...document.querySelectorAll('a,button,div,span')].find(e => (e.innerText||'').trim()==='发表' && e.offsetParent!==null))")
        print("发表按钮:", ok)
        r = await send("Page.captureScreenshot", {"format": "jpeg", "quality": 60})
        data = r.get("result", {}).get("data")
        if data:
            (SHOTS / "qzone_typed.jpg").write_bytes(base64.b64decode(data))
        if str(ok).lower() != "true":
            return False
        await js("[...document.querySelectorAll('a,button,div,span')].find(e => (e.innerText||'').trim()==='发表' && e.offsetParent!==null).click()")
        await asyncio.sleep(6)
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.time(), "date": time.strftime("%Y-%m-%d %H:%M"), "text": text, "by": "cdp"}, ensure_ascii=False) + "\n")
        return True


def post(text: str) -> bool:
    try:
        return asyncio.run(_post(text))
    except Exception as exc:
        print("异常:", type(exc).__name__, str(exc)[:100])
        return False


if __name__ == "__main__":
    print("成功" if post(" ".join(sys.argv[1:]).strip()) else "失败")
