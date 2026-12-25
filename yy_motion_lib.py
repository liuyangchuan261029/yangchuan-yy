"""给漾漾整理一份动效模板资料库（292 份 Motion.md 的索引）。"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(r"C:\bot\tools\om\openmotion-main")
OUT = Path(r"C:\bot\self\motion")


def _title(p: Path) -> str:
    try:
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines()[:6]:
            line = line.strip()
            if line.startswith("#"):
                return line.lstrip("#").strip()[:60]
    except Exception:
        pass
    return p.parent.parent.name if p.parent.parent else p.stem


def build_index() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for p in ROOT.rglob("Motion.md"):
        if "node_modules" in str(p):
            continue
        if "catalog" in p.parts:
            kind = "模板"
        elif "examples" in p.parts:
            kind = "范例"
        else:
            kind = "资料"
        rows.append((kind, _title(p), p))
    rows.sort(key=lambda r: (r[0], r[1]))

    index = OUT / "index.md"
    with index.open("w", encoding="utf-8") as fh:
        fh.write("# 她的动效资料库（照着拍）\n\n")
        fh.write(f"共 {len(rows)} 份。想做什么片子，先在这里找一份，读它，再照着做。\n\n")
        cur = ""
        for kind, title, p in rows:
            if kind != cur:
                fh.write(f"\n## {kind}\n")
                cur = kind
            fh.write(f"- {title} | {p}\n")
    return len(rows)


if __name__ == "__main__":
    n = build_index()
    print("索引好了:", n, "份 ->", OUT / "index.md")
