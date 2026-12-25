"""每 10 分钟看一眼：有没有到点的约定，到点就叫她去做。"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, r"C:\bot")

import dsh_bridge  # noqa: E402
import yy_promise  # noqa: E402


def log(msg: str) -> None:
    try:
        with Path(r"C:\bot\yy_promise.log").open("a", encoding="utf-8") as fh:
            fh.write("[" + time.strftime("%m-%d %H:%M:%S") + "] " + msg + "\n")
    except Exception:
        pass


def main() -> None:
    n = yy_promise.stamp_due()
    if n:
        log("补了 %d 条到点时间" % n)
    text = yy_promise.nudge()
    if not text:
        return
    log("到点了：" + text.replace("\n", " ")[:120])
    ask = (
        text
        + "\n\n这是你自己记下的事。现在到了，去做；做不了就跟他说一声，别装没这回事。"
        "用一两句你自己的话说。"
    )
    try:
        r, _ = dsh_bridge.call(ask, 240.0, "private")
        log("她回：" + (r or "").replace("\n", " ")[:100])
    except Exception as exc:
        log("叫她失败: " + type(exc).__name__)


if __name__ == "__main__":
    main()
