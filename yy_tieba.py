"""她的贴吧眼睛：用 9336 那个已登录的浏览器看帖（只读）。"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

import websocket

PORT = 9336


def _page() -> dict:
    tabs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list", timeout=10).read())
    pages = [t for t in tabs if t.get("type") == "page"]
    if not pages:
        raise RuntimeError("浏览器没有页面")
    return pages[0]


class _WS:
    def __init__(self) -> None:
        self.p = _page()
        self.ws = websocket.create_connection(self.p["webSocketDebuggerUrl"], timeout=30)
        self.i = 0
        self.cmd("Page.enable")
        self.cmd("Runtime.enable")

    def cmd(self, method: str, params: dict | None = None, timeout: int = 40):
        self.i += 1
        rid = self.i
        self.ws.send(json.dumps({"id": rid, "method": method, "params": params or {}}))
        end = time.time() + timeout
        while time.time() < end:
            try:
                msg = json.loads(self.ws.recv())
            except Exception:
                break
            if msg.get("id") == rid:
                return msg
        return {}

    def js(self, expr: str, timeout: int = 30):
        r = self.cmd("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True}, timeout)
        return (r.get("result") or {}).get("result", {}).get("value")

    def goto(self, url: str, wait: float = 6.0) -> None:
        self.cmd("Page.navigate", {"url": url})
        time.sleep(wait)

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:
            pass


def _bar_url(name: str) -> str:
    return "https://tieba.baidu.com/f?kw=" + urllib.parse.quote(name)


def list_bar(name: str, limit: int = 15, page: int = 1) -> str:
    b = _WS()
    try:
        b.goto(_bar_url(name) + ("&pn=%d" % ((int(page) - 1) * 50) if int(page) > 1 else ""))
        # 切到"最新"
        try:
            b.js("""(() => {
              const el = [...document.querySelectorAll('a,div,span,li')].find(e => (e.innerText||'').trim() === '最新');
              if (el) { el.click(); return 'clicked'; }
              return 'no-tab';
            })()""")
            time.sleep(3)
        except Exception:
            pass
        title = b.js("document.title")
        data = b.js("""(() => {
          const out = [];
          const seen = new Set();
          const NL = String.fromCharCode(10);
          const cards = [...document.querySelectorAll('.thread-card-wrapper')];
          for (const card of cards) {
            const a = card.querySelector('a[href*="/p/"]');
            if (!a) continue;
            const h = a.getAttribute('href') || '';
            if (!h || seen.has(h)) continue;
            const lines = (card.innerText || '').split(NL).map(x => x.trim()).filter(Boolean);
            const cand = lines.slice(0, 6).filter(x => x.length >= 6 && !x.startsWith('回复') && !x.startsWith('关注'));
            const title = (cand.sort((x, y) => y.length - x.length)[0] || lines[0] || '').slice(0, 50);
            seen.add(h);
            out.push({title, url: h.startsWith('http') ? h : ('https://tieba.baidu.com' + h)});
          }
          return out;
        })()""")
        if isinstance(data, list) and data:
            # 再滚两次，多捞几页（页面是懒加载的）
            for _ in range(2):
                b.js("""(() => { const cs=[...document.querySelectorAll('.thread-card-wrapper')]; const last=cs[cs.length-1]; if(last) last.scrollIntoView({block:'end'}); })()""")
                time.sleep(1.5)
                more = b.js("""(() => {
                  const out = [];
                  const NL = String.fromCharCode(10);
                  for (const card of [...document.querySelectorAll('.thread-card-wrapper')]) {
                    const a = card.querySelector('a[href*="/p/"]');
                    if (!a) continue;
                    const h = a.getAttribute('href') || '';
                    const lines = (card.innerText || '').split(NL).map(x => x.trim()).filter(Boolean);
                    const cand = lines.slice(0, 6).filter(x => x.length >= 6 && !x.startsWith('回复') && !x.startsWith('关注'));
                    const title = (cand.sort((x, y) => y.length - x.length)[0] || lines[0] || '').slice(0, 50);
                    out.push({title, url: h.startsWith('http') ? h : ('https://tieba.baidu.com' + h)});
                  }
                  return out;
                })()""") or []
                have = {x["url"] for x in data}
                for x in more:
                    if x["url"] not in have:
                        data.append(x)
                        have.add(x["url"])
        if not isinstance(data, list) or not data:
            body = b.js("(document.body.innerText||'').slice(0,400)")
            return f"没读到帖子列表（{title}）：{body}"
        lines = [f"【{name} 吧】" + str(title)[:40]]
        for i, d in enumerate(data[:limit], 1):
            lines.append(f"{i}. {d['title'][:40]}  {d['url']}")
        return "\n".join(lines)
    finally:
        b.close()


def read_thread(url: str, limit: int = 12) -> str:
    if not url.startswith("http"):
        url = "https://tieba.baidu.com" + url
    b = _WS()
    try:
        b.goto(url, wait=7)
        title = b.js("document.title")
        body = b.js("(document.body.innerText||'')") or ""
        lines = []
        for ln in str(body).splitlines():
            s = ln.strip()
            if not s or len(s) < 4:
                continue
            if s in ("回复", "赞", "分享", "关注", "收藏", "举报"):
                continue
            if s.isdigit():
                continue
            lines.append(s[:120])
            if len(lines) >= limit * 3:
                break
        if not lines:
            return f"没读到正文（{title}）"
        out = [f"【{str(title)[:50]}】"]
        out.extend(lines[:limit * 2])
        return "\n".join(out)
    finally:
        b.close()


def search(kw: str, limit: int = 10) -> str:
    url = "https://tieba.baidu.com/f/search/res?ie=utf-8&qw=" + urllib.parse.quote(kw)
    b = _WS()
    try:
        b.goto(url)
        data = b.js(
            """(() => {
              const out = [];
              for (const a of [...document.querySelectorAll('a')]) {
                const t = (a.innerText||'').trim();
                const h = a.getAttribute('href')||'';
                if (t.length >= 6 && h.includes('/p/')) {
                  out.push({title: t.slice(0,50), url: h.startsWith('http') ? h : ('https://tieba.baidu.com'+h)});
                }
                if (out.length >= %d) break;
              }
              return out;
            })()""" % limit,
        )
        if not isinstance(data, list) or not data:
            body = b.js("(document.body.innerText||'').slice(0,400)")
            return f"没搜到：「{kw}」 {body}"
        out = [f"【贴吧搜「{kw}」】"]
        for i, d in enumerate(data, 1):
            out.append(f"{i}. {d['title']}  {d['url']}")
        return "\n".join(out)
    finally:
        b.close()


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("用法：yy_tieba.py bar 名字 | yy_tieba.py read URL | yy_tieba.py search 关键词")
        raise SystemExit
    op = sys.argv[1]
    if op == "bar":
        print(list_bar(sys.argv[2]))
    elif op == "read":
        print(read_thread(sys.argv[2]))
    elif op == "search":
        print(search(sys.argv[2]))
    else:
        print("不认识的：", op)
