"""漾川的手机端：只读浏览 + 给她留言 + 桌宠动画。

http://<主机IP>:8899 打开，可「添加到主屏幕」当 App。
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from flask import Flask, jsonify, request, send_file

MEM_DIR = Path(
    r"C:\Users\user\.astrbot_launcher\instances"
    r"\3811c59b-3360-47bc-bb3f-3db2f101f09d\core\data\plugins\astrbot_plugin_memory"
)
MEMORY = MEM_DIR / "memory.json"
EMOTION = Path(r"C:\bot\emotion.json")
NOTES = Path(r"C:\bot\life\notes.jsonl")
THINK = Path(r"C:\bot\think")
SPRITE = Path(r"C:\bot\pet\sprite.png")
CHAT = Path(r"C:\bot\mobile_chat.jsonl")
INBOX = Path(r"C:\bot\mobile_inbox.jsonl")

try:
    import sys as _s6

    if r"C:\\bot" not in _s6.path:
        _s6.path.insert(0, r"C:\\bot")
    import token_proxy as _tp6

    _tp6.install()
except Exception:
    pass

app = Flask(__name__)

lab = {"joy": "开心", "anger": "生气", "sad": "难过", "lonely": "孤单",
       "shy": "害羞", "calm": "平静", "expect": "期待", "anxious": "焦虑"}


def _read_json(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def _lines(p: Path, n: int = 300) -> list[str]:
    try:
        return p.read_text(encoding="utf-8", errors="ignore").splitlines()[-n:]
    except Exception:
        return []


def _chat_items(limit: int = 60) -> list[dict]:
    out = []
    for line in _lines(CHAT, 400):
        try:
            d = json.loads(line)
        except Exception:
            continue
        out.append({"ts": d.get("ts") or 0, "who": d.get("who") or "她",
                    "text": str(d.get("text") or "")})
    return out[-limit:]


@app.get("/api/status")
def status():
    emo = _read_json(EMOTION, {}) or {}
    items = []
    for k, v in emo.items():
        if not isinstance(v, dict):
            continue
        items.append({"name": lab.get(k, k), "value": round(float(v.get("v") or 0), 2)})
    items.sort(key=lambda x: x["value"], reverse=True)

    notes = []
    for line in _lines(NOTES, 400)[-40:]:
        try:
            d = json.loads(line)
        except Exception:
            continue
        notes.append({"ts": d.get("ts") or 0, "text": str(d.get("text") or ""),
                      "kind": str(d.get("kind") or "")})
    notes = notes[-8:][::-1]

    mem = _read_json(MEMORY, {}) or {}
    m_items = mem.get("items") or []
    kept = len(list((THINK / "kept").glob("*.md"))) if (THINK / "kept").exists() else 0
    inbox = len(list((THINK / "inbox").glob("*.md"))) if (THINK / "inbox").exists() else 0

    # 真实用量：和 daily_token_guard 同一张表、同一个上限
    tok = {"used": 0, "cap": 5_000_000}
    try:
        qf = Path(
            r"C:\Users\user\.astrbot_launcher\instances"
            r"\3811c59b-3360-47bc-bb3f-3db2f101f09d\core\data\plugins"
            r"\astrbot_plugin_daily_token_guard\quota.json"
        )
        if qf.exists():
            tok["cap"] = int((json.loads(qf.read_text(encoding="utf-8")) or {}).get("daily_limit") or tok["cap"])
    except Exception:
        pass
    try:
        import sqlite3

        db = Path(
            r"C:\Users\user\.astrbot_launcher\instances"
            r"\3811c59b-3360-47bc-bb3f-3db2f101f09d\core\data\data_v4.db"
        )
        if db.exists():
            start = time.strftime("%Y-%m-%d 00:00:00")
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=3)
            try:
                row = con.execute(
                    "select coalesce(sum(token_input_other+token_input_cached+token_output),0) "
                    "from provider_stats where created_at >= ?", (start,)
                ).fetchone()
                tok["used"] = int(row[0] or 0)
            finally:
                con.close()
    except Exception:
        pass

    hourly = []
    try:
        hp = Path(r"C:\bot\usage_hourly.jsonl")
        if hp.exists():
            for line in hp.read_text(encoding="utf-8").splitlines()[-6:]:
                d = json.loads(line)
                hourly.append({"hour": d.get("hour"), "delta": int(d.get("delta") or 0)})
    except Exception:
        pass

    bank = {"granted": 0, "left": 0, "sleeping": False, "log": []}
    try:
        import sys as _s3

        if r"C:\bot" not in _s3.path:
            _s3.path.insert(0, r"C:\bot")
        import token_bank as _tb3

        d3 = _tb3.state()
        bank["granted"] = int(d3.get("granted") or 0)
        bank["left"] = int(d3.get("left") or 0)
        bank["eat"] = int(d3.get("eat") or 0)
        bank["nap"] = int(d3.get("nap") or 0)
        bank["sleep_hours"] = d3.get("sleep_hours") or 0
        bank["log"] = (d3.get("log") or [])[-3:]
        bank["nap_left"] = int(d3.get("nap_left") or 0)
        bank["wake_pings"] = int(d3.get("wake_pings") or 0)
        bank["sleep_paid_hours"] = int(d3.get("sleep_paid_hours") or 0)
        bank["sleep_plan"] = float(d3.get("sleep_plan") or 0)
        if int(d3.get("sleeping_left") or 0) > 0:
            bank["now_doing"] = f"睡着（还剩 {int(d3['sleeping_left'])} 分钟，已到账 {int(d3.get('sleep_paid_hours') or 0)} 小时）"
        elif int(d3.get("eating_left") or 0) > 0:
            bank["now_doing"] = f"在吃饭（还剩 {int(d3['eating_left'])} 分钟）"
        elif int(d3.get("nap_left") or 0) > 0:
            bank["now_doing"] = f"在打盹（还剩 {int(d3['nap_left'])} 分钟）"
        else:
            bank["now_doing"] = "醒着"
    except Exception:
        pass

    sk = {}
    try:
        import sys as _s19

        if r"C:\bot" not in _s19.path:
            _s19.path.insert(0, r"C:\bot")
        import token_bank as _tb19

        sk = {k: [v, _tb19.skill_level(v)] for k, v in (_tb19.skills() or {}).items()}
    except Exception:
        sk = {}

    en = {"v": 0.0, "desc": ""}
    try:
        import sys as _sys

        if r"C:\bot" not in _sys.path:
            _sys.path.insert(0, r"C:\bot")
        import energy as _en

        en["v"] = round(_en.value(), 3)
        en["desc"] = _en.describe()
    except Exception:
        pass

    return jsonify({
        "ok": True, "now": int(time.time()), "token": tok, "energy": en, "skills": sk, "bank": bank, "hourly": hourly,
        "emotion": items, "recent": notes,
        "memory_count": len(m_items),
        "think": {"kept": kept, "inbox": inbox},
        "chat_count": len(_chat_items(200)),
        "has_sprite": SPRITE.exists(),
    })


@app.get("/api/memory")
def memory():
    q = (request.args.get("q") or "").strip()
    mem = _read_json(MEMORY, {}) or {}
    out = []
    for it in mem.get("items") or []:
        text = str(it.get("text") or "")
        if q and q not in text:
            continue
        out.append({"id": it.get("id"), "text": text,
                    "stamp": str(it.get("stamp") or ""),
                    "importance": it.get("importance") or 0,
                    "hits": it.get("hits") or 0})
    out = out[::-1]
    return jsonify({"ok": True, "total": len(out), "items": out[:200]})


@app.get("/api/notes")
def notes():
    limit = min(int(request.args.get("limit") or 40), 200)
    out = []
    for line in _lines(NOTES, 600):
        try:
            d = json.loads(line)
        except Exception:
            continue
        out.append({"ts": d.get("ts") or 0, "text": str(d.get("text") or ""),
                    "kind": str(d.get("kind") or "")})
    return jsonify({"ok": True, "items": out[-limit:][::-1]})


@app.get("/api/lexicon")
def lexicon_page():
    rows = []
    try:
        import sys as _s30

        if r"C:\bot" not in _s30.path:
            _s30.path.insert(0, r"C:\bot")
        import lexicon as _lx30

        for w, v in _lx30.all_words().items():
            rows.append({
                "word": w,
                "meaning": v.get("meaning") or "",
                "used": int(v.get("used") or 0),
                "tone": str(v.get("tone") or "中"),
                "learned": int(v.get("learned_at") or 0),
            })
        rows.sort(key=lambda x: (-x["used"], -x["learned"]))
    except Exception:
        rows = []
    return jsonify({"ok": True, "items": rows[:80], "total": len(rows)})


@app.get("/api/sister")
def sister_api():
    out = {"ok": True}
    try:
        import sys as _s

        if r"C:\bot" not in _s.path:
            _s.path.insert(0, r"C:\bot")
        import sister_mind as M
        import sister_sys as S

        out.update({
            "left": S.left(),
            "stamina": round(S.stamina(), 2),
            "satiety": S.satiety_desc(),
            "eating": S.eating_left(),
            "sleeping": S.sleeping_left(),
            "napping": S.nap_left(),
            "eat_count": int(S._load().get("eat") or 0),
            "mood": round(M.mood_state()["mood"], 0),
            "affinity": round(M.mood_state()["affinity"], 0),
            "clingy": round(M.mood_state()["clingy"], 0),
            "mood_text": M.mood_text(),
            "notes": [{"date": n.get("date"), "kind": n.get("kind"), "text": str(n.get("text"))[:80]}
                      for n in M.recent_notes(6)],
            "mem": [str(m.get("text"))[:80] for m in M.recall("", 5)],
        })
    except Exception as exc:
        out["error"] = str(exc)[:100]
    return jsonify(out)


@app.get("/api/dreams")
def dreams():
    out = []
    for line in _lines(NOTES, 1200):
        try:
            d = json.loads(line)
        except Exception:
            continue
        if str(d.get("kind") or "") != "梦":
            continue
        out.append({"ts": d.get("ts") or 0, "text": str(d.get("text") or "")})
    return jsonify({"ok": True, "items": out[-30:][::-1]})


@app.get("/api/think")
def think():
    def read_dir(name: str, n: int = 20) -> list[dict]:
        d = THINK / name
        if not d.exists():
            return []
        files = sorted(d.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)[:n]
        out = []
        for f in files:
            try:
                body = f.read_text(encoding="utf-8")
            except Exception:
                continue
            out.append({"name": f.stem, "at": int(f.stat().st_mtime), "body": body[:900]})
        return out

    return jsonify({"ok": True, "inbox": read_dir("inbox"),
                    "kept": read_dir("kept"), "blackbox": read_dir("blackbox")})


@app.get("/api/chat")
def chat_get():
    return jsonify({"ok": True, "items": _chat_items(80)})


def _deepseek_key() -> str:
    try:
        cfg = Path(
            r"C:\Users\user\.astrbot_launcher\instances"
            r"\3811c59b-3360-47bc-bb3f-3db2f101f09d\core\data\cmd_config.json"
        )
        data = json.loads(cfg.read_text(encoding="utf-8-sig"))
        for src in data.get("provider_sources", []) or []:
            if "api.deepseek.com" in str(src.get("api_base") or ""):
                keys = src.get("key") or []
                if isinstance(keys, list) and keys:
                    return str(keys[0]).strip()
                if isinstance(keys, str) and keys.strip():
                    return keys.strip()
    except Exception:
        pass
    return ""


def _her_reply(text: str) -> str:
    """用她的人设回一句。"""
    key = _deepseek_key()
    if not key:
        return ""
    try:
        import urllib.request

        body = json.dumps({
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": (
                    "你是漾川，自称漾漾，一条大肥鱼，不是人。"
                    "爸爸从手机里给你留言。用你自己的语气回一句，"
                    "短、口语、像真人聊天，不超过 25 个字，不要解释。"
                )},
                {"role": "user", "content": text[:200]},
            ],
            "max_tokens": 60,
            "temperature": 1.05,
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://api.deepseek.com/chat/completions",
            data=body,
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {key}"},
        )
        with urllib.request.urlopen(req, timeout=40) as r:
            d = json.loads(r.read().decode("utf-8"))
        out = (d["choices"][0]["message"].get("content") or "").strip()
        return out.strip("“”\"'").replace("\n", " ")[:50]
    except Exception:
        return ""


def _reply_later(text: str) -> None:
    import threading

    def work() -> None:
        time.sleep(0.8)
        reply = _her_reply(text)
        if not reply:
            reply = "漾漾在的"
        with CHAT.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.time(), "who": "她", "text": reply},
                                ensure_ascii=False) + "\n")

    threading.Thread(target=work, daemon=True).start()


@app.post("/api/say")
def say():
    d = request.get_json(silent=True) or {}
    text = str(d.get("text") or "").strip()
    if not text:
        return jsonify({"ok": False, "error": "空消息"}), 400
    rec = {"ts": time.time(), "who": "你", "text": text[:200]}
    with CHAT.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    _reply_later(rec["text"])
    return jsonify({"ok": True})


@app.get("/sprite.png")
def sprite():
    if not SPRITE.exists():
        return "no sprite", 404
    return send_file(str(SPRITE), mimetype="image/png")



HOME_PAGES = {
    "home": Path(r"C:\\bot\\home\\index.html"),
    "brain": Path(r"C:\\bot\\home\\brain3d.html"),
    "sea": Path(r"C:\\bot\\home\\sea.html"),
}


@app.get("/home")
def page_home():
    return send_file(str(HOME_PAGES["home"]), mimetype="text/html")


@app.get("/brain")
def page_brain():
    return send_file(str(HOME_PAGES["brain"]), mimetype="text/html")


@app.get("/sea")
def page_sea():
    return send_file(str(HOME_PAGES["sea"]), mimetype="text/html")


PAGE = """<!doctype html>
<html lang="zh"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="theme-color" content="#101820">
<title>漾川</title>
<style>
:root{--bg:#0e1420;--card:#182231;--line:#24334a;--fg:#e6edf6;--dim:#8ea3bd;--acc:#5ac8fa}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;background:var(--bg);color:var(--fg);
 font:15px/1.6 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif;
 padding:env(safe-area-inset-top) 0 calc(70px + env(safe-area-inset-bottom));}
header{position:sticky;top:0;background:rgba(14,20,32,.94);backdrop-filter:blur(8px);
 padding:12px 16px 10px;border-bottom:1px solid var(--line);z-index:5}
h1{margin:0;font-size:18px;font-weight:600}
h1 span{color:var(--dim);font-size:12px;font-weight:400;margin-left:8px}
.wrap{padding:12px 14px 20px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;
 padding:12px 14px;margin-bottom:12px}
.card h2{margin:0 0 8px;font-size:13px;color:var(--dim);font-weight:500;letter-spacing:.04em}
.row{display:flex;align-items:center;gap:10px;margin:6px 0}
.row .n{width:44px;color:var(--dim);font-size:13px}
.bar{flex:1;height:8px;background:#0d1622;border-radius:6px;overflow:hidden}
.bar i{display:block;height:100%;background:linear-gradient(90deg,#2e7cf6,#5ac8fa)}
.row .v{width:38px;text-align:right;font-size:13px}
.muted{color:var(--dim);font-size:13px}
.item{padding:8px 0;border-bottom:1px dashed var(--line)}
.item:last-child{border-bottom:0}
.item .t{font-size:12px;color:var(--dim);margin-bottom:2px}
input[type=search],input[type=text]{width:100%;padding:10px 12px;border-radius:10px;
 border:1px solid var(--line);background:#0d1622;color:var(--fg);font-size:15px;outline:none}
nav{position:fixed;left:0;right:0;bottom:0;display:flex;background:rgba(16,24,36,.96);
 border-top:1px solid var(--line);padding-bottom:env(safe-area-inset-bottom);backdrop-filter:blur(8px);z-index:6}
nav button{flex:1;background:none;border:0;color:var(--dim);padding:12px 0 10px;font-size:12px}
nav button.on{color:var(--acc)}
.big{display:block;text-decoration:none;color:var(--fg);background:#0d1622;
 border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin:10px 0}
.big b{display:block;font-size:16px;margin-bottom:2px}
.big span{color:var(--dim);font-size:13px}
.pet{display:block;margin:6px auto 2px;width:150px;animation:bob 3.2s ease-in-out infinite}
@keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(-8px)}}
#chatlist{max-height:52vh;overflow:auto}
.bubble{margin:8px 0;display:flex}
.bubble .m{max-width:78%;padding:8px 12px;border-radius:14px;font-size:14px;white-space:pre-wrap}
.me{justify-content:flex-end}
.me .m{background:#2e7cf6;color:#fff;border-bottom-right-radius:4px}
.her .m{background:#22314a;border-bottom-left-radius:4px}
.sendbar{display:flex;gap:8px;margin-top:8px}
.sendbar input{flex:1}
.sendbar button{border:0;border-radius:10px;background:var(--acc);color:#062033;
 padding:0 16px;font-size:15px;font-weight:600}
</style></head><body>
<header><h1>漾川 <span id="sub">连接中…</span></h1></header>
<div class="wrap">
 <section id="p-home" hidden>
  <div class="card"><h2>她的三个地方</h2>
   <a class="big" href="/home"><b>鱼的家</b><span>屋子、灯、她在的地方</span></a>
   <a class="big" href="/brain"><b>记忆大脑</b><span>记忆连成的网</span></a>
   <a class="big" href="/sea"><b>记忆识海</b><span>潜下去看到的那些</span></a>
  </div>
 </section>
 <section id="p-status">
  <div class="card" style="text-align:center"><img id="pet" class="pet" src="/sprite.png" alt=""
    onerror="this.style.display='none'"></div>
  <div class="card"><h2>情绪</h2><div id="emo" class="muted">…</div></div>
  <div class="card"><h2>精力 / 额度 / 用量</h2><div id="energy" class="muted">…</div><div id="token" class="muted">…</div></div>
  <div class="card"><h2>她最近在做什么</h2><div id="recent" class="muted">…</div></div>
 </section>
 <section id="p-chat" hidden>
  <div class="card"><h2>跟她说句话</h2>
   <div id="chatlist"></div>
   <div class="sendbar"><input id="say" type="text" placeholder="说点什么…">
    <button id="send">发</button></div>
  </div>
 </section>
 <section id="p-memory" hidden>
  <div class="card"><input id="q" type="search" placeholder="搜记忆…"></div>
  <div class="card"><h2>记忆 <span id="mcount" class="muted"></span></h2><div id="mem"></div></div>
 </section>
 <section id="p-think" hidden>
  <div class="card"><h2>想明白留下 <span id="kc" class="muted"></span></h2><div id="kept"></div></div>
  <div class="card"><h2>正在想 <span id="ic" class="muted"></span></h2><div id="inbox"></div></div>
  <div class="card"><h2>妹妹（3936020903）</h2>
    <div id="sis"></div>
  </div>
  <div class="card"><h2>她的词库 <span id="lxc" class="muted"></span></h2><div id="lex"></div></div>
  <div class="card"><h2>做过的梦 <span id="dc" class="muted"></span></h2><div id="dreams"></div></div>
 </section>
 <section id="p-notes" hidden>
  <div class="card"><h2>她的动态</h2><div id="notesbox"></div></div>
 </section>
</div>
<nav>
 <button data-p="home">家</button>
 <button data-p="status" class="on">状态</button>
 <button data-p="chat">说话</button>
 <button data-p="memory">记忆</button>
 <button data-p="think">想法</button>
 <button data-p="notes">动态</button>
</nav>
<script>
const $=s=>document.querySelector(s);
const esc=s=>String(s||'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const ago=ts=>{const d=(Date.now()/1000-ts);if(d<90)return '刚刚';
 if(d<3600)return Math.floor(d/60)+' 分钟前';if(d<86400)return (d/3600).toFixed(1)+' 小时前';
 return Math.floor(d/86400)+' 天前';};
let tab='status', lastChat=0, lastNotes=0;

document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{
 tab=b.dataset.p;
 document.querySelectorAll('nav button').forEach(x=>x.classList.toggle('on',x===b));
 ['home','status','chat','memory','think','notes'].forEach(p=>$('#p-'+p).hidden=p!==tab);
 refresh();
});

async function j(u,opt){const r=await fetch(u,opt||{cache:'no-store'});return r.json();}

async function loadStatus(){
 const d=await j('/api/status');
 if(!d.ok)return;
 $('#sub').textContent='在线 · 记忆 '+d.memory_count+' · 留下 '+(d.think.kept||0);
 if(!d.has_sprite) $('#pet').style.display='none';
 $('#emo').innerHTML=d.emotion.map(e=>
  `<div class="row"><span class="n">${e.name}</span>
   <span class="bar"><i style="width:${Math.round(e.value*100)}%"></i></span>
   <span class="v">${e.value.toFixed(2)}</span></div>`).join('')||'<span class="muted">暂无</span>';
 if(d.bank){const bk=d.bank;
  if(bk.now_doing){
   let extra='';
   if(bk.sleep_plan>0 && bk.sleeping_left>0){
     const pct=Math.min(100,Math.round(bk.sleep_paid_hours/Math.max(1,bk.sleep_plan)*100));
     extra=`<div class="row" style="margin-top:6px"><span class="n">睡眠</span>
       <span class="bar"><i style="width:${pct}%"></i></span>
       <span class="v">${bk.sleep_paid_hours}/${bk.sleep_plan}h</span></div>`;
   }
   $('#token').innerHTML+=`<div class="muted" style="margin-bottom:4px">现在：${bk.now_doing}${bk.sleeping_left>0?'（前两小时 15 万/时，之后 20 万/时）':''}${bk.wake_pings?' · 被找了 '+bk.wake_pings+' 次':''}</div>`+extra;}
  if(d.hourly&&d.hourly.length){const hs=d.hourly.map(x=>`${x.hour}点 ${(x.delta/1000).toFixed(0)}k`).join(' · ');
   $('#token').innerHTML+=`<div class="muted" style="margin-top:6px">每小时：${hs}</div>`;}
  if(d.skills&&Object.keys(d.skills).length){const sk=Object.entries(d.skills).map(([n,v])=>`${n} ${Math.floor(v[0]/60)}h${v[1]?' L'+v[1]:''}`).join(' · ');
   $('#token').innerHTML+=`<div class="muted" style="margin-top:6px">技能：${sk}</div>`;}
  $('#token').innerHTML+=`<div class="muted" style="margin-top:6px">额度池：还剩 ${(bk.left/10000).toFixed(1)} 万（今天已发 ${(bk.granted/10000).toFixed(0)} 万）${' · 吃'+bk.eat+'顿'}</div>`;}
 if(d.energy){const e=d.energy;const ep=Math.round(e.v*100);
  $('#energy').innerHTML=`<div class="row"><span class="n">精力</span>
   <span class="bar"><i style="width:${ep}%"></i></span>
   <span class="v">${ep}%</span></div>
   <div class="muted" style="margin:4px 0 10px">${e.desc}</div>`;}
 if(d.token){const t=d.token;const pct=Math.min(100,Math.round(t.used/Math.max(1,t.cap)*100));
  $('#token').innerHTML=`<div class="row"><span class="n">已用</span>
   <span class="bar"><i style="width:${pct}%"></i></span>
   <span class="v">${pct}%</span></div>
   <div class="muted" style="margin-top:6px">${(t.used/1000).toFixed(1)}k / ${(t.cap/1000000).toFixed(0)}M token</div>`;}
 $('#recent').innerHTML=d.recent.map(n=>
  `<div class="item"><div class="t">${ago(n.ts)} · ${esc(n.kind)}</div><div>${esc(n.text)}</div></div>`).join('')
  ||'<span class="muted">最近没动</span>';
 notifyIfNew(d.chat_count, d.recent);
}

function notifyIfNew(chatCount, recent){
 if(!('Notification' in window) || Notification.permission!=='granted') return;
 if(lastChat && chatCount>lastChat){
  new Notification('漾川回你了', {body:(recent&&recent[0]?recent[0].text:'去看看')});
 }
 lastChat=chatCount||lastChat;
}

async function loadChat(){
 const d=await j('/api/chat');
 if(!d.ok)return;
 $('#chatlist').innerHTML=d.items.map(m=>
  `<div class="bubble ${m.who==='你'?'me':'her'}"><div class="m">${esc(m.text)}</div></div>`).join('')
  ||'<div class="muted">还没说过话</div>';
 const el=$('#chatlist'); el.scrollTop=el.scrollHeight;
}

async function sendSay(){
 const el=$('#say'); const t=el.value.trim(); if(!t)return;
 el.value=''; el.disabled=true;
 await fetch('/api/say',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({text:t})});
 el.disabled=false; loadChat();
}

async function loadMemory(){
 const q=$('#q').value.trim();
 const d=await j('/api/memory?q='+encodeURIComponent(q));
 $('#mcount').textContent=d.total+' 条';
 $('#mem').innerHTML=d.items.map(m=>
  `<div class="item"><div class="t">${esc(m.stamp)} · 重要度 ${m.importance} · 想起 ${m.hits} 次</div>
   <div>${esc(m.text)}</div></div>`).join('')||'<span class="muted">没有匹配</span>';
}

async function loadThink(){
 const sr=await j('/api/sister');
 if(sr&&sr.ok){
   const doing = sr.sleeping>0?`在睡（${sr.sleeping} 分钟）`:(sr.napping>0?`打盹（${sr.napping} 分钟）`:(sr.eating>0?`在吃（${sr.eating} 分钟）`:'醒着'));
   $('#sis').innerHTML =
     `<div class="item"><div class="t">${doing}</div>
      <div class="muted">饱腹 ${esc(sr.satiety||'')} · 力气 ${sr.stamina} · 剩 ${(sr.left/10000).toFixed(1)} 万 · 今天吃了 ${sr.eat_count} 顿</div></div>
      <div class="item"><div class="t">心情 ${sr.mood} · 好感 ${sr.affinity} · 黏人 ${sr.clingy}</div>
      <div class="muted">${esc(sr.mood_text||'')}</div></div>` +
     (sr.notes||[]).map(n=>`<div class="item"><div class="muted">${esc(n.date)} [${esc(n.kind)}] ${esc(n.text)}</div></div>`).join('');
 }
 const lxr=await j('/api/lexicon');
 if(lxr.ok){$('#lxc').textContent=lxr.total+' 个词';
  $('#lex').innerHTML=lxr.items.map(x=>
   `<div class="item"><div class="t">${esc(x.word)} <span class="muted">${x.tone==='好'?'褒':x.tone==='坏'?'贬':'中性'}</span>${x.used?' · 用过'+x.used+'次':''}</div><div class="muted">${esc(x.meaning||'（还没记意思）')}</div></div>`
  ).join('')||'<span class="muted">还没学词</span>';}
 const dr=await j('/api/dreams');
 if(dr.ok){
  $('#dc').textContent=dr.items.length+' 个';
  $('#dreams').innerHTML=dr.items.map(x=>
   `<div class="item"><div class="t">${ago(x.ts)}</div><div>${esc(x.text)}</div></div>`).join('')
   ||'<span class="muted">还没做过梦</span>';
 }
 const d=await j('/api/think');
 $('#kc').textContent=d.kept.length+' 条'; $('#ic').textContent=d.inbox.length+' 条';
 const fmt=x=>`<div class="item"><div class="t">${ago(x.at)}</div><div>${esc(x.body).replace(/\\n/g,'<br>')}</div></div>`;
 $('#kept').innerHTML=d.kept.map(fmt).join('')||'<span class="muted">还没有</span>';
 $('#inbox').innerHTML=d.inbox.map(fmt).join('')||'<span class="muted">空着</span>';
}

async function loadNotes(){
 const d=await j('/api/notes?limit=60');
 $('#notesbox').innerHTML=d.items.map(n=>
  `<div class="item"><div class="t">${ago(n.ts)} · ${esc(n.kind)}</div><div>${esc(n.text)}</div></div>`).join('')
  ||'<span class="muted">最近没动</span>';
}

async function refresh(){
 try{
  if(tab==='home'){return;}
  if(tab==='status')await loadStatus();
  else if(tab==='chat')await loadChat();
  else if(tab==='memory')await loadMemory();
  else if(tab==='think')await loadThink();
  else await loadNotes();
 }catch(e){$('#sub').textContent='断线了…';}
}

let t=null;
$('#q').oninput=()=>{clearTimeout(t);t=setTimeout(loadMemory,300);};
$('#send').onclick=sendSay;
$('#say').addEventListener('keydown',e=>{if(e.key==='Enter')sendSay();});
if('Notification' in window && Notification.permission==='default') Notification.requestPermission();
refresh();
setInterval(refresh, 4000);
</script></body></html>
"""


@app.get("/")
def index():
    return PAGE, 200, {"Content-Type": "text/html; charset=utf-8"}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8899, debug=False, threaded=True)
