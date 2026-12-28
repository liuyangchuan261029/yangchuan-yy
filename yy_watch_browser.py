"""看住她的两个浏览器：9334（抖音）和 9335（QQ空间），掉了就拉起来。"""

from __future__ import annotations

import json
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

LOG = Path(r"C:\bot\yy_watch_browser.log")
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"


def log(msg: str) -> None:
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(time.strftime("%m-%d %H:%M:%S ") + msg + "\n")


def up(port: int) -> bool:
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=3)
        s.close()
        return True
    except Exception:
        return False


def pages(port: int) -> int:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=6) as r:
            return len([x for x in json.loads(r.read()) if x.get("type") == "page"])
    except Exception:
        return -1


def start_qzone() -> None:
    subprocess.Popen(["schtasks", "/run", "/tn", "QzEdge"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("9335 掉了，已拉起")


def start_douyin() -> None:
    subprocess.Popen([
        EDGE, "--remote-debugging-port=9334", "--remote-allow-origins=*",
        "--user-data-dir=C:\\bot\\dy_edge", "https://www.douyin.com/chat",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("9334 掉了，已拉起")


def start_tieba() -> None:
    subprocess.Popen(["schtasks", "/run", "/tn", "TbEdge"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("9336 不在，拉起来了")


def main() -> None:
    for port, starter in ((9335, start_qzone), (9334, start_douyin), (9336, start_tieba)):
        if not up(port):
            starter()
            time.sleep(10)
            log(f"{port} 起来了吗：{'是' if up(port) else '否'}")
        else:
            n = pages(port)
            if n == 0:
                log(f"{port} 通但没页面（{n}）")


if __name__ == "__main__":
    main()
