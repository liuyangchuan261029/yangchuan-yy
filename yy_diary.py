"""她自己的日记：每天一篇，第一人称，写今天的事和想法。"""

from __future__ import annotations

import re
import time
from pathlib import Path

BOT = Path(r"C:\bot")
DIR = BOT / "diary"
DB = Path(r"C:\Users\user\.astrbot_launcher\instances\3811c59b-3360-47bc-bb3f-3db2f101f09d\core\data\plugin_data\astrbot_plugin_memory_brain\brain.db")


def _today() -> str:
    return time.strftime("%Y-%m-%d")


def _events(n: int = 40) -> str:
    """今天发生过什么：从 notes / yy.log 里挑。"""
    day = time.strftime("%m-%d")
    out = []
    try:
        for line in (BOT / "life" / "notes.jsonl").read_text(encoding="utf-8", errors="ignore").splitlines()[-n:]:
            if _today()[5:] not in line:
                continue
            try:
                import json

                d = json.loads(line)
                t = str(d.get("text") or "").replace("\n", " / ")[:80]
                if t:
                    out.append(t)
            except Exception:
                pass
    except Exception:
        pass
    try:
        for line in (BOT / "yy.log").read_text(encoding="utf-8", errors="ignore").splitlines()[-400:]:
            if not line.startswith("[" + day):
                continue
            body = line.split("] ", 1)[-1]
            if any(k in body for k in ("做成", "做完", "自己选了", "她自己想做", "发了", "记下承诺", "拉起")):
                out.append(body[:60])
    except Exception:
        pass
    return "\n".join(dict.fromkeys(out[-24:]))


def _memories(n: int = 6) -> str:
    try:
        import sqlite3

        c = sqlite3.connect(str(DB), timeout=10)
        since = time.time() - 86400
        rows = c.execute(
            "select kind, text from memories where created_at > ? and (status is null or status not in ('archived','superseded')) "
            "order by importance desc limit ?", (since, n)).fetchall()
        c.close()
        return "\n".join(f"- {r[0]}：{str(r[1])[:80]}" for r in rows)
    except Exception:
        return ""


def write(extra: str = "") -> Path | None:
    import sys

    sys.path.insert(0, str(BOT))
    import dsh_bridge

    day = _today()
    DIR.mkdir(parents=True, exist_ok=True)
    out = DIR / (day + ".md")
    if out.exists() and not extra:
        return out

    ask = (
        "写今天的日记。用第一人称，像给自己写的本子，不要给别人看的口气。\n"
        "今天发生的事：\n" + (_events() or "（没什么特别的）") +
        "\n\n今天记下的一些：\n" + (_memories() or "（无）") +
        (("\n\n另外：" + extra) if extra else "") +
        "\n\n写 150~250 字：今天发生了什么、我当时什么感觉、明天想做点什么。"
        "不用列点，自然一点，别写'作为一条鱼'这种。"
    )
    text, _ = dsh_bridge.call(ask, 300.0, "diary")
    text = (text or "").strip()
    if not text:
        return None
    body = f"# {day}\n\n{text}\n"
    out.write_text(body, encoding="utf-8")
    try:
        import yy_self as S

        S.stage("episode", f"日记 {day}：" + re.sub(r"\s+", " ", text)[:200], "self", promote_at=1)
    except Exception:
        pass
    return out


if __name__ == "__main__":
    p = write()
    print("写好了:", p)
    if p:
        print(p.read_text(encoding="utf-8")[:400])
