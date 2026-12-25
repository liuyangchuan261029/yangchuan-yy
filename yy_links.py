"""系统之间的连接体检：每条链路都真连一下。"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import sys
import time
import urllib.request
from pathlib import Path

BOT = Path(r"C:\bot")
sys.path.insert(0, str(BOT))

OK = "✓"
NG = "✗"


def check(name: str, fn) -> None:
    t0 = time.time()
    try:
        r = fn()
        print(f"  {OK} {name:34} {str(r)[:70]}  ({round(time.time()-t0,1)}s)")
    except Exception as exc:
        print(f"  {NG} {name:34} {type(exc).__name__}: {str(exc)[:50]}")


def napcat_http() -> str:
    req = urllib.request.Request("http://127.0.0.1:3000/get_login_info", data=b"{}",
                                 headers={"Content-Type": "application/json"})
    d = json.loads(urllib.request.urlopen(req, timeout=15).read())
    return f"uin={d['data']['user_id']} nick={d['data']['nickname']}"


def bridge_port() -> str:
    import socket

    s = socket.create_connection(("127.0.0.1", 6199), timeout=5)
    s.close()
    return "6199 可连"


def dsh_call() -> str:
    import dsh_bridge

    r, sid = dsh_bridge.call("只回两个字：在的", 150.0, "linktest")
    return (r or "(空)")[:30] + " sid=" + str(sid)[:12]


def dsh_ctx() -> str:
    import yy_ctx

    b = yy_ctx.build("在吗", "private")
    return f"{len(b)} 字符"


def mem_db() -> str:
    import yy_mem2 as M

    c = sqlite3.connect(str(M.DB))
    n = c.execute("select count(*) from memories").fetchone()[0]
    c.close()
    return f"{n} 条"


def mem_recall() -> str:
    import yy_mem2 as M

    return f"召回 {len(M.recall_ctx('爸爸', '吃饭', 2))} 条"


def self_state() -> str:
    import yy_ps6  # 故意写错看会不会抛出（占位）


def psy() -> str:
    import yy_psy

    d = yy_psy._load()
    return f"多巴胺{round(d['dopamine'])}/皮质醇{round(d['cortisol'])}"


def skill() -> str:
    import yy_skill

    return yy_skill.state_line() or "(闲着)"


def voice_tts() -> str:
    import yy_voice

    p = yy_voice.tts("连接测试")
    return f"合成 {p.name}" if p else "合成失败"


def see_key() -> str:
    import yy_see

    return "key 在" if yy_see._key() else "没有 key"


def qzone_page() -> str:
    try:
        d = json.loads(urllib.request.urlopen("http://127.0.0.1:9335/json/list", timeout=10).read())
        return f"{len([x for x in d if x.get('type') == 'page'])} 个页面"
    except Exception as exc:
        return f"9335 不通 {type(exc).__name__}"


def douyin_browser() -> str:
    try:
        d = json.loads(urllib.request.urlopen("http://127.0.0.1:9334/json/list", timeout=10).read())
        return f"{len([x for x in d if x.get('type') == 'page'])} 个页面"
    except Exception as exc:
        return f"9334 不通 {type(exc).__name__}"


def douyin_tools() -> str:
    import subprocess

    node = r"C:\deepseek\resources\runtime\primary-runtime\dependencies\node\bin\node.exe"
    root = Path(r"C:\Users\user\.dsh\profiles\her\node_modules\dsh-douyin-watch")
    p = subprocess.run([node, str(root / "tools" / "page-state.mjs")], capture_output=True, timeout=90, cwd=str(root))
    out = (p.stdout or b"").decode("utf-8", "ignore")
    return out[:60]


def town_client() -> str:
    st = json.loads((BOT / "town_state.json").read_text(encoding="utf-8"))
    age = int(time.time() - float(st.get("at") or 0))
    return f"心跳 {age}s 前 ok={st.get('ok')}"


def outbox() -> str:
    ob = BOT / "outbox"
    return f"{len(list(ob.glob('*.json'))) if ob.exists() else 0} 个待发"


def dashboard() -> str:
    with urllib.request.urlopen("http://127.0.0.1:8901/", timeout=10) as r:
        body = r.read().decode("utf-8", "ignore")
    return f"{r.status} {len(body)} 字节"


def dsh_profile() -> str:
    p = Path(r"C:\Users\user\.dsh\profiles\her\cordis.patch.yml")
    t = p.read_text(encoding="utf-8")
    return f"人设 {len(t)} 字符，含漾川={'漾川' in t}"


def brain() -> str:
    import yy_brain

    return "nightly 在" if hasattr(yy_brain, "nightly") else "缺 nightly"


print("=== 连接体检 ===")
check("NapCat HTTP(3000) → QQ 账号", napcat_http)
check("NapCat WS → 桥(6199)", bridge_port)
check("桥 → DSH 大脑", dsh_call)
check("桥 → 上下文构建", dsh_ctx)
check("上下文 → 记忆库", mem_db)
check("记忆库 → 召回", mem_recall)
check("上下文 → 情绪", psy)
check("上下文 → 在做的事", skill)
check("桥 → 语音合成", voice_tts)
check("看图 → key", see_key)
check("空间 → 浏览器(9335)", qzone_page)
check("抖音 → 浏览器(9334)", douyin_browser)
check("抖音 → 工具脚本", douyin_tools)
check("小镇 → 服务端", town_client)
check("桥 → 出站队列", outbox)
check("观澜台 → 记忆库", dashboard)
check("DSH → 人设文件", dsh_profile)
check("记忆 → 夜间整理", brain)
