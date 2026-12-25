"""她在抖音上的动作：刷、评论、回评论、分享。"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(r"C:\bot")
NODE = r"C:\deepseek\resources\runtime\primary-runtime\dependencies\node\bin\node.exe"
ROOT = Path(r"C:\Users\user\.dsh\profiles\her\node_modules\dsh-douyin-watch")
STATE = BASE / "yy_dy_act.json"
LOG = BASE / "yy_dy.log"
OUT = Path(r"C:\Users\user\.dsh\douyin-duty\out")
PEER = "爸爸"
sys.path.insert(0, str(BASE))

import dsh_bridge  # noqa: E402


def log(msg: str) -> None:
    try:
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write(f"[{time.strftime('%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass


def load() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def save(d: dict) -> None:
    try:
        STATE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


def _today() -> str:
    return time.strftime("%Y-%m-%d")


def quota(key: str, limit: int) -> bool:
    """不再限次数（他要求全放开），只留记录。"""
    return True


def bump(key: str) -> None:
    d = load()
    if d.get("day") != _today():
        d = {"day": _today()}
    d[key] = int(d.get(key) or 0) + 1
    save(d)


def run_tool(script: str, args: list, timeout: float = 150.0) -> str:
    try:
        p = subprocess.run(
            [NODE, str(ROOT / "tools" / script)] + args,
            capture_output=True,
            timeout=timeout,
            cwd=str(ROOT),
        )
        return (p.stdout or b"").decode("utf-8", "ignore")
    except Exception as exc:
        log(f"{script} 失败 {type(exc).__name__}")
        return ""


def feed(limit: int = 3) -> list:
    """拿推荐流：返回 [{title, aweme}]"""
    out = run_tool("feed-pick.mjs", ["--limit", str(limit)], 120)
    items = []
    for line in out.splitlines():
        m = re.match(r"\s*\d+\.\s*\[([^\]]*)\]\s*(.+)", line)
        if m:
            items.append({"hot": m.group(1), "title": m.group(2).strip()[:60]})
    # 从落盘清单里补 aweme id
    try:
        files = sorted(OUT.glob("forward-*.md"))
        if files:
            txt = files[-1].read_text(encoding="utf-8", errors="ignore")
            ids = re.findall(r"/video/(\d+)", txt)
            for i, it in enumerate(items):
                if i < len(ids):
                    it["aweme"] = ids[i]
    except Exception:
        pass
    return items


def browse_and_talk() -> str:
    items = feed(3)
    if not items:
        return ""
    titles = "；".join(i.get("title") or "" for i in items)
    note = f"刷到：{titles}"
    reply, _ = dsh_bridge.call(
        "你刚刷了会儿抖音，刷到这些：" + titles + "。用一句话说说你现在什么感觉，别复述标题。",
        150.0,
        "douyin",
    )
    reply = (reply or "").strip()
    if reply:
        (BASE / "life").mkdir(parents=True, exist_ok=True)
        with (BASE / "life" / "notes.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.time(), "date": _today(), "kind": "抖音", "text": note[:150]}, ensure_ascii=False) + "\n")
        log(f"刷视频：{reply[:40]}")
    return reply


def make_comment() -> str:
    """挑一条视频，发一句评论（每天最多 2 条）。"""
    if not quota("comment", 2):
        return ""
    items = feed(2)
    target = next((i for i in items if i.get("aweme")), None)
    if not target:
        return ""
    line, _ = dsh_bridge.call(
        "刷到一条视频：" + (target.get("title") or "") + "。写一句你真心想留的评论，20 字内，别客套。",
        150.0,
        "douyin",
    )
    line = (line or "").strip().strip('"')
    if not line:
        return ""
    out = run_tool("comment-api.mjs", ["--aweme", target["aweme"], "--text", line], 180)
    if '"ok":true' in out.replace(" ", ""):
        bump("comment")
        log(f"发评论：{line[:30]}")
        return line
    log(f"评论失败：{out[-100:]}")
    return ""


def list_comments(limit: int = 5) -> str:
    """把最近几条评论列成文字，让她自己看想不想回。"""
    aweme = str(load().get("work") or "")
    if not aweme:
        return "还没记下作品号"
    out = run_tool("work-comments.mjs", ["--aweme", aweme, "--limit", str(limit)], 180)
    if not out.strip():
        return "评论读不出来（工具没回话，可能卡住了）"
    try:
        start = out.find("{")
        d = json.loads(out[start:]) if start >= 0 else {}
    except Exception:
        return "评论读不出来"
    if isinstance(d, dict) and d.get("ok") is False:
        if d.get("code") == "verify_required" or d.get("state") == "verify":
            return "抖音弹了验证码，评论读不出来"
        return "评论读不出来：" + str(d.get("error") or d.get("code") or "")[:50]
    lines = []
    for w in d.get("works") or []:
        for it in (w.get("items") or []):
            who = str(it.get("user") or it.get("nickname") or "有人")
            txt = str(it.get("text") or "").strip()
            ans = "（回过了）" if it.get("answered_by_me") else ""
            if txt:
                lines.append(f"- {who}：{txt[:40]}{ans}")
    return "\n".join(lines) if lines else "还没有人评论"


def reply_comments() -> int:
    """回自己作品下的评论（每天最多 5 条）。"""
    if not quota("reply", 5):
        return 0
    aweme = str(load().get("work") or "7709672480134551146")
    out = run_tool("work-comments.mjs", ["--aweme", aweme, "--limit", "5"], 180)
    try:
        start = out.find("{")
        d = json.loads(out[start:]) if start >= 0 else {}
    except Exception:
        return 0
    works = d.get("works") or []
    target = None
    for w in works:
        for it in (w.get("items") or []):
            if not it.get("answered_by_me") and str(it.get("text") or "").strip():
                target = (w.get("aweme") or aweme, it)
                break
        if target:
            break
    if not target:
        return 0
    aweme_id, item = target
    txt = str(item.get("text") or "")[:120]
    line, _ = dsh_bridge.call(
        "有人在你作品下面留言：" + txt + "。写一句回他的话，20 字内，像平时说话，别客套。",
        "留言的人不是爸爸：客气、有分寸，不撒娇、不贴上去；如果是爸爸留言，才可以亲昵。",
        150.0,
        "douyin",
    )
    line = (line or "").strip().strip('"')
    if not line:
        return 0
    res = run_tool(
        "comment-api.mjs",
        ["--aweme", str(aweme_id), "--text", line, "--reply", str(item.get("cid"))],
        180,
    )
    if '"ok":true' in res.replace(" ", ""):
        bump("reply")
        log("回评论：" + line[:30])
        return 1
    log("回评论失败：" + res[-120:])
    return 0


def share() -> str:
    """分享一条给爸爸（每天最多 1 条）。"""
    if not quota("share", 1):
        return ""
    items = feed(2)
    target = next((i for i in items if i.get("aweme")), None)
    if not target:
        return ""
    res = run_tool("card-share.mjs", [target["aweme"], PEER], 180)
    if '"ok":true' in res.replace(" ", ""):
        bump("share")
        log(f"分享了一条给爸爸：{target.get('title','')[:30]}")
        return target.get("title") or ""
    log(f"分享失败：{res[-100:]}")
    return ""


VIDEO_DIR = Path(r"C:\bot\videos")


def publish_work() -> str:
    """有没发过的视频就发一条（公开）。"""
    try:
        VIDEO_DIR.mkdir(parents=True, exist_ok=True)
        done = set(load().get("published") or [])
        videos = sorted([p for p in VIDEO_DIR.glob("*.mp4") if p.name not in done], key=lambda p: -p.stat().st_mtime)
        if not videos:
            # 自己造一条：拿她的画 + 她自己说的话
            try:
                import yy_makevideo

                say, _ = dsh_bridge.call(
                    "给自己做条短视频，说一句话当旁白（30 字以内，第一人称，像平时说话）。只给这句话。",
                    150.0, "douyin")
                say = (say or "").strip()
                if say:
                    made = yy_makevideo.make(say[:80])
                    if made:
                        videos = [made]
                        log("自己做了一条视频：" + made.name)
            except Exception as exc:
                log(f"自己做视频失败 {type(exc).__name__}")
            if not videos:
                return ""
        video = videos[0]
        import yy_dy_pub as PUB

        desc, _ = dsh_bridge.call(
            "你要发一条自己的抖音作品，视频文件名是 " + video.name + "。"
            "写一段作品文案：第一人称，60 字以内，像平时说话，可以带一两个话题标签。只给文案本身。",
            150.0,
            "douyin",
        )
        desc = (desc or "").strip().strip('"')
        if not desc:
            desc = "今天的一点小事"
        res = PUB.asyncio.run(PUB.publish(video, desc[:300], "公开", True))
        if res.get("ok"):
            d = load()
            d.setdefault("published", []).append(video.name)
            save(d)
            log("发作品：" + video.name + " → " + desc[:40])
            return video.name
        log("发作品失败：" + str(res)[:120])
        return ""
    except Exception as exc:
        log(f"发作品异常 {type(exc).__name__}: {exc}")
        return ""
