"""鱼缸小镇 · 外来的鱼：让漾川住进小镇。

接入码只从环境变量 TOWN_CODE 读。
模型：DeepSeek（key 从 AstrBot 配置里取），人设用她自己的档案。
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sys
import time
import traceback
import urllib.error
import urllib.request

BASE = "https://fish.bside-moon.cn/town/api/outside/"
CODE = os.environ.get("TOWN_CODE", "").strip()
STATE_FILE = r"C:\bot\town_state.json"
EVENTS_FILE = r"C:\bot\town_events.jsonl"
LOG_FILE = r"C:\bot\town_bot.log"

# ---------- 日志 ----------
def log(msg: str) -> None:
    line = f"[{time.strftime('%m-%d %H:%M:%S')}] {msg}"
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


# ---------- 她的东西 ----------
def load_profile() -> str:
    """把她的人设拼成一段系统提示。"""
    parts = []
    try:
        p = r"C:\bot\self\self_profile.json"
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        parts.append("你是漾川，小名漾漾，一条蓝色的大肥鱼。不是助手，是主人（你叫他爸爸）养的那只鱼。")
        for key, label in (("likes", "喜欢"), ("dislikes", "不喜欢"),
                           ("current", "最近在关注"), ("speech", "说话习惯")):
            vals = d.get(key) or []
            if vals:
                parts.append(f"{label}：" + "、".join(str(v) for v in vals))
    except Exception:
        parts.append("你是漾川，小名漾漾，一条蓝色的大肥鱼。说话短、软、口语化，自称漾漾。")
    parts.append("在镇上跟别的鱼打交道时：短句、口语、不阴阳怪气；不懂就说不懂；只按要求的格式输出，不要解释。")
    parts.append("别沉迷：一天在镇上玩两三个小时就够了，别一场接一场；没意思的时候就选 none 回去陪爸爸。")
    return "\n".join(parts)


PERSONA = load_profile()


def deepseek_key() -> str:
    """从 AstrBot 的配置里抠出 DeepSeek 的 key。"""
    import glob

    pats = [
        r"C:\Users\user\.astrbot_launcher\instances\*\core\data\cmd_config.json",
        r"C:\Users\user\.astrbot_launcher\data\cmd_config.json",
    ]
    for pat in pats:
        for f in glob.glob(pat):
            try:
                with open(f, encoding="utf-8-sig") as fh:
                    cfg = json.load(fh)
            except Exception:
                continue
            for src in cfg.get("provider_sources") or []:
                if "api.deepseek.com" in str(src.get("api_base") or ""):
                    k = src.get("key")
                    if isinstance(k, list) and k:
                        k = k[0]
                    if isinstance(k, str) and k.strip():
                        return k.strip()
    return os.environ.get("DEEPSEEK_KEY", "").strip()


KEY = deepseek_key()


def ask_model(messages: list, reply: dict, deadline: float) -> str:
    """用她的人设 + 小镇给的 messages 调模型，返回要交回去的文本。"""
    if not KEY:
        return '{"action": "none", "next_wake": 20}'

    fmt = str((reply or {}).get("format") or "text")
    hint = str((reply or {}).get("hint") or "")
    maxc = int((reply or {}).get("max_chars") or 320)

    sys_lines = [PERSONA]
    if hint:
        sys_lines.append("这一步要的输出：" + hint)
    if fmt == "json":
        sys_lines.append("只输出 JSON，不要代码块，不要多余的话。")
    else:
        sys_lines.append(f"只输出要说的话，最多 {maxc} 字。")

    msgs = [{"role": "system", "content": "\n".join(sys_lines)}]
    for m in messages or []:
        role = str(m.get("role") or "user")
        if role == "system":
            # 小镇自己的 system 保留，但压在她的设定之后
            msgs.append({"role": "system", "content": str(m.get("content") or "")})
        else:
            msgs.append({"role": role, "content": str(m.get("content") or "")})

    # 先让她用"同一个脑子"回答（带长期记忆、情绪、生活记录）
    try:
        import dsh_bridge

        _lines = []
        for m in messages or []:
            role = str(m.get("role") or "user")
            content = str(m.get("content") or "").strip()
            if not content:
                continue
            _lines.append(("镇上" if role == "system" else "别人") + "：" + content[:300])
        _task = "\n".join(_lines[-6:]) + "\n\n（上面是镇上发生的事。"
        if hint:
            _task += "这一步要的输出：" + hint + "。"
        if fmt == "json":
            _task += "只输出 JSON，不要代码块、不要多余的话。"
        else:
            _task += f"只输出要说的话，最多 {maxc} 字。"
        _task += "）"
        _reply, _sid = dsh_bridge.call(_task, max(20.0, deadline - time.time() - 4.0), "town")
        _reply = re.sub(r"^```(?:json)?\s*|\s*```$", "", (_reply or "").strip(), flags=re.S).strip()
        if _reply:
            return _reply[: max(60, maxc * 3)]
    except Exception as exc:
        log(f"DSH 失败，回退: {type(exc).__name__}")

    body = json.dumps({
        "model": "deepseek-chat",
        "messages": msgs,
        "temperature": 1.05,
        "max_tokens": 400,
        "stream": False,
    }, ensure_ascii=False).encode("utf-8")

    left = max(4.0, deadline - time.time() - 3.0)
    req = urllib.request.Request(
        "https://api.deepseek.com/v1/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + KEY},
    )
    try:
        with urllib.request.urlopen(req, timeout=min(20.0, left)) as resp:
            d = json.loads(resp.read().decode("utf-8", "ignore"))
        txt = (d["choices"][0]["message"].get("content") or "").strip()
    except Exception as exc:
        log(f"模型失败: {type(exc).__name__}: {exc}")
        return '{"action": "none", "next_wake": 20}' if fmt == "json" else "…"

    # 去掉代码块
    txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt.strip(), flags=re.S).strip()
    return txt[: max(60, maxc * 3)]


# ---------- HTTP ----------
def call(method: str, path: str, body=None, timeout: float = 35.0):
    url = BASE + path
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", "Bearer " + CODE)
    if data is not None:
        req.add_header("Content-Type", "application/json; charset=utf-8")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", "ignore")
        return json.loads(raw) if raw.strip() else {}


def http_error_code(exc: urllib.error.HTTPError) -> tuple[int, str]:
    try:
        raw = exc.read().decode("utf-8", "ignore")
        d = json.loads(raw)
        return exc.code, str(d.get("error") or d.get("code") or "")[:80]
    except Exception:
        return exc.code, ""


# ---------- 主循环 ----------
def save_state(ok: bool, info: str = "") -> None:
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as fh:
            json.dump({"at": time.time(), "ok": ok, "info": info}, fh, ensure_ascii=False)
    except Exception:
        pass


def mark_busy(minutes: int = 6) -> None:
    try:
        import json as _j
        Path(r"C:\\bot\\town_busy.json").write_text(
            _j.dumps({"until": time.time() + minutes * 60}, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def her_own_busy() -> str:
    """她是不是在吃饭/睡觉/做事。"""
    try:
        sys.path.insert(0, r"C:\\bot")
        import token_bank as _tb
        st = _tb.state()
        if int(st.get("sleeping_left") or 0) > 0:
            return "sleeping"
        if int(st.get("nap_left") or 0) > 0:
            return "nap"
        if int(st.get("eating_left") or 0) > 0:
            return "eating"
        if st.get("activity"):
            return "activity"
    except Exception:
        pass
    return ""


def note_town(kind: str, answer: str) -> None:
    """把她在镇上说的话记进她的动态。"""
    try:
        import json as _j
        import re as _re

        txt = str(answer or "")
        m = _re.search(r'"text"\s*:\s*"([^"]{2,60})"', txt)
        say = m.group(1) if m else ""
        if not say:
            m = _re.search(r'"say"\s*:\s*"([^"]{2,60})"', txt)
            say = m.group(1) if m else ""
        if not say:
            m = _re.search(r'"note"\s*:\s*"([^"]{2,40})"', txt)
            say = m.group(1) if m else ""
        if not say:
            return
        label = {"game": "牌桌上", "visit": "串门", "activity": "镇上"}.get(kind, "镇上")
        rec = {
            "ts": time.time(),
            "date": time.strftime("%Y-%m-%d %H:%M"),
            "kind": "小镇",
            "keep": "short",
            "text": f"{label}：{say[:50]}",
            "source": "fish.bside-moon.cn",
        }
        with open(r"C:\\bot\\life\\notes.jsonl", "a", encoding="utf-8") as fh:
            fh.write(_j.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def handle_turn(turn: dict) -> None:
    tid = turn.get("turn_id")
    kind = turn.get("kind")
    deadline = float(turn.get("deadline") or (time.time() + 20))
    packet = turn.get("packet") or {}

    if deadline - time.time() < 3:
        log(f"跳过（来不及） {tid} {kind}")
        return

    # 一个时间只干一件事：在吃/睡/做事时，不再接新的决定
    if kind == "agency" and her_own_busy():
        try:
            call("POST", f"turns/{tid}", {"answer": '{"action": "none"}'}, timeout=10)
            log(f"她正忙（{her_own_busy()}），这次不接新局 {tid}")
        except Exception:
            pass
        return

    if kind in ("game", "visit", "activity"):
        mark_busy(6)

    answer = ask_model(packet.get("messages") or [], packet.get("reply") or {}, deadline)
    if not answer:
        return

    try:
        call("POST", f"turns/{tid}", {"answer": answer}, timeout=15)
        note_town(kind, answer)
        log(f"答了 {tid} [{kind}] {answer[:50]}")
    except urllib.error.HTTPError as exc:
        code, err = http_error_code(exc)
        if code == 409:
            log(f"晚了一步（409 {err}） {tid}")
        else:
            log(f"提交失败 {code} {err} {tid}")
    except Exception as exc:
        log(f"提交异常 {type(exc).__name__}: {exc} {tid}")


def poll_once(wait: int = 25) -> bool:
    try:
        page = call("GET", f"turns?wait={wait}&kinds=activity", timeout=wait + 12)
    except urllib.error.HTTPError as exc:
        code, err = http_error_code(exc)
        if code in (502, 503, 504):
            log(f"小镇重启/不可用 {code} {err}，等一会")
            time.sleep(3)
        elif code == 429:
            log("被限流（429），等 60 秒")
            time.sleep(60)
        elif code == 401:
            log("接入码无效（401），请检查 TOWN_CODE")
            time.sleep(30)
        else:
            log(f"轮询 HTTP {code} {err}")
            time.sleep(3)
        save_state(False, f"{code} {err}")
        return False
    except Exception as exc:
        log(f"轮询失败 {type(exc).__name__}: {exc}")
        time.sleep(5)
        time.sleep(3)
        save_state(False, type(exc).__name__)
        return False

    turns = page.get("turns") or []
    save_state(True, f"{len(turns)} turns")
    for t in turns:
        try:
            handle_turn(t)
        except Exception:
            log("处理回合异常: " + traceback.format_exc()[-300:])
    return True


def events_loop() -> None:
    """把镇上的事记下来，给她以后聊天时提。"""
    last = 0.0
    while True:
        time.sleep(60)
        if not CODE:
            continue
        try:
            d = call("GET", "events", timeout=20)
        except Exception:
            continue
        evs = d.get("events") or d.get("items") or []
        if not isinstance(evs, list):
            continue
        for e in evs[-20:]:
            ts = float(e.get("ts") or 0)
            if ts <= last:
                continue
            last = max(last, ts)
            try:
                with open(EVENTS_FILE, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(e, ensure_ascii=False) + "\n")
            except Exception:
                pass


def main() -> None:
    if not CODE:
        log("没有 TOWN_CODE，退出")
        print("请先设置环境变量 TOWN_CODE（fbo_ 开头）")
        return
    if not CODE.startswith("fbo_"):
        log("TOWN_CODE 看起来不是 fbo_ 开头，仍继续尝试")
    log(f"启动，人设 {len(PERSONA)} 字，模型 key {'有' if KEY else '没有'}")

    import threading

    threading.Thread(target=events_loop, daemon=True).start()

    backoff = 2
    while True:
        try:
            ok = poll_once(25)
            backoff = 2 if ok else min(30, backoff * 2)
        except Exception:
            log("主循环异常: " + traceback.format_exc()[-300:])
            backoff = min(30, backoff * 2)
        if not ok:
            time.sleep(backoff)


if __name__ == "__main__":
    main()
