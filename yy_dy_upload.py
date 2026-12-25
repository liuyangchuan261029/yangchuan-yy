"""用真·文件选择器把视频塞进创作页：点【上传视频】→ 拦下选择框 → 填文件。"""

from __future__ import annotations

import asyncio
import json
import sys
import urllib.request
from pathlib import Path

import websockets

PORT = 9334
PIN = Path(r"C:\bot\.dy_target.txt")


def pages() -> list:
    raw = urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list", timeout=10).read()
    return [p for p in json.loads(raw) if p.get("type") == "page"]


def pinned() -> str:
    tid = PIN.read_text(encoding="utf-8").strip()
    for p in pages():
        if p.get("id") == tid:
            return p["webSocketDebuggerUrl"]
    raise SystemExit("钉住的 tab 不在了")


async def main() -> None:
    video = sys.argv[1]
    ws = pinned()
    async with websockets.connect(ws, max_size=80 * 1024 * 1024) as s:
        n = 0
        events = []

        async def send(method, params=None):
            nonlocal n
            n += 1
            await s.send(json.dumps({"id": n, "method": method, "params": params or {}}))
            while True:
                msg = json.loads(await asyncio.wait_for(s.recv(), timeout=60))
                if msg.get("id") == n:
                    return msg
                if msg.get("method"):
                    events.append(msg)

        async def js(expr):
            r = await send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True, "userGesture": True})
            return r.get("result", {}).get("result", {}).get("value")

        await send("Page.enable")
        await send("DOM.enable")
        await send("Runtime.enable")
        await send("Page.setInterceptFileChooserDialog", {"enabled": True})

        # 点“上传视频”按钮（真鼠标）
        pos = await js("""(() => {
          const b = [...document.querySelectorAll('button,div,span')]
            .filter(e => e.offsetParent !== null && (e.innerText||'').trim() === '上传视频');
          if (!b.length) return 'no';
          const el = b[b.length-1];
          el.scrollIntoView({block:'center'});
          const r = el.getBoundingClientRect();
          return JSON.stringify({x: Math.round(r.x+r.width/2), y: Math.round(r.y+r.height/2)});
        })()""")
        print("btn", pos)
        if isinstance(pos, str) and pos.startswith("{"):
            d = json.loads(pos)
            for typ in ("mouseMoved", "mousePressed", "mouseReleased"):
                p = {"type": typ, "x": d["x"], "y": d["y"], "button": "left", "clickCount": 1}
                if typ != "mouseMoved":
                    p["buttons"] = 1 if typ == "mousePressed" else 0
                await send("Input.dispatchMouseEvent", p)
                await asyncio.sleep(0.08)

        # 等 fileChooserOpened
        node = None
        for _ in range(40):
            for m in list(events):
                if m.get("method") == "Page.fileChooserOpened":
                    node = m["params"].get("backendNodeId")
                    break
            if node:
                break
            try:
                msg = json.loads(await asyncio.wait_for(s.recv(), timeout=1))
                if msg.get("method"):
                    events.append(msg)
            except asyncio.TimeoutError:
                pass
        if not node:
            print("没等到文件选择框")
            return
        r = await send("DOM.setFileInputFiles", {"backendNodeId": node, "files": [video]})
        print("set", json.dumps(r.get("error") or "ok"))
        await asyncio.sleep(3)
        print("href", await js("location.href"))


if __name__ == "__main__":
    asyncio.run(main())
