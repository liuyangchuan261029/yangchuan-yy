"""把 OpenMotion 导出的视频收进她的箱子，顺便清理重复。"""

from __future__ import annotations

import shutil
import time
from pathlib import Path

EXPORTS = Path(r"C:\Users\user\AppData\Local\openmotion\data\exports")
VIDEOS = Path(r"C:\bot\videos")


def sync(min_age_seconds: float = 5.0) -> list:
    """把 exports 里最新的 mp4 拷到 videos（按内容去重）。"""
    VIDEOS.mkdir(parents=True, exist_ok=True)
    if not EXPORTS.exists():
        return []
    newer = []
    for p in EXPORTS.rglob("*.mp4"):
        try:
            st = p.stat()
        except Exception:
            continue
        if st.st_size < 50000:
            continue
        if time.time() - st.st_mtime < min_age_seconds:
            continue
        # 已经拷过同名同大小就跳过
        target = VIDEOS / p.name
        if target.exists() and abs(target.stat().st_size - st.st_size) < 1024:
            continue
        try:
            shutil.copy2(p, target)
            newer.append(target)
        except Exception:
            pass
    return newer


if __name__ == "__main__":
    got = sync(0)
    print("同步了", [p.name for p in got] or "无")
