"""观澜台：看她记得什么、现在什么样；/chat 是能跟她说说话的对话框。"""

from __future__ import annotations

import html
import json
import sqlite3
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(r"C:\bot")
DB = Path(r"C:\Users\user\.astrbot_launcher\instances\3811c59b-3360-47bc-bb3f-3db2f101f09d\core\data\plugin_data\astrbot_plugin_memory_brain\brain.db")
PORT = 8901
CHAT = BASE / "web_chat.jsonl"
CHAT_LOCK = threading.Lock()
BRIDGE_LOCK = BASE / "dsh_bridge.lock"


def mem_rows(limit: int = 30) -> list:
    try:
        c = sqlite3.connect(str(DB), timeout=8)
        rows = c.execute(
            "select id, kind, text, importance, created_at, status from memories "
            "where status is null or status not in ('archived','superseded') "
            "order by created_at desc limit ?", (limit,)
        ).fetchall()
        c.close()
        return rows
    except Exception:
        return []


def stats() -> dict:
    out = {}
    try:
        c = sqlite3.connect(str(DB), timeout=8)
        out["total"] = c.execute("select count(*) from memories").fetchone()[0]
        out["archived"] = c.execute("select count(*) from memories where status='archived'").fetchone()[0]
        out["kinds"] = dict(c.execute("select kind, count(*) from memories group by kind").fetchall())
        c.close()
    except Exception:
        out["err"] = "读不到记忆库"
    return out


def page() -> str:
    st = stats()
    rows = mem_rows(40)
    try:
        self_state = json.loads((BASE / "yy_psy.json").read_text(encoding="utf-8"))
    except Exception:
        self_state = {}
    try:
        promises = json.loads((BASE / "yy_promises.json").read_text(encoding="utf-8"))
    except Exception:
        promises = []

    body = ["<html><meta charset='utf-8'><title>漾漾 · 观澜台</title>",
            "<style>body{font-family:system-ui;background:#0f1115;color:#e6e6e6;padding:20px}"
            "h1{font-size:18px}table{border-collapse:collapse;width:100%;font-size:13px}"
            "td,th{border-bottom:1px solid #222;padding:6px;text-align:left;vertical-align:top}"
            ".k{color:#7fd1ff}small{color:#888}a{color:#7fd1ff}</style>",
            "<h1>观澜台 · 漾漾</h1>",
            "<p><a href='/chat'>→ 打开对话框，跟漾漾说话</a></p>"]
    body.append(f"<p>记忆 {st.get('total','?')} 条，归档 {st.get('archived','?')} 条 · "
                f"激素 多巴胺 {round(float(self_state.get('dopamine') or 0))} / 皮质醇 {round(float(self_state.get('cortisol') or 0))} / "
                f"催产素 {round(float(self_state.get('oxytocin') or 0))}</p>")
    if st.get("kinds"):
        body.append("<p>" + " · ".join(f"{k}:{v}" for k, v in st["kinds"].items()) + "</p>")
    if promises:
        body.append("<h2>约定</h2><ul>")
        for p in promises[-5:]:
            if not p.get("done"):
                body.append("<li>" + html.escape(str(p.get("text"))) + "</li>")
        body.append("</ul>")
    body.append("<h2>最近记得的</h2><table><tr><th>时间</th><th>类型</th><th>内容</th></tr>")
    for r in rows:
        t = time.strftime("%m-%d %H:%M", time.localtime(float(r[4] or 0)))
        body.append(f"<tr><td><small>{t}</small></td><td class=k>{html.escape(str(r[1]))}</td>"
                    f"<td>{html.escape(str(r[2])[:160])}</td></tr>")
    body.append("</table><p><small>只读面板 · 每次刷新重新读库</small></p></html>")
    return "\n".join(body)


def chat_page() -> str:
    return """<!doctype html>
<html><head><meta charset="utf-8"><title>漾漾的对话框</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{margin:0;background:#0f1115;color:#e6e6e6;font-family:system-ui;-apple-system:BlinkMacSystemFont}
header{padding:10px 16px;border-bottom:1px solid #222;display:flex;gap:12px;align-items:center}
header a{color:#7fd1ff;font-size:14px;text-decoration:none}
h1{font-size:16px;margin:0;flex:1}
#wrap{padding:14px 16px;max-width:900px;margin:0 auto}
.m{display:flex;margin:8px 0}
.m.you{justify-content:flex-end}
.b{max-width:78%;padding:9px 13px;border-radius:14px;line-height:1.55;white-space:pre-wrap;word-break:break-word;font-size:15px}
.you .b{background:#2a4b6e;color:#fff;border-bottom-right-radius:4px}
.her .b{background:#1c1f27;border-bottom-left-radius:4px}
.t{font-size:11px;color:#777;margin-top:3px}
.her .t{text-align:left}.you .t{text-align:right}
#bar{position:sticky;bottom:0;background:#0f1115;border-top:1px solid #222;padding:10px 16px}
#form{display:flex;gap:8px;max-width:900px;margin:0 auto}
#t{flex:1;background:#1c1f27;border:1px solid #333;border-radius:10px;color:#eee;padding:10px;font-size:15px;min-height:20px}
#send{background:#2a4b6e;color:#fff;border:0;border-radius:10px;padding:0 18px;font-size:15px;cursor:pointer}
#send:disabled{opacity:.5}
#hint{font-size:12px;color:#888;text-align:center;height:16px}
</style></head>
<body>
<header><a href="/">← 观澜台</a><h1>漾漾的对话框</h1></header>
<div id="wrap"><div id="msgs"></div><div id="hint"></div></div>
<div id="bar"><form id="form"><textarea id="t" rows="1" placeholder="跟漾漾说点什么…"></textarea><button id="send">发送</button></form></div>
<script>
let last=-1, busy=false;
const box=document.getElementById('msgs'), hint=document.getElementById('hint');
const ta=document.getElementById('t'), btn=document.getElementById('send');
function fmt(ts){const d=new Date(ts*1000);return d.toLocaleString('zh-CN',{hour12:false});}
function add(m){
  const w=document.createElement('div'); w.className='m '+m.who;
  const i=document.createElement('div');
  const b=document.createElement('div'); b.className='b'; b.textContent=m.text;
  const t=document.createElement('div'); t.className='t'; t.textContent=fmt(m.t);
  i.appendChild(b); i.appendChild(t); w.appendChild(i); box.appendChild(w);
}
async function load(){
  try{
    const r=await fetch('/chat/history?after='+last); const j=await r.json();
    for(const m of j.msgs){ add(m); last=m.i; }
    if(j.msgs && j.msgs.length) window.scrollTo(0, document.body.scrollHeight);
    if(!busy) hint.textContent = j.busy ? '漾漾正在想…' : '';
  }catch(e){}
}
async function send(ev){
  if(ev) ev.preventDefault();
  if(busy) return;
  const text=ta.value.trim(); if(!text) return;
  busy=true; btn.disabled=true; ta.value=''; hint.textContent='漾漾正在想…';
  try{
    const r=await fetch('/chat/send',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})});
    const j=await r.json();
    if(!j.ok) hint.textContent = j.err || '她没回上，再试一次？';
  }catch(e){ hint.textContent='连不上观澜台'; }
  busy=false; btn.disabled=false; await load(); hint.textContent='';
  ta.focus();
}
document.getElementById('form').addEventListener('submit',send);
ta.addEventListener('keydown',function(e){ if(e.key==='Enter' && !e.shiftKey){ e.preventDefault(); send(); }});
load(); setInterval(load,1500);
</script></body></html>"""


def chat_add(who: str, text: str) -> None:
    with CHAT_LOCK:
        with CHAT.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"t": time.time(), "who": who, "text": text}, ensure_ascii=False) + "\n")


def chat_rows() -> list:
    out = []
    try:
        lines = CHAT.read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return out
    for i, line in enumerate(lines):
        try:
            d = json.loads(line)
        except Exception:
            continue
        d["i"] = i
        out.append(d)
    return out


_BUSY = {"on": False}


def web_ask(text: str, timeout: float = 300.0) -> str:
    """走和 QQ 同一条 dsh_bridge（her profile、private 会话）。"""
    import sys

    if r"C:\bot" not in sys.path:
        sys.path.insert(0, r"C:\bot")
    import dsh_bridge

    _BUSY["on"] = True
    try:
        # 排队锁已经在 dsh_bridge.call 里了，这里别再锁一道
        reply, _sid = dsh_bridge.call(text, timeout, "private")
        return str(reply or "")
    except Exception as exc:
        print("web_ask 出错", type(exc).__name__, str(exc)[:100])
        return ""
    finally:
        _BUSY["on"] = False


class H(BaseHTTPRequestHandler):
    def _send(self, code: int, data: bytes, ctype: str) -> None:
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except Exception:
            pass

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path in ("/", "/dash"):
            self._send(200, page().encode("utf-8"), "text/html; charset=utf-8")
        elif u.path == "/chat":
            self._send(200, chat_page().encode("utf-8"), "text/html; charset=utf-8")
        elif u.path == "/chat/history":
            try:
                after = int((q.get("after") or ["-1"])[0])
            except Exception:
                after = -1
            rows = [r for r in chat_rows() if r.get("i", 0) > after][-200:]
            data = json.dumps({"msgs": rows, "busy": _BUSY["on"]}, ensure_ascii=False).encode("utf-8")
            self._send(200, data, "application/json; charset=utf-8")
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/chat/send":
            try:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n).decode("utf-8"))
                text = str(body.get("text") or "").strip()[:2000]
            except Exception:
                text = ""
            if not text:
                self._send(400, json.dumps({"ok": False, "err": "空消息"}).encode("utf-8"), "application/json")
                return
            chat_add("you", text)
            reply = web_ask(text)
            if reply:
                chat_add("her", reply)
                out = {"ok": True}
            else:
                out = {"ok": False, "err": "漾漾没回上，稍后再试"}
            self._send(200, json.dumps(out, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
        else:
            self._send(404, b"not found", "text/plain")

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
