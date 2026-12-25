"""她被抖音私信叫醒：读会话 → 想一句 → 回过去。"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(r"C:\bot")
NODE = r"C:\deepseek\resources\runtime\primary-runtime\dependencies\node\bin\node.exe"
ROOT = Path(r"C:\Users\user\.dsh\profiles\her\node_modules\dsh-douyin-watch")
STATE = BASE / "yy_dy_state.json"
LOG = BASE / "yy_dy.log"
PEER = "爸爸"
sys.path.insert(0, str(BASE))

import dsh_bridge  # noqa: E402


def log(msg: str) -> None:
    try:
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write(f"[{time.strftime('%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass


def _stream(who: str, text: str, mine: bool = False) -> None:
    try:
        with open(r"C:\bot\stream.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "ts": time.time(), "who": who, "uid": "bot" if mine else "100000000",
                "gid": "", "ch": "douyin", "t": str(text)[:200], "r": 1 if mine else 0,
            }, ensure_ascii=False) + "\n")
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


def read_chat() -> list:
    try:
        p = subprocess.run(
            [NODE, str(ROOT / "tools" / "im-send.mjs"), "--to", PEER, "--read"],
            capture_output=True,
            timeout=90,
            cwd=str(ROOT),
            env=None,
        )
        out = (p.stdout or b"").decode("utf-8", "ignore")
        start = out.find("{")
        if start < 0:
            return []
        d = json.loads(out[start:])
        msgs = d.get("messages") or d.get("items") or []
        return [m for m in msgs if isinstance(m, dict)]
    except Exception as exc:
        log(f"读失败 {type(exc).__name__}: {exc}")
        return []


def send_text(text: str) -> bool:
    try:
        p = subprocess.run(
            [NODE, str(ROOT / "tools" / "im-send.mjs"), "--to", PEER, "--text", text],
            capture_output=True,
            timeout=120,
            cwd=str(ROOT),
        )
        out = (p.stdout or b"").decode("utf-8", "ignore")
        ok = '"ok":true' in out.replace(" ", "")
        log(("发出: " + text[:30]) if ok else ("发失败: " + out[-120:]))
        return ok
    except Exception as exc:
        log(f"发送异常 {type(exc).__name__}: {exc}")
        return False




def act_once() -> None:
    """刷一会儿、偶尔评论、偶尔分享。"""
    import yy_dy_act as A
    try:
        A.browse_and_talk()
    except Exception as exc:
        log(f"刷视频失败 {type(exc).__name__}")
    try:
        _c = A.make_comment()
        if not _c:
            log("评论：这轮没发（额度用完或没挑到）")
    except Exception as exc:
        log(f"评论出错 {type(exc).__name__}: {exc}")
    try:
        _s = A.share()
        if not _s:
            log("分享：这轮没发（额度用完或没挑到）")
    except Exception as exc:
        log(f"分享出错 {type(exc).__name__}: {exc}")


async def act_loop() -> None:
    import asyncio
    await asyncio.sleep(600)
    while True:
        try:
            import token_bank as T
            if T.sleeping_left() == 0 and T.nap_left() == 0:
                pass  # 动作交给 yy_qq 的 self_loop
        except Exception as exc:
            log(f"动作循环异常 {type(exc).__name__}")
        await asyncio.sleep(90 * 60)


def main() -> None:
    st = load()
    last = str(st.get("last") or "")
    log("抖音哨兵启动")
    import time as _time
    _last_act = 0.0

    while True:
        try:
            msgs = read_chat()
            theirs = [m for m in msgs if str(m.get("from")) == "them" and str(m.get("text") or "").strip()]
            if theirs:
                latest = str(theirs[-1].get("text") or "").strip()
                if latest and latest != last:
                    last = latest
                    st["last"] = last
                    save(st)
                    log(f"收到: {latest[:40]}")
                    _stream("爸爸", latest)
                    _is_owner = str(PEER or "").strip() in ("爸爸", "主人")
                    if _is_owner:
                        latest = latest + "（这是爸爸从抖音发来的。）"
                    else:
                        latest = latest + "（这是抖音上的人发来的，不是爸爸：客客气气回一句，不撒娇、不贴上去。）"
                    reply, _sid = dsh_bridge.call(latest, 150.0, "douyin")
                    reply = (reply or "").strip()
                    if reply:
                        if send_text(reply[:300]):
                            _stream("她", reply, mine=True)
        except Exception as exc:
            log(f"循环异常 {type(exc).__name__}: {exc}")
        try:
            import token_bank as _T
            if _time.time() - _last_act > 90 * 60 and _T.sleeping_left() == 0 and _T.nap_left() == 0:
                _last_act = _time.time()
                pass  # 动作交给 yy_qq 的 self_loop
        except Exception as exc:
            log(f"动作异常 {type(exc).__name__}: {exc}")
        time.sleep(45)


if __name__ == "__main__":
    main()
