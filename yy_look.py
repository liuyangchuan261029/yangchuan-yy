"""让她看抖音：不开窗口，用后台浏览器读页面。"""

from __future__ import annotations

import asyncio
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import websockets

PORT = 9334
BASE = Path(r"C:\bot")
ROOT = Path(r"C:\Users\user\.dsh\profiles\her\node_modules\dsh-douyin-watch")


async def read_url(url: str, wait: int = 9) -> str:
    """在后台浏览器新开一页，读文字。"""
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}/json/new?{urllib.parse.quote(url, safe='')}", method="PUT")
        ws_url = json.loads(urllib.request.urlopen(req, timeout=20).read())["webSocketDebuggerUrl"]
    except Exception as exc:
        return f"打不开后台浏览器：{type(exc).__name__}"
    async with websockets.connect(ws_url, max_size=64 * 1024 * 1024) as ws:
        n = 0

        async def send(m, p=None):
            nonlocal n
            n += 1
            await ws.send(json.dumps({"id": n, "method": m, "params": p or {}}))
            while True:
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=40))
                if msg.get("id") == n:
                    return msg

        await send("Page.enable")
        await asyncio.sleep(wait)
        r = await send("Runtime.evaluate", {
            "expression": "JSON.stringify({t:document.title,u:location.href,x:(document.body?document.body.innerText:'').slice(0,800)})",
            "returnByValue": True,
        })
        try:
            d = json.loads(str(r.get("result", {}).get("result", {}).get("value")))
        except Exception:
            return "页面读不出来"
        txt = " ".join(str(d.get("x") or "").split())
        return f"{d.get('t')} | {txt[:600]}"


def feed() -> str:
    import subprocess

    node = r"C:\deepseek\resources\runtime\primary-runtime\dependencies\node\bin\node.exe"
    try:
        p = subprocess.run([node, str(ROOT / "tools" / "feed-pick.mjs"), "--limit", "5"],
                           capture_output=True, timeout=120, cwd=str(ROOT))
        out = (p.stdout or b"").decode("utf-8", "ignore")
        lines = [l.strip() for l in out.splitlines() if l.strip().startswith(tuple("12345"))]
        return "\n".join(lines[:5]) or "没刷到东西"
    except Exception as exc:
        return f"刷不动：{type(exc).__name__}"


def main() -> None:
    arg = " ".join(sys.argv[1:]).strip()
    if not arg:
        print("用法：douyin <链接>  或  douyin（不带参数=看推荐流）")
        return
    if arg.startswith("http"):
        print(asyncio.run(read_url(arg)))
    else:
        print(feed())


if __name__ == "__main__":
    main()
