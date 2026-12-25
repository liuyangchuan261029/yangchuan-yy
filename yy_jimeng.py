"""她的即梦：文生视频。用 9337 那个已登录的浏览器，一条 10 秒。"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

import websocket

PORT = 9337
PAGE_URL = "https://jimeng.jianying.com/ai-tool/generate/?type=video"
OUTDIR = Path(r"C:\bot\画布")


def _page():
    tabs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list", timeout=10).read())
    pages = [t for t in tabs if t.get("type") == "page"]
    if not pages:
        raise RuntimeError("即梦浏览器没开（9337）")
    # 开过新窗口的话，选最大的那个页面，别挑到小窗
    best, best_w = pages[0], 0
    for t in pages:
        try:
            ws = websocket.create_connection(t["webSocketDebuggerUrl"], timeout=5)
            ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate",
                                "params": {"expression": "innerWidth", "returnByValue": True}}))
            w = 0
            for _ in range(10):
                msg = json.loads(ws.recv())
                if msg.get("id") == 1:
                    w = int((msg.get("result") or {}).get("result", {}).get("value") or 0)
                    break
            ws.close()
        except Exception:
            w = 0
        if w > best_w:
            best, best_w = t, w
    return best


class _C:
    def __init__(self) -> None:
        self.ws = websocket.create_connection(_page()["webSocketDebuggerUrl"], timeout=60)
        self.i = 0
        self.cmd("Runtime.enable")
        self.cmd("Page.enable")

    def cmd(self, method, params=None, timeout=40):
        self.i += 1
        rid = self.i
        self.ws.send(json.dumps({"id": rid, "method": method, "params": params or {}}))
        end = time.time() + timeout
        while time.time() < end:
            try:
                msg = json.loads(self.ws.recv())
            except Exception:
                return {}
            if msg.get("id") == rid:
                return msg
        return {}

    def js(self, expr, timeout=40):
        r = self.cmd("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True}, timeout)
        return (r.get("result") or {}).get("result", {}).get("value")


def logged_in(c: _C) -> bool:
    return bool(c.js("document.body.innerText.includes('开通会员') || document.body.innerText.includes('个人空间')"))


def make(prompt: str, out: str = "", wait: int = 360) -> str:
    p = str(prompt or "").strip()
    if len(p) < 4:
        return "提示词太短，说清楚点"
    try:
        c = _C()
    except Exception as exc:
        return "开不了即梦：" + str(exc)[:60]
    try:
        c.cmd("Page.navigate", {"url": PAGE_URL})
        time.sleep(10)
        if not logged_in(c):
            return "即梦登录掉了，得重新登录一次"

        # 关掉可能弹出来的推广/客服弹窗
        for _ in range(4):
            closed = c.js("""(() => {
              const m = document.querySelector('[role=dialog]');
              const masks = [...document.querySelectorAll('.lv-modal-mask, .lv-modal-wrapper')];
              if (!m && !masks.length) return false;
              if (m) {
                let w = m;
                for (let k = 0; k < 4 && w.parentElement; k++) {
                  if (String(w.className).includes('modal-wrapper') || String(w.className).includes('modal-mask')) break;
                  w = w.parentElement;
                }
                w.remove();
              }
              masks.forEach(e => e.remove());
              return true;
            })()""")
            if not closed:
                break
            time.sleep(0.8)
        time.sleep(0.5)

        box = None
        for _ in range(12):
            box = c.js("""(() => {
              let el = [...document.querySelectorAll('.tiptap')].find(e => {
                const r = e.getBoundingClientRect();
                return r.width > 150 && r.height > 20 && r.top > 0 && r.top < innerHeight;
              });
              if (!el) {
                el = [...document.querySelectorAll('textarea')].find(e => {
                  const r = e.getBoundingClientRect();
                  return r.width > 150 && r.height > 20 && r.top > 0 && r.top < innerHeight && !e.disabled;
                });
              }
              if (!el) return null;
              el.focus();
              const r = el.getBoundingClientRect();
              return {x: Math.round(r.left + r.width/2), y: Math.round(r.top + r.height/2)};
            })()""")
            if box:
                break
            time.sleep(0.8)
        if not box:
            return "找不到输入框（页面变了）"
        for kind in ("mousePressed", "mouseReleased"):
            c.cmd("Input.dispatchMouseEvent", {"type": kind, "x": box["x"], "y": box["y"],
                                              "button": "left", "clickCount": 1})
        time.sleep(0.6)
        c.cmd("Input.insertText", {"text": p})
        time.sleep(1.2)
        typed = c.js("""(() => {
          const ta = [...document.querySelectorAll('textarea')].map(e => e.value || '').join('');
          const tp = [...document.querySelectorAll('.tiptap')].map(e => e.innerText || '').join('');
          return (ta + tp).includes(%s);
        })()""" % json.dumps(p[:6]))
        if not typed:
            return "提示词没输进去（页面变了）"

        # 先按 Esc 关掉可能开着的客服面板
        c.cmd("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
        c.cmd("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
        time.sleep(0.5)
        btn = None
        for _ in range(10):
            btn = c.js("""(() => {
              const send = [...document.querySelectorAll('button[aria-label="生成"]')].find(e => {
                const r = e.getBoundingClientRect();
                return !e.disabled && r.width > 20 && r.width < 90 && r.height > 20 && r.height < 90;
              });
              if (!send) return null;
              send.scrollIntoView({block: 'center'});
              const r = send.getBoundingClientRect();
              return {x: Math.round(r.left + r.width/2), y: Math.round(r.top + r.height/2)};
            })()""")
            if btn:
                break
            time.sleep(0.6)
        if not btn:
            return "找不到发送按钮"
        c.cmd("Page.bringToFront")
        time.sleep(0.5)

        def click_send():
            c.cmd("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": btn["x"], "y": btn["y"]})
            time.sleep(0.2)
            for kind in ("mousePressed", "mouseReleased"):
                c.cmd("Input.dispatchMouseEvent", {"type": kind, "x": btn["x"], "y": btn["y"],
                                                  "button": "left", "clickCount": 1})
                time.sleep(0.1)

        click_send()
        time.sleep(2.5)
        # 没发出去（提示词还留在框里、也没开始生成）就再点一次
        still = c.js("""(() => {
          const ta = [...document.querySelectorAll('textarea')].map(e => e.value || '').join('');
          const tp = [...document.querySelectorAll('.tiptap')].map(e => e.innerText || '').join('');
          const busy = /生成中|排队/.test(document.body.innerText);
          return !busy && (ta + tp).includes(%s);
        })()""" % json.dumps(p[:6]))
        if still:
            time.sleep(0.8)
            click_send()
            time.sleep(2.5)

        # 等两秒，如果弹"安全确认"，点确认
        time.sleep(2.5)
        ok = c.js("""(() => {
          const btns = [...document.querySelectorAll('button')];
          const b = btns.find(x => (x.innerText || '').trim() === '确认');
          if (!b) return 'no-dialog';
          b.click();
          return 'confirmed';
        })()""")
        print("安全确认:", ok)
        time.sleep(1)

        before = set(c.js("""(() => [...document.querySelectorAll('video')].map(x => x.currentSrc || x.src).filter(Boolean))()""") or [])
        url = ""
        started = time.time()
        for _ in range(max(8, wait // 6)):
            time.sleep(6)
            cands = c.js("""(() => [...document.querySelectorAll('video')].map(x => x.currentSrc || x.src).filter(Boolean))()""") or []
            fresh = [x for x in cands if x not in before]
            if fresh and time.time() - started > 15:
                url = fresh[-1]
                break
        if not url:
            return "等了六分钟没出片，可能排队长或者被拦了"
        target = Path(out) if out else OUTDIR / ("即梦_" + time.strftime("%m%d_%H%M%S") + ".mp4")
        target.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        data = urllib.request.urlopen(req, timeout=180).read()
        target.write_bytes(data)
        return "出片了：" + str(target)
    finally:
        try:
            c.ws.close()
        except Exception:
            pass


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法：yy_jimeng.py \"提示词\" [输出路径]")
    else:
        print(make(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""))
