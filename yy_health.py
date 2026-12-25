"""每天盯一遍：她身上几条命还在不在。不在就拉起来，并告诉他。"""

from __future__ import annotations

import json
import subprocess
import time
import urllib.request
from pathlib import Path

LOG = Path(r"C:\bot\yy_health.log")
OWNER = "100000000"


def log(msg: str) -> None:
    try:
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write(f"[{time.strftime('%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass


def procs(keyword: str) -> int:
    try:
        p = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             f"(Get-CimInstance Win32_Process | Where-Object {{ $_.CommandLine -like '*{keyword}*' }} | Measure-Object).Count"],
            capture_output=True, timeout=40,
        )
        return int((p.stdout or b"0").decode().strip() or 0)
    except Exception:
        return -1


def port_open(port: int) -> bool:
    try:
        p = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             f"(Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue | Measure-Object).Count"],
            capture_output=True, timeout=40,
        )
        return int((p.stdout or b"0").decode().strip() or 0) > 0
    except Exception:
        return False


def start_task(name: str) -> None:
    try:
        subprocess.run(["schtasks", "/run", "/tn", name], capture_output=True, timeout=40)
    except Exception:
        pass


def tell_owner(text: str) -> None:
    try:
        body = json.dumps({"user_id": int(OWNER), "message": [{"type": "text", "data": {"text": text}}]}, ensure_ascii=False)
        req = urllib.request.Request(
            "http://127.0.0.1:3000/send_private_msg",
            data=body.encode("utf-8"),
            headers={"Content-Type": "application/json; charset=utf-8"},
        )
        urllib.request.urlopen(req, timeout=25)
    except Exception:
        pass


def main() -> None:
    problems = []

    bridge = procs("yy_qq.py")
    if bridge <= 0:
        problems.append("QQ 桥没在跑")
        start_task("YyBot")

    time.sleep(8)
    if bridge <= 0 and not port_open(6199):
        problems.append("6199 还是没起来")

    dy = procs("yy_dy.py")
    if dy <= 0:
        problems.append("抖音哨兵没在跑")
        start_task("YyDy")

    if not port_open(9334):
        problems.append("抖音浏览器(9334)不在")
        start_task("DyHeaded")

    town = procs("town_bot.py")
    if town <= 0:
        problems.append("小镇没在跑")
        start_task("TownBot")

    napcat = procs("NapCat")
    if napcat <= 0:
        problems.append("NapCat 没在跑")
        start_task("NapCat")

    if procs("msedge") and not port_open(9335):
        pass  # 空间窗口可以不在，不算故障

    if problems:
        log(" | ".join(problems))
        tell_owner("小舟体检：\n- " + "\n- ".join(problems) + "\n（已经在试着拉起来了）")
    else:
        log("都正常")


if __name__ == "__main__":
    main()
