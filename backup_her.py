"""备份核心记忆：她那边的任何改动，都能还原。"""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

BASE = Path(r"C:\bot")
PLUG = Path(
    r"C:\Users\user\.astrbot_launcher\instances"
    r"\3811c59b-3360-47bc-bb3f-3db2f101f09d\core\data\plugin_data"
)
DEST = Path(r"C:\bot_backup")

FILES = [
    BASE / "token_bank.json",
    BASE / "lexicon.json",
    BASE / "self" / "self_profile.json",
    BASE / "self" / "style_examples.jsonl",
    BASE / "life" / "notes.jsonl",
    BASE / "town_events.jsonl",
    BASE / "stream.jsonl",
]

DIRS = [
    PLUG / "astrbot_plugin_memory_brain",
    PLUG / "astrbot_plugin_persona_state",
]


def stamp() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


def keep_last(n: int = 14) -> None:
    try:
        runs = sorted([p for p in DEST.iterdir() if p.is_dir()])
        for p in runs[:-n]:
            shutil.rmtree(p, ignore_errors=True)
    except Exception:
        pass


def main() -> None:
    out = DEST / stamp()
    out.mkdir(parents=True, exist_ok=True)
    ok = 0
    for f in FILES:
        try:
            if f.exists():
                target = out / f.name
                shutil.copy2(f, target)
                ok += 1
        except Exception:
            pass
    for d in DIRS:
        try:
            if d.exists():
                dst = out / d.name
                dst.mkdir(parents=True, exist_ok=True)
                for f in d.glob("*"):
                    if f.is_file() and f.suffix in (".json", ".db", ".jsonl"):
                        try:
                            shutil.copy2(f, dst / f.name)
                            ok += 1
                        except Exception:
                            pass
        except Exception:
            pass
    (out / "_meta.json").write_text(
        json.dumps({"at": time.time(), "files": ok}, ensure_ascii=False), encoding="utf-8"
    )
    keep_last(14)
    print("备份到", out, "共", ok, "个文件")


if __name__ == "__main__":
    main()
