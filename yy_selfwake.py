"""她自己约时间：python C:\\bot\\yy_selfwake.py 23:40 把那篇小说收尾
到点了 yy_qq 的 selfwake_loop 会叫她。"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

P = Path(r"C:\bot\selfwake.json")


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        print("用法: python yy_selfwake.py HH:MM [备注]   （--show 看 / --clear 清）")
        return
    if sys.argv[1] in ("--show", "show"):
        try:
            d = json.loads(P.read_text(encoding="utf-8"))
            print(time.strftime("%m-%d %H:%M", time.localtime(float(d.get("at") or 0))),
                  "|", d.get("note", ""), "|", "done" if d.get("done") else "pending")
        except Exception:
            print("还没有约时间")
        return
    if sys.argv[1] in ("--clear", "clear"):
        try:
            P.unlink()
        except Exception:
            pass
        print("清了")
        return
    hhmm = sys.argv[1].replace("：", ":")
    try:
        hh, mm = [int(x) for x in hhmm.split(":")[:2]]
    except Exception:
        print("时间写成 HH:MM，比如 23:40")
        return
    note = " ".join(sys.argv[2:]).strip()[:200]
    now = time.localtime()
    at = time.mktime((now.tm_year, now.tm_mon, now.tm_mday, hh, mm, 0, 0, 0, -1))
    if at <= time.time():
        at += 86400
    P.write_text(json.dumps({"at": at, "note": note, "done": False}, ensure_ascii=False), encoding="utf-8")
    print("好，约在 " + time.strftime("%m-%d %H:%M", time.localtime(at)) + "：" + note)


if __name__ == "__main__":
    main()
