"""把她的记忆打成一个包（给笔记本同步用）。"""

from __future__ import annotations

import json
import sqlite3
import time
import zipfile
from pathlib import Path

BOT = Path(r"C:\bot")
OUT = BOT / "backups" / "brain"
DB = Path(r"C:\Users\user\.astrbot_launcher\instances\3811c59b-3360-47bc-bb3f-3db2f101f09d\core\data\plugin_data\astrbot_plugin_memory_brain\brain.db")

FILES = [
    "yy_psy.json", "yy_mood.json", "yy_mood_events.jsonl", "lexicon.json",
    "sleep_mark.json", "token_bank.json", "usage_msg.jsonl",
    "life/notes.jsonl", "life/diary.jsonl", "life/interests.json",
    "self/self_profile.json", "self/todo.jsonl", "self/look/look.md",
]


def export() -> Path | None:
    OUT.mkdir(parents=True, exist_ok=True)
    day = time.strftime("%Y-%m-%d")
    tmpdb = OUT / f"brain_{day}.db"
    try:
        src = sqlite3.connect(str(DB), timeout=20)
        dst = sqlite3.connect(str(tmpdb))
        with dst:
            src.backup(dst)
        dst.close()
        src.close()
    except Exception:
        tmpdb = None

    z = OUT / f"漾漾记忆_{day}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as fh:
        if tmpdb and tmpdb.exists():
            fh.write(tmpdb, "brain.db")
        for rel in FILES:
            p = BOT / rel
            if p.exists() and p.is_file():
                fh.write(p, rel.replace("/", "_"))
        for p in sorted((BOT / "diary").glob("*.md")):
            fh.write(p, "diary_" + p.name)

    meta = {
        "导出时间": time.strftime("%Y-%m-%d %H:%M:%S"),
        "包": z.name,
        "大小KB": int(z.stat().st_size / 1024) if z.exists() else 0,
        "她记得的事": _count_memories(),
        "承诺": _counts(BOT / "self" / "promises.json", "条"),
        "待办": _counts(BOT / "self" / "todo.jsonl", "条"),
        "画": len(list((BOT / "画布").glob("*.png"))),
        "日记": len(list((BOT / "diary").glob("*.md"))),
    }
    (OUT / "最新.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False))
    return z


def _count_memories() -> int:
    try:
        c = sqlite3.connect(str(DB), timeout=10)
        n = c.execute("select count(*) from memories where status is null or status not in ('archived','superseded')").fetchone()[0]
        c.close()
        return int(n)
    except Exception:
        return 0


def _counts(p: Path, unit: str) -> int:
    try:
        return len([l for l in p.read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip()])
    except Exception:
        return 0


if __name__ == "__main__":
    export()
