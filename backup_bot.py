"""每天备份她的数据到 C:\\bot\\backup\\daily，保留 7 份。

备份内容：记忆、词图、情绪、日记、人、笔记、喜好、看番、承诺、生活层。
"""

import shutil
import time
import zipfile
from pathlib import Path

BOT = Path(r"C:\bot")
OUT = BOT / "backup" / "daily"
KEEP = 7

INCLUDE = [
    "memory.json", "word_graph.json", "emotion.json", "body.json", "mood.json",
    "skills.json", "preferences.json", "promises.jsonl", "stream.jsonl",
    "anime_watch.md", "anime_lessons.md", "taste.md", "likes.md", "prefers.md",
    "growth.md", "voice_style.md", "hurt_log.md", "owner_posts.md",
    "daily_recall.json", "soul.md", "interests.json",
]
DIRS = ["notes", "people", "life"]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M")
    zp = OUT / f"bot-{stamp}.zip"
    count = 0
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for name in INCLUDE:
            p = BOT / name
            if p.exists() and p.is_file():
                z.write(p, name)
                count += 1
        for d in DIRS:
            root = BOT / d
            if not root.exists():
                continue
            for f in root.rglob("*"):
                if f.is_file() and f.stat().st_size < 5_000_000:
                    try:
                        z.write(f, str(f.relative_to(BOT)))
                        count += 1
                    except Exception:
                        pass
    # 只留最近 KEEP 份
    files = sorted(OUT.glob("bot-*.zip"))
    for old in files[:-KEEP]:
        try:
            old.unlink()
        except Exception:
            pass
    print(f"backup {zp.name} files={count} size={zp.stat().st_size//1024}KB keep={min(len(files), KEEP)}")


if __name__ == "__main__":
    main()
