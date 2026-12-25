"""把日志尾部拉到笔记本桌面，方便直接看。"""

from __future__ import annotations

import time
from pathlib import Path

BOT = Path(r"C:\bot")
OUT = BOT / "logs_view"


def tail(path: Path, n: int = 200) -> list:
    try:
        rows = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return []
    return rows[-n:]


def pull() -> None:
    OUT.mkdir(parents=True, exist_ok=True)

    parts = [f"# 漾漾日志（拉取时间 {time.strftime('%Y-%m-%d %H:%M:%S')}）\n"]
    for name, label in (("yy.log", "主日志 · 最近 200 行"),
                        ("yy_dy.log", "抖音 · 最近 80 行"),
                        ("napcat-run.log", "QQ/NapCat · 最近 60 行"),
                        ("yy_health.log", "自检 · 最近 40 行")):
        p = BOT / name
        rows = (tail(p, 200) if name == "yy.log" else
                tail(p, 80) if name == "yy_dy.log" else
                tail(p, 60) if name == "napcat-run.log" else tail(p, 40))
        parts.append(f"\n\n## {label}\n" + "\n".join(rows))

    (OUT / "日志.txt").write_text("".join(parts), encoding="utf-8")

    day = time.strftime("%Y-%m-%d")
    for f in (BOT / "reports" / f"observe-{day}.txt", BOT / "reports" / f"cost-{day}.txt"):
        if f.exists():
            (OUT / f.name).write_text(f.read_text(encoding="utf-8", errors="ignore"), encoding="utf-8")

    diary = BOT / "diary" / f"{day}.md"
    if diary.exists():
        (OUT / f"日记-{day}.md").write_text(diary.read_text(encoding="utf-8", errors="ignore"), encoding="utf-8")

    print("拉到:", OUT, "| 日志.txt 行数:", len((OUT / "日志.txt").read_text(encoding="utf-8").splitlines()))


if __name__ == "__main__":
    pull()
