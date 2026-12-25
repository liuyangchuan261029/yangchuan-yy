import asyncio, json, urllib.parse, urllib.request
import websockets
PORT = 9334
URL = "https://www.douyin.com/user/self"
async def main():
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/json/new?{urllib.parse.quote(URL, safe='')}", method="PUT")
    info = json.loads(urllib.request.urlopen(req, timeout=20).read())
    ws_url = info["webSocketDebuggerUrl"]
    async with websockets.connect(ws_url, max_size=64*1024*1024) as ws:
        n = 0
        async def send(m, p=None):
            nonlocal n; n += 1
            await ws.send(json.dumps({"id": n, "method": m, "params": p or {}}))
            while True:
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=60))
                if msg.get("id") == n: return msg
        await send("Page.enable")
        await asyncio.sleep(10)
        js = """JSON.stringify({u:location.href, t:document.title, x:(document.body?document.body.innerText:'').slice(0,600), a:Array.from(document.querySelectorAll('a[href*="/video/"]')).slice(0,15).map(a=>({h:a.getAttribute('href'),t:(a.innerText||'').slice(0,60)}))})"""
        r = await send("Runtime.evaluate", {"expression": js, "returnByValue": True})
        v = r.get("result",{}).get("result",{}).get("value")
        print(v)
asyncio.run(main())
