"""跟抖音创作页对话的小driver（钉住一个 tab，不新开、不抢别人的页）。

用法:
  python yy_dy_drive.py open <url>       # 新开一个 tab 并钉住它
  python yy_dy_drive.py js "<表达式>"
  python yy_dy_drive.py text [n]         # 页面可见文字
  python yy_dy_drive.py shot <名字>
  python yy_dy_drive.py href
  python yy_dy_drive.py click "<文字>"    # 找文字相同的元素，真鼠标点
  python yy_dy_drive.py mclick <x> <y>   # 真鼠标点坐标
  python yy_dy_drive.py file <选择器> <本地文件>
  python yy_dy_drive.py frames           # 列出所有 frame 和各自 url
  python yy_dy_drive.py ftext <序号>      # 打印某个 frame 的文字
"""

from __future__ import annotations

import asyncio
import base64
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import websockets

PORT = 9334
SHOTS = Path(r"C:\bot\home\screens")
PIN = Path(r"C:\bot\.dy_target.txt")
MARK = "creator.douyin.com"


def pages() -> list:
    raw = urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list", timeout=10).read()
    return [p for p in json.loads(raw) if p.get("type") == "page"]


def create_tab(url: str) -> str:
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT}/json/new?{urllib.parse.quote(url, safe='')}", method="PUT"
    )
    d = json.loads(urllib.request.urlopen(req, timeout=20).read())
    PIN.write_text(d["id"], encoding="utf-8")
    return d["webSocketDebuggerUrl"]


def pick() -> tuple[str, str]:
    """优先用钉住的 tab；否则找创作页；绝不自己新开。"""
    if PIN.exists():
        tid = PIN.read_text(encoding="utf-8").strip()
        for p in pages():
            if p.get("id") == tid:
                return p["webSocketDebuggerUrl"], tid
    for _ in range(8):
        for p in pages():
            if MARK in (p.get("url") or ""):
                try:
                    PIN.write_text(p["id"], encoding="utf-8")
                except Exception:
                    pass
                return p["webSocketDebuggerUrl"], p["id"]
        time.sleep(1)
    raise SystemExit("没有创作页的标签页，先用 open 开一个")


class Tab:
    def __init__(self, ws_url: str):
        self.ws_url = ws_url
        self.n = 0

    async def __aenter__(self):
        self.ws = await websockets.connect(self.ws_url, max_size=80 * 1024 * 1024)
        await self.send("Page.enable")
        await self.send("DOM.enable")
        await self.send("Runtime.enable")
        return self

    async def __aexit__(self, *a):
        await self.ws.close()

    async def send(self, method: str, params: dict | None = None) -> dict:
        self.n += 1
        await self.ws.send(json.dumps({"id": self.n, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(await asyncio.wait_for(self.ws.recv(), timeout=120))
            if msg.get("id") == self.n:
                return msg

    async def js(self, expr: str, ctx: int | None = None):
        p = {"expression": expr, "returnByValue": True, "awaitPromise": True, "userGesture": True}
        if ctx:
            p["contextId"] = ctx
        r = await self.send("Runtime.evaluate", p)
        res = r.get("result", {})
        if res.get("exceptionDetails"):
            return "ERR " + json.dumps(res["exceptionDetails"], ensure_ascii=False)[:300]
        return res.get("result", {}).get("value")

    async def shot(self, name: str) -> str:
        r = await self.send("Page.captureScreenshot", {"format": "png"})
        data = r.get("result", {}).get("data")
        if not data:
            return "no-shot"
        SHOTS.mkdir(parents=True, exist_ok=True)
        p = SHOTS / name
        p.write_bytes(base64.b64decode(data))
        return str(p)

    async def set_file(self, selector: str, path: str) -> str:
        doc = await self.send("DOM.getDocument", {"depth": -1})
        root = doc.get("result", {}).get("root", {}).get("nodeId")
        q = await self.send("DOM.querySelector", {"nodeId": root, "selector": selector})
        node = q.get("result", {}).get("nodeId") or 0
        if not node:
            return "no-node"
        await self.send("DOM.setFileInputFiles", {"nodeId": node, "files": [path]})
        return "file-set"

    async def frame_list(self) -> list:
        r = await self.send("Page.getFrameTree")
        out = []

        def walk(f):
            out.append((f["frame"]["id"], f["frame"].get("url", "")))
            for c in f.get("childFrames", []) or []:
                walk(c)

        walk(r.get("result", {}).get("frameTree", {}))
        return out


async def main() -> None:
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return
    cmd = args[0]
    if cmd == "open":
        url = args[1] if len(args) > 1 else "https://creator.douyin.com/creator-micro/content/upload"
        print(create_tab(url))
        return
    ws, tid = pick()
    async with Tab(ws) as t:
        if cmd == "js":
            print(json.dumps(await t.js(args[1]), ensure_ascii=False))
        elif cmd == "text":
            n = int(args[1]) if len(args) > 1 else 2500
            print(await t.js(f"(document.body.innerText||'').replace(/\\n{{2,}}/g,'\\n').slice(0,{n})"))
        elif cmd == "href":
            print(await t.js("location.href"))
        elif cmd == "shot":
            print(await t.shot(args[1] if len(args) > 1 else "drive.png"))
        elif cmd == "click":
            target = args[1]
            expr = """(() => {
              const want = TARGET;
              const els = [...document.querySelectorAll('button,a,span,div,li,label,p')]
                .filter(el => el.offsetParent !== null && (el.innerText||'').trim() === want);
              if (!els.length) return 'not-found';
              const el = els[els.length-1];
              el.scrollIntoView({block:'center'});
              const r = el.getBoundingClientRect();
              return JSON.stringify({x: Math.round(r.x+r.width/2), y: Math.round(r.y+r.height/2)});
            })()""".replace("TARGET", json.dumps(target, ensure_ascii=False))
            pos = await t.js(expr)
            print("pos", pos)
            if isinstance(pos, str) and pos.startswith("{"):
                d = json.loads(pos)
                for typ in ("mouseMoved", "mousePressed", "mouseReleased"):
                    p = {"type": typ, "x": d["x"], "y": d["y"], "button": "left", "clickCount": 1}
                    if typ != "mouseMoved":
                        p["buttons"] = 1 if typ == "mousePressed" else 0
                    await t.send("Input.dispatchMouseEvent", p)
                    await asyncio.sleep(0.06)
                print("clicked", d["x"], d["y"])
        elif cmd == "mclick":
            x, y = float(args[1]), float(args[2])
            for typ in ("mouseMoved", "mousePressed", "mouseReleased"):
                p = {"type": typ, "x": x, "y": y, "button": "left", "clickCount": 1}
                if typ != "mouseMoved":
                    p["buttons"] = 1 if typ == "mousePressed" else 0
                await t.send("Input.dispatchMouseEvent", p)
                await asyncio.sleep(0.06)
            print("mclick", x, y)
        elif cmd == "type":
            await t.send("Input.insertText", {"text": args[1]})
            print("typed", len(args[1]))
        elif cmd == "file":
            print(await t.set_file(args[1], args[2]))
        elif cmd == "size":
            print(await t.js("JSON.stringify({w:innerWidth,h:innerHeight,dpr:devicePixelRatio})"))
        elif cmd == "frames":
            for i, (fid, url) in enumerate(await t.frame_list()):
                print(i, fid[:12], url[:110])
        elif cmd == "ftext":
            idx = int(args[1])
            fl = await t.frame_list()
            fid, url = fl[idx]
            r = await t.send("Page.createIsolatedWorld", {"frameId": fid, "worldName": "yyProbe"})
            ctx = r.get("result", {}).get("executionContextId")
            print("frame", idx, url[:80])
            print(await t.js("(document.body&&document.body.innerText||'').replace(/\\n{2,}/g,'\\n').slice(0,2000)", ctx))
        else:
            print("?")


if __name__ == "__main__":
    asyncio.run(main())
