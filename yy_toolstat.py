"""统计她每次回复用了几步、调了几次工具、调的是哪些。"""

from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

CHAT = Path(r"C:\Users\user\.dsh\sessions\--C-Users-fish-chat4--")


def read(p: Path) -> str:
    try:
        import zstandard as z

        with p.open("rb") as fh:
            return z.ZstdDecompressor().stream_reader(fh).read().decode("utf-8", "ignore")
    except Exception:
        return ""


def stats(days: float = 3.0) -> dict:
    if not CHAT.exists():
        return {"error": "没有 chat4 目录"}
    now = time.time()
    turns_per_file = []
    tool_names = Counter()
    total_turns = total_steps = total_calls = 0

    for f in CHAT.rglob("session.v4.jsonl.zstd"):
        try:
            if now - f.stat().st_mtime > days * 86400:
                continue
        except Exception:
            continue
        txt = read(f)
        if not txt:
            continue
        steps = calls = 0
        for line in txt.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            t = d.get("type")
            if t == "step/start":
                steps += 1
            elif t == "tool/call":
                calls += 1
                nm = ((d.get("data") or {}).get("name") or "").strip()
                if nm:
                    tool_names[nm] += 1
        if steps:
            turns_per_file.append((steps, calls))
            total_steps += steps
            total_calls += calls
            total_turns += 1

    if not total_turns:
        return {"error": "这几天没有会话记录"}
    return {
        "会话数": total_turns,
        "平均每条回复步数": round(total_steps / total_turns, 1),
        "平均每条调工具": round(total_calls / total_turns, 1),
        "最多步数": max(s for s, _ in turns_per_file),
        "调得最多的工具": tool_names.most_common(8),
    }


if __name__ == "__main__":
    d = float(sys.argv[1]) if len(sys.argv) > 1 else 3.0
    print(json.dumps(stats(d), ensure_ascii=False, indent=1))
