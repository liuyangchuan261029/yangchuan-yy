"""每天一份：她今天自己干了什么。"""

from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

BASE = Path(r"C:\bot")
LOG = BASE / "yy.log"
NOTES = BASE / "life" / "notes.jsonl"
DY = BASE / "yy_dy.log"
QZ = BASE / "qzone_posts.jsonl"
OUT = BASE / "reports"
OWNER = "100000000"


def _today() -> str:
    return time.strftime("%m-%d")


def lines_of(p: Path) -> list:
    try:
        return p.read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return []


def build() -> str:
    day = _today()
    acts, chats, spaces, dys = [], [], [], []
    for ln in lines_of(LOG):
        if not ln.startswith("[" + day):
            continue
        body = ln.split("] ", 1)[-1]
        if body.startswith("自己决定") or body.startswith("做完一件事"):
            acts.append(body)
        elif body.startswith("发了条空间") or body.startswith("发了条动态"):
            spaces.append(body)
        elif body.startswith("刷了会儿抖音") or body.startswith("发评论") or body.startswith("回评论"):
            dys.append(body)
    for ln in lines_of(DY):
        if ln.startswith("[11-22") or ln.startswith("[" + day):
            body = ln.split("] ", 1)[-1]
            if body.startswith(("刷视频", "发评论", "回评论", "分享", "发作品")):
                dys.append(body)
    for ln in lines_of(QZ):
        try:
            d = json.loads(ln)
        except Exception:
            continue
        if str(d.get("date") or "").startswith(time.strftime("%Y-%m-%d")):
            spaces.append("空间：" + str(d.get("text") or "")[:40])

    # 她主动找他的次数
    for ln in lines_of(LOG):
        if ln.startswith("[" + day) and "主动：" in ln:
            chats.append(ln.split("主动：", 1)[-1][:40])

    parts = [f"今天（{day}）漾漾自己干的："]
    if acts:
        parts.append("· 自己挑的事：\n  " + "\n  ".join(dict.fromkeys(acts[-8:])))
    if dys:
        parts.append("· 抖音：" + "；".join(dict.fromkeys(dys[-8:])))
    if spaces:
        parts.append("· 空间：" + "；".join(dict.fromkeys(spaces[-4:])))
    if chats:
        parts.append("· 主动找你：" + "；".join(dict.fromkeys(chats[-5:])))
    if len(parts) == 1:
        parts.append("（今天基本没自己动）")
    return "\n".join(parts)


def send(text: str) -> None:
    try:
        body = json.dumps({"user_id": int(OWNER), "message": [{"type": "text", "data": {"text": text}}]}, ensure_ascii=False)
        req = urllib.request.Request(
            "http://127.0.0.1:3000/send_private_msg",
            data=body.encode("utf-8"),
            headers={"Content-Type": "application/json; charset=utf-8"},
        )
        urllib.request.urlopen(req, timeout=25)
    except Exception as exc:
        print("发不出去:", type(exc).__name__)


def main() -> None:
    text = build()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{time.strftime('%Y-%m-%d')}.md").write_text(text, encoding="utf-8")
    # 只存文件，不发 QQ
    print(text)


if __name__ == "__main__":
    main()
