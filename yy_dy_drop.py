"""把视频‘拖’进创作页的投放区（CDP drag&drop，真文件）。"""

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

        async def send(method, params=None):
            nonlocal n
            n += 1
            await s.send(json.dumps({"id": n, "method": method, "params": params or {}}))
            while True:
                msg = json.loads(await asyncio.wait_for(s.recv(), timeout=60))
                if msg.get("id") == n:
                    return msg

        await send("Page.enable")
        await send("DOM.enable")
        await send("Runtime.enable")

        data = {"items": [], "files": [video], "dragOperationsMask": 1}
        for typ in ("dragEnter", "dragOver", "drop"):
            r = await send("Input.dispatchDragEvent", {"type": typ, "x": 760, "y": 400, "data": data})
            print(typ, json.dumps(r.get("error") or "ok"))
            await asyncio.sleep(0.5)
        await asyncio.sleep(3)


if __name__ == "__main__":
    asyncio.run(main())
