"""看门狗：QQ 掉线就自动把 NapCat 拉起来（不重复拉）。"""

from __future__ import annotations

import json
import subprocess
import time
import urllib.request
from pathlib import Path

LOG = Path(r"C:\bot\yy_watchdog.log")
NAP = r"C:\bot\napcat-start.cmd"


def log(msg: str) -> None:
    try:
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write("[" + time.strftime("%m-%d %H:%M:%S") + "] " + msg + "\n")
    except Exception:
        pass


def _ps(cmd: str) -> str:
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                           capture_output=True, text=True, timeout=60, errors="ignore")
        return r.stdout.strip()
    except Exception:
        return ""


def qq_ok() -> bool:
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:3000/get_login_info",
            data=b"{}",
            headers={"Content-Type": "application/json"},
        )
        d = json.loads(urllib.request.urlopen(req, timeout=8).read())
        return bool((d.get("data") or {}).get("user_id"))
    except Exception:
        return False


def bridge_ok() -> bool:
    try:
        import socket

        s = socket.create_connection(("127.0.0.1", 6199), timeout=5)
        s.close()
        return True
    except Exception:
        return False


def napcat_running() -> bool:
    """已经在跑（QQ 进程或启动脚本在）就别再拉。"""
    out = _ps("(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*napcat-start*' -or $_.Name -eq 'NapCatWinBootMain.exe' } | Measure-Object).Count")
    try:
        return int(out or 0) > 0
    except Exception:
        return False


def start_napcat() -> None:
    if napcat_running():
        log("已经在跑，不再拉")
        return
    try:
        subprocess.Popen(["cmd", "/c", NAP], creationflags=0x08000000)
        log("拉起了 NapCat")
    except Exception as exc:
        log("拉 NapCat 失败: " + type(exc).__name__)


def restart_bridge() -> None:
    try:
        subprocess.run(["schtasks", "/run", "/tn", "YyBot"], capture_output=True, timeout=30)
        log("重启了桥 YyBot")
    except Exception as exc:
        log("重启桥失败: " + type(exc).__name__)


def restart_napcat() -> None:
    """进程在但登录不通：强制重启 NapCat（结束 QQ 和启动脚本，再拉）。"""
    try:
        _ps("schtasks /end /tn NapCat 2>&1 | Out-Null")
        _ps("Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'QQ.exe' -or $_.CommandLine -like '*napcat-start*' -or $_.CommandLine -like '*NapCatWinBoot*' -or $_.CommandLine -like '*launcher-user*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }")
        time.sleep(5)
        _ps("schtasks /run /tn NapCat 2>&1 | Out-Null")
        log("强制重启了 NapCat（进程在但没登录）")
    except Exception as exc:
        log("强制重启 NapCat 失败: " + type(exc).__name__)


def main() -> None:
    ok = qq_ok()
    log("检查 QQ: " + ("通" if ok else "不通"))
    if ok:
        try:
            Path(r"C:\bot\NEED_QR").unlink(missing_ok=True)
        except Exception:
            pass
    else:
        restart_napcat()
        for _ in range(3):
            time.sleep(25)
            if qq_ok():
                log("QQ 起来了")
                break
        if not qq_ok():
            log("重启后还是没起来 —— 可能要扫码")
            try:
                Path(r"C:\bot\NEED_QR").write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
            except Exception:
                pass
    if not bridge_ok():
        restart_bridge()


if __name__ == "__main__":
    main()
