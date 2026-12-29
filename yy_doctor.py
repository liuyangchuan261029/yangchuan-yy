"""她给自己体检：语法、服务、端口、账本。"""

from __future__ import annotations

import socket
import subprocess
import sys
from pathlib import Path

BOT = Path(r"C:\bot")
PY = sys.executable


def _ports() -> list:
    out = []
    for p in (8901, 9334, 9335, 9336, 9337):
        try:
            s = socket.create_connection(("127.0.0.1", p), timeout=2)
            s.close()
            out.append(f"{p} 通")
        except Exception:
            out.append(f"{p} 不通")
    # 6199：只听不算通，得有真的连上（桥连到 QQ）
    try:
        import psutil

        # 只数本端 6199 这一头；两头都数会把一条本地连接算两遍
        est = [c for c in psutil.net_connections("tcp")
               if c.status == "ESTABLISHED" and c.laddr and c.laddr[1] == 6199]
        out.append(f"6199 已连 {len(est)}")
    except Exception:
        out.append("6199 已连 ?")
    # 3000：NapCat 登录了才会起
    try:
        import json as _j
        import urllib.request as _r

        req = _r.Request("http://127.0.0.1:3000/get_login_info", data=b"{}",
                         headers={"Content-Type": "application/json"})
        info = _j.loads(_r.urlopen(req, timeout=5).read())
        nick = (info.get("data") or {}).get("nickname")
        out.append(f"QQ 登录 {'是 ' + str(nick) if nick else '否'}")
    except Exception:
        out.append("QQ 登录 否")
    return out


def fix() -> str:
    """能修的自己修：浏览器掉了拉起来，服务没在跑就重启任务。"""
    import subprocess as _sp

    done = []
    try:
        import sys as _sys

        _sys.path.insert(0, r"C:\bot")
        import yy_watch_browser as W

        for port, starter in ((9334, W.start_douyin), (9335, W.start_qzone)):
            if not W.up(port):
                starter()
                done.append(f"{port} 已拉起")
    except Exception as exc:
        done.append(f"浏览器没修成（{type(exc).__name__}）")

    for task in ("YyBot", "YyDy", "TownBot", "NapCat", "YyDash"):
        try:
            r = _sp.run(["schtasks", "/query", "/tn", task, "/fo", "list"],
                        capture_output=True, text=True, timeout=20)
            out = (r.stdout or "") + (r.stderr or "")
            if ("正在运行" in out) or ("Running" in out):
                continue
            _sp.run(["schtasks", "/run", "/tn", task], capture_output=True, timeout=30)
            done.append(f"{task} 已重启")
        except Exception:
            pass
    return "；".join(done) if done else "没什么要修的"


def check() -> str:
    lines = []
    bad = []
    for f in sorted(BOT.glob("yy_*.py")) + [BOT / "dsh_bridge.py"]:
        if not f.exists():
            continue
        r = subprocess.run([PY, "-m", "py_compile", str(f)], capture_output=True, text=True)
        if r.returncode != 0:
            bad.append(f.name)
    lines.append("代码：" + ("都好" if not bad else "坏的：" + "、".join(bad)))

    lines.append("服务：" + "，".join(_ports()))

    try:
        n = len((BOT / "outbox").glob("*.json"))
        lines.append(f"待发消息：{n} 条")
    except Exception:
        pass
    try:
        import datetime as _dt
        import re as _re

        now = _dt.datetime.now()

        def _is_fresh(l: str) -> bool:
            m = _re.match(r"\[(\d{2}-\d{2} \d{2}:\d{2}:\d{2})\]", l)
            if not m:
                return False
            try:
                t = _dt.datetime.strptime(f"{now.year}-{m.group(1)}", "%Y-%m-%d %H:%M:%S")
            except Exception:
                return False
            return 0 <= (now - t).total_seconds() <= 7200

        log = (BOT / "yy.log").read_text(encoding="utf-8", errors="ignore").splitlines()[-200:]
        errs = [l for l in log if any(k in l for k in ("异常", "失败", "Traceback", "会话坏了", "连接断开", "空回复"))]
        fresh = [l for l in errs if _is_fresh(l)]
        if fresh:
            lines.append(f"最近日志：{len(fresh)} 条不对劲")
        elif errs:
            lines.append(f"最近日志：两小时内没有，早些有 {len(errs)} 条旧的")
        else:
            lines.append("最近日志：没有错")
        if fresh:
            lines.append("最后一条：" + fresh[-1][:60])
    except Exception:
        pass
    return "\n".join(lines)


if __name__ == "__main__":
    print(check())
