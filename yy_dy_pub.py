"""她把视频发到抖音：塞视频 → 填文案 → 设可见性 → 点发布。"""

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
BASE = Path(r"C:\bot")
SHOTS = BASE / "home" / "screens"
LOG = BASE / "yy_dy.log"
UPLOAD_URL = "https://creator.douyin.com/creator-micro/content/upload"

FILL_JS = """
(() => {
  const out = {};
  const vis = [...document.querySelectorAll('input, textarea, [contenteditable=true]')]
      .filter(el => el.offsetParent !== null);
  const t = vis.find(el => (el.placeholder || '').includes('标题') || (el.placeholder || '').includes('作品描述'));
  if (t) {
    t.focus();
    if (t.tagName === 'TEXTAREA' || t.tagName === 'INPUT') {
      t.value = DESC_V;
      t.dispatchEvent(new Event('input', { bubbles: true }));
      t.dispatchEvent(new Event('change', { bubbles: true }));
    } else {
      t.innerText = DESC_V;
      t.dispatchEvent(new InputEvent('input', { bubbles: true, data: DESC_V }));
    }
    out.desc = true;
  }
  const want = VIS_V;
  const labels = [...document.querySelectorAll('label, span, div')]
      .filter(el => (el.innerText || '').trim() === want && el.offsetParent !== null);
  if (labels.length) { labels[0].click(); out.vis = want; }
  return JSON.stringify(out);
})()
"""

CLICK_PUBLISH = """
(() => {
  const btns = [...document.querySelectorAll('button')]
    .filter(el => (el.innerText || '').trim() === '发布' && el.offsetParent !== null);
  if (btns.length) { btns[0].click(); return 'clicked'; }
  return 'not-found';
})()
"""


def log(msg: str) -> None:
    try:
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write(f"[{time.strftime('%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass


FFMPEG = Path(r"C:\bot\ffmpeg\ffmpeg.exe")


def _has_audio(video: Path) -> bool:
    try:
        import subprocess as _sp

        r = _sp.run([str(FFMPEG), "-i", str(video)], capture_output=True, text=True, timeout=90)
        return "Audio:" in (r.stderr or "")
    except Exception:
        return False


def ensure_audio(video: Path) -> Path:
    """保证视频有声音：没有音轨就混一段免版权配乐进去。"""
    if _has_audio(video):
        return video
    try:
        import subprocess as _sp
        import sys as _sys

        _sys.path.insert(0, r"C:\bot")
        import yy_music

        bgm = yy_music.get("温柔")
        if not bgm:
            return video
        out = video.with_name(video.stem + "_bgm.mp4")
        r = _sp.run([
            str(FFMPEG), "-y", "-i", str(video), "-stream_loop", "-1", "-i", str(bgm),
            "-map", "0:v:0", "-map", "1:a:0", "-shortest",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
            "-af", "volume=0.55",
            str(out),
        ], capture_output=True, timeout=300)
        if out.exists() and out.stat().st_size > 20000:
            log("混入配乐：" + bgm.name)
            return out
    except Exception:
        pass
    return video


def strip_audio(video: Path) -> Path:
    """发抖音前去掉原音轨，只用抖音自带的音乐。"""
    try:
        import subprocess as _sp

        out = video.with_name(video.stem + "_mute.mp4")
        if out.exists() and out.stat().st_mtime > video.stat().st_mtime:
            return out
        r = _sp.run([str(FFMPEG), "-y", "-i", str(video), "-an", "-c:v", "copy", str(out)],
                    capture_output=True, timeout=180)
        if out.exists() and out.stat().st_size > 10000:
            log("去音轨：" + out.name)
            return out
    except Exception:
        pass
    return video


def new_tab(url: str) -> str:
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/json/new?{urllib.parse.quote(url, safe='')}", method="PUT")
    return json.loads(urllib.request.urlopen(req, timeout=20).read())["webSocketDebuggerUrl"]


async def publish(video: Path, desc: str, visibility: str = "公开", submit: bool = True, music: str = "") -> dict:
    video = ensure_audio(Path(video))
    ws_url = new_tab(UPLOAD_URL)
    async with websockets.connect(ws_url, max_size=60 * 1024 * 1024) as ws:
        n = 0

        async def send(m, p=None):
            nonlocal n
            n += 1
            await ws.send(json.dumps({"id": n, "method": m, "params": p or {}}))
            while True:
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=90))
                if msg.get("id") == n:
                    return msg

        async def js(expr: str) -> str:
            r = await send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True})
            return str(r.get("result", {}).get("result", {}).get("value"))

        async def shot(name: str) -> None:
            r = await send("Page.captureScreenshot", {"format": "png"})
            data = r.get("result", {}).get("data")
            if data:
                SHOTS.mkdir(parents=True, exist_ok=True)
                (SHOTS / name).write_bytes(base64.b64decode(data))

        await send("Page.enable")
        await send("DOM.enable")

        node_id = 0
        for _ in range(12):
            await asyncio.sleep(6)
            doc = await send("DOM.getDocument", {"depth": -1})
            root = doc.get("result", {}).get("root", {}).get("nodeId")
            q = await send("DOM.querySelector", {"nodeId": root, "selector": "input[type=file]"})
            node_id = q.get("result", {}).get("nodeId") or 0
            if node_id:
                break
        if not node_id:
            await shot("pub_nofile.png")
            log("发布失败：找不到上传控件")
            return {"ok": False, "why": "no-file-input"}

        await send("DOM.setFileInputFiles", {"nodeId": node_id, "files": [str(video)]})
        log(f"发布：视频已塞入 {video.name}")

        # 等上传完成（最多 4 分钟）
        for i in range(24):
            await asyncio.sleep(10)
            state = await js("JSON.stringify({href:location.href, txt:(document.body.innerText||'').slice(0,200)})")
            if "上传成功" in state or "content/post/video" in state:
                break

        await asyncio.sleep(3)
        print("填表:", await js(FILL_JS.replace("DESC_V", json.dumps(desc)).replace("VIS_V", json.dumps(visibility))))
        await asyncio.sleep(2)
        await shot("pub_filled.png")

        music_keyword = (music or "").strip()
        if music_keyword:
            # 打开"选择音乐"，搜关键词，选第一首（她自己定关键词）
            open_js = """(() => {
              const pick = [...document.querySelectorAll('div,span,button,a')]
                .find(e => { const t = (e.textContent||'').trim();
                             return (t === '选择音乐' || t === '添加音乐' || t === '配乐') && e.getBoundingClientRect().width > 10; });
              if (!pick) return 'no-entry';
              pick.click();
              return 'clicked';
            })()"""
            r1 = await js(open_js)
            log(f"音乐：入口 {r1}")
            await asyncio.sleep(3)
            search_js = """(() => {
              const kw = %s;
              const inputs = [...document.querySelectorAll('input')].filter(i => {
                const ph = (i.placeholder||'') + (i.getAttribute('aria-label')||'');
                return ph.includes('搜索') || ph.includes('音乐');
              });
              if (!inputs.length) {
                const all = [...document.querySelectorAll('input,textarea,[contenteditable=true]')]
                  .map(i => (i.placeholder||'') + '|' + (i.getAttribute('aria-label')||'') + '|' + i.tagName);
                const texts = [...document.querySelectorAll('div,span')].map(e => (e.textContent||'').trim())
                  .filter(t => t.length > 1 && t.length < 12).slice(0, 40);
                return 'no-input|' + JSON.stringify({all: all.slice(0,10), texts: texts});
              }
              const el = inputs[0];
              el.focus();
              const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
              setter.call(el, kw);
              el.dispatchEvent(new Event('input', {bubbles: true}));
              el.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', code: 'Enter', keyCode: 13, bubbles: true}));
              return 'typed';
            })()""" % repr(music_keyword)
            r2 = await js(search_js)
            log(f"音乐：搜索 {r2}")
            await asyncio.sleep(5)
            pick_js = """(() => {
              const rows = [...document.querySelectorAll('div,li')].filter(e => {
                const r = e.getBoundingClientRect();
                return r.width > 150 && r.height > 30 && r.height < 90 && (e.textContent||'').trim().length > 2;
              });
              const cand = rows.find(e => /\\d{1,2}:\\d{2}/.test(e.textContent||''));
              if (!cand) return 'no-item';
              const name = (cand.textContent||'').trim().slice(0, 30);
              cand.click();
              return 'picked:' + name;
            })()"""
            r3 = await js(pick_js)
            log(f"音乐：挑选 {r3}")
            await asyncio.sleep(3)
            use_js = """(() => {
              const b = [...document.querySelectorAll('button,div,span')]
                .find(e => { const t=(e.textContent||'').trim(); return t === '使用' || t === '确定' || t === '完成'; });
              if (!b) return 'no-confirm';
              b.click();
              return 'confirmed';
            })()"""
            r4 = await js(use_js)
            log(f"音乐：确认 {r4}")
            await asyncio.sleep(2)

        if submit:
            r = await js(CLICK_PUBLISH)
            print("点发布:", r)
            log(f"发布：点了发布（{visibility}）")
            await asyncio.sleep(12)
            await shot("pub_after.png")
            url = await js("location.href")
            return {"ok": "clicked" in r, "url": url, "visibility": visibility}
        return {"ok": True, "staged": True}


if __name__ == "__main__":
    video = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE / "test_clip.mp4"
    desc = sys.argv[2] if len(sys.argv) > 2 else "测试一下"
    vis = sys.argv[3] if len(sys.argv) > 3 else "公开"
    submit = (sys.argv[4] != "draft") if len(sys.argv) > 4 else True
    print(asyncio.run(publish(video, desc, vis, submit)))
