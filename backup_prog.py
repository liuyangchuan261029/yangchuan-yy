"""备份程序文件：脚本、配置、任务定义。出事能还原。"""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

BOT = Path(r"C:\bot")
DEST = Path(r"C:\bot_backup")

PY_FILES = [
    "yy_qq.py",
    "yy_ctx.py",
    "yy_skill.py",
    "yy_brain.py",
    "dsh_bridge.py",
    "token_bank.py",
    "token_meter.py",
    "lexicon.py",
    "her_mobile.py",
    "town_bot.py",
    "export_memory.py",
    "backup_her.py",
]

CONFIGS = [
    Path(r"C:\Users\user\.dsh\profiles\her\cordis.patch.yml"),
    Path(r"C:\Users\user\.dsh\profiles\her\cordis.yml"),
    Path(r"C:\Users\user\.dsh\profiles\her\package.json"),
    Path(r"C:\Users\user\.astrbot_launcher\instances\3811c59b-3360-47bc-bb3f-3db2f101f09d\core\data\cmd_config.json"),
]


def main() -> int:
    out = DEST / ("prog-" + time.strftime("%Y%m%d-%H%M%S"))
    (out / "bot").mkdir(parents=True, exist_ok=True)
    (out / "cfg").mkdir(parents=True, exist_ok=True)
    n = 0
    for name in PY_FILES:
        src = BOT / name
        if src.exists():
            try:
                shutil.copy2(src, out / "bot" / name)
                n += 1
            except Exception:
                pass
    for src in CONFIGS:
        if src.exists():
            try:
                shutil.copy2(src, out / "cfg" / (src.parent.name + "__" + src.name))
                n += 1
            except Exception:
                pass
    # 任务清单
    try:
        import subprocess

        res = subprocess.run(["schtasks", "/query", "/fo", "csv", "/v"], capture_output=True, text=True)
        (out / "tasks.csv").write_text(res.stdout or "", encoding="utf-8", errors="ignore")
        n += 1
    except Exception:
        pass
    (out / "_meta.json").write_text(json.dumps({"at": time.time(), "files": n}, ensure_ascii=False), encoding="utf-8")
    # 只留最近 8 份程序备份
    runs = sorted([p for p in DEST.iterdir() if p.is_dir() and p.name.startswith("prog-")])
    for p in runs[:-8]:
        shutil.rmtree(p, ignore_errors=True)
    print("程序备份到", out, "共", n, "个文件")
    return n


if __name__ == "__main__":
    main()
