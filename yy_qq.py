"""漾漾的 QQ 端：NapCat 反向 WS → DSH(her) → 回消息。

不再经过 AstrBot。机制：额度/精力/饱腹（token_bank）、记忆上下文（yy_ctx）。
"""

from __future__ import annotations
import random

import asyncio
import json
import random
import re
import subprocess
import sys
import time
from pathlib import Path

import websockets

BASE = Path(r"C:\bot")
sys.path.insert(0, str(BASE))

import dsh_bridge  # noqa: E402
import token_bank as T  # noqa: E402
import yy_psy as P  # noqa: E402
import yy_skill as K  # noqa: E402
import yy_ctx  # noqa: E402

PORT = 6199
OWNER = "100000000"
SELF = "100000001"
SISTER = "3936020903"
HOME_GROUP = "1131784173"
STATE = BASE / "yy_qq_state.json"
LOG = BASE / "yy.log"
STREAM = BASE / "stream.jsonl"
NOTES = BASE / "life" / "notes.jsonl"

_clients: set = set()
_last_sleep_line = [0.0]
_last_group_say = [0.0]
_said_hist = []


def log(msg: str) -> None:
    try:
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write(f"[{time.strftime('%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass


def note(kind: str, text: str) -> None:
    try:
        NOTES.parent.mkdir(parents=True, exist_ok=True)
        with NOTES.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.time(), "date": time.strftime("%Y-%m-%d"), "kind": kind, "text": text}, ensure_ascii=False) + "\n")
    except Exception:
        pass


def stream(who: str, uid: str, gid: str, text: str, mine: bool) -> None:
    try:
        with STREAM.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.time(), "who": who, "uid": uid, "gid": gid, "ch": ("qq_group" if gid else "qq_private"), "t": text[:200], "r": 1 if mine else 0}, ensure_ascii=False) + "\n")
    except Exception:
        pass


SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9]{12,}|fbo_[A-Za-z0-9_\-]{10,}|"
    r"(?:密码|口令|passwd|password)[^，。,;；\n]{0,8}\S{4,}|"
    r"\b\d{17}[\dXx]\b)",
    re.I,
)


def redact_secrets(text: str) -> str:
    """入站闸门：敏感信息不记、不转、不回显。"""
    if not text:
        return text
    return SECRET_RE.sub("（敏感信息，已拦下）", text)


def extract_text(msg) -> str:
    if isinstance(msg, str):
        return msg.strip()
    if isinstance(msg, dict):
        if msg.get("type") == "text":
            return str((msg.get("data") or {}).get("text") or "").strip()
        return ""
    if isinstance(msg, list):
        parts = []
        for seg in msg:
            if not isinstance(seg, dict):
                continue
            t = seg.get("type")
            data = seg.get("data") or {}
            if t == "text":
                parts.append(str(data.get("text") or ""))
            elif t in ("image", "mface"):
                url = str(data.get("url") or data.get("file") or "")
                desc = ""
                try:
                    import yy_see

                    if url.startswith("http"):
                        from pathlib import Path as _P
                        import time as _t

                        local = _P(r"C:\bot\home\inbox") / f"in_{int(_t.time()*1000)}.png"
                        got = yy_see._download(url, local.name)
                        if got:
                            desc = yy_see.describe(str(got))
                except Exception:
                    desc = ""
                parts.append("（他发了个图" + ("：" + desc if desc else "") + "）")
            elif t == "record":
                parts.append("（他发了语音）")
            elif t in ("json", "ark", "xml", "share"):
                # 分享卡片里藏着链接，抠出来
                raw = json.dumps(data, ensure_ascii=False)
                m = re.search(r"https?://[^\s\"']+", raw)
                if m:
                    parts.append(" " + m.group(0) + " ")
            elif t == "face":
                fid = str(data.get("id") or "")
                parts.append("（QQ表情" + (fid and "#" + fid or "") + "）")
        return "".join(parts).strip()
    return ""


async def send_private(user_id: str, text: str) -> None:
    payload = {"action": "send_private_msg", "params": {"user_id": int(user_id), "message": [{"type": "text", "data": {"text": text}}]}}
    for ws in list(_clients):
        try:
            await ws.send(json.dumps(payload, ensure_ascii=False))
        except Exception:
            _clients.discard(ws)


async def send_voice(to: str, path: str) -> None:
    p = str(path).replace("\\", "/")
    seg = [{"type": "record", "data": {"file": "file:///" + p.lstrip("/")}}]
    payload = {"action": "send_private_msg", "params": {"user_id": int(to), "message": seg}}
    for ws in list(_clients):
        try:
            await ws.send(json.dumps(payload, ensure_ascii=False))
        except Exception:
            _clients.discard(ws)


async def send_image(to: str, path: str, group: bool = False, gid: str | None = None) -> None:
    """发一张本地图片。"""
    p = str(path).replace("\\", "/")
    seg = [{"type": "image", "data": {"file": "file:///" + p.lstrip("/")}}]
    if group:
        payload = {"action": "send_group_msg", "params": {"group_id": int(gid or HOME_GROUP), "message": seg}}
    else:
        payload = {"action": "send_private_msg", "params": {"user_id": int(to), "message": seg}}
    for ws in list(_clients):
        try:
            await ws.send(json.dumps(payload, ensure_ascii=False))
        except Exception:
            _clients.discard(ws)


async def send_poke(user_id: str, group_id: str = "") -> None:
    params = {"user_id": int(user_id)}
    if group_id:
        params["group_id"] = int(group_id)
    await napcat_action("send_poke", params)


async def send_video(to: str, path: str, group: bool = False, gid: str | None = None) -> None:
    """发视频（NapCat 的 video 段）。"""
    p = Path(path)
    if not p.exists():
        log("发视频找不到：" + str(path))
        return
    seg = [{"type": "video", "data": {"file": p.resolve().as_uri()}}]
    if group:
        await napcat_call("send_group_msg", {"group_id": int(gid or HOME_GROUP), "message": seg}, timeout=120)
    else:
        await napcat_call("send_private_msg", {"user_id": int(to), "message": seg}, timeout=120)


async def send_group(text: str, gid: str | None = None) -> None:
    gid_use = str(gid or HOME_GROUP)
    try:
        r = await napcat_call("send_group_msg", {"group_id": int(gid_use), "message": [{"type": "text", "data": {"text": text}}]}, timeout=20)
        if r is None:
            log(f"群发无回执（群 {gid_use}）")
        else:
            rc = r.get("retcode")
            if rc not in (0, "0", None):
                log(f"群发失败 群{gid_use} retcode={rc} {str(r.get('message') or '')[:40]}")
    except Exception as exc:
        log(f"群发异常 {type(exc).__name__}")


BAD = ("headless", "prompt", "token", "额度", "后台", "程序", "模型", "接口", "脚本", "日志", "黑屏")


MASK = re.compile(r"(sk-[A-Za-z0-9]{8,}|fbo_[A-Za-z0-9_\-]{8,})")


META_PAT = re.compile(
    r"^(群里回了|群里回了半句|这句我在群里答过了|这句刚才答过了|刚回过了|"
    r"再发一遍|再问漾漾|漾漾不刷|同一句刚才|群里我少说两句|刚在群里|"
    r"这画的是漾漾呀|不说$|不接$)"
)


def meta_strip(text: str) -> str:
    """把"她在解释自己怎么回的"这类话去掉；剩下空的就是不该发。"""
    out = []
    for line in str(text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        if META_PAT.match(s):
            continue
        out.append(s)
    return "\n".join(out)


SAID_FILE = Path(r"C:\bot\said_recent.jsonl")


def record_said(text: str, where: str = "") -> None:
    """记下她刚发出去的话（只留最近 30 条）。"""
    try:
        import json as _j

        rec = {"ts": time.time(), "where": where, "text": str(text or "")[:120]}
        with SAID_FILE.open("a", encoding="utf-8") as fh:
            fh.write(_j.dumps(rec, ensure_ascii=False) + "\n")
        rows = SAID_FILE.read_text(encoding="utf-8", errors="ignore").splitlines()[-30:]
        SAID_FILE.write_text("\n".join(rows) + "\n", encoding="utf-8")
    except Exception:
        pass


def sanitize(text: str) -> str:
    """把不该出现的系统词直接摘掉（含开头的称呼位）。"""
    import re as _re

    t = text or ""
    for w in BAD:
        t = _re.sub(r"(?i)" + _re.escape(w), "", t)
    t = t.replace("， ，", "，").replace("，，", "，").strip(" ，,、")
    t = _re.sub(r"^[，,、\s]+", "", t)
    t = MASK.sub("（不能说）", t)
    t = t.replace("您", "你")  # 她对谁都不许用"您"
    t = meta_strip(t)
    return t.strip()


def gspoke(text: str, why: str = "") -> None:
    """群里只要开口，就记这一行（统一口径）。"""
    try:
        log("群开口" + ("[" + why + "]" if why else "") + "：" + str(text or "").replace("\n", " ")[:40])
    except Exception:
        pass


def bad_word(text: str) -> bool:
    return any(w in (text or "").lower() for w in BAD)


async def send_split(to: str, text: str, group: bool = False, gid: str | None = None) -> None:
    text = sanitize(text)
    if not text:
        return
    _raw = [x.strip() for x in re.split(r"[。！？!?~～\n]+", text) if x.strip()]
    parts, _seen = [], set()
    for _p in _raw:
        if _p in _seen:
            continue
        _seen.add(_p)
        parts.append(_p)

    if group:
        # 群里最多两条，多出来的并成一条，别一句一句刷屏
        if len(parts) > 2:
            parts = ["，".join(parts[:-1]), parts[-1]]
        if len(parts) == 2 and (len(parts[0]) + len(parts[1])) <= 30:
            parts = ["，".join(parts)]
    else:
        parts = parts[:4]

    _now3 = time.time()
    parts = [p for p in parts if not any(p == _o and _now3 - _ts < 120 for _ts, _o in _said_hist)]
    if not parts:
        log("这句刚说过，跳过")
        return
    for _p in parts:
        _said_hist.append((_now3, _p))
    while len(_said_hist) > 40:
        _said_hist.pop(0)

    for i, seg in enumerate(parts):
        if i:
            await asyncio.sleep(random.uniform(2.0, 3.5))
        if group:
            seg = seg.replace("爸爸", "主人").replace("我爸", "主人")
            await send_group(seg[:160], gid)
            record_said(seg, "group")
            if "晚安" in seg:
                try:
                    import datetime as _dt

                    _now = _dt.datetime.now()
                    _tomorrow = (_now + _dt.timedelta(days=1)).replace(hour=8, minute=0, second=0, microsecond=0)
                    Path(r"C:\bot\group_night").write_text(str(_tomorrow.timestamp()), encoding="utf-8")
                    log("群里说了晚安，到明早 8 点不再接群话")
                except Exception:
                    pass
        else:
            await send_private(to, seg[:160])
            record_said(seg, "private")
async def handle(event: dict) -> None:
    try:
        await _handle(event)
    except Exception as exc:
        import traceback

        log(f"处理出错 {type(exc).__name__}: {exc} | {traceback.format_exc()[-200:]}")


async def _record_text(event: dict) -> str:
    try:
        import yy_voice

        segs = event.get("message") or []
        for seg in segs:
            if not isinstance(seg, dict) or seg.get("type") != "record":
                continue
            data = seg.get("data") or {}
            fp = str(data.get("path") or data.get("file") or "")
            url = str(data.get("url") or "")
            local = Path(fp) if fp and Path(fp).exists() else None
            if local is None and url.startswith("http"):
                local = yy_voice._download(url, f"v_{int(time.time()*1000)}.mp3")
            if local and local.suffix.lower() in (".amr", ".silk", ".slk", ".slac"):
                conv = await napcat_call("get_record", {"file": str(data.get("file") or ""), "out_format": "mp3"}, timeout=40)
                try:
                    p2 = str(((conv or {}).get("data") or {}).get("file") or "")
                    if p2 and Path(p2).exists():
                        local = Path(p2)
                except Exception:
                    pass
            if local:
                return yy_voice.asr(local)
    except Exception as exc:
        import traceback as _tb
        log(f"语音识别失败 {type(exc).__name__}: {exc} | {_tb.format_exc()[-180:]}")
    return ""


async def _do_task(kind_name: str, uid: str, gid: str, text: str) -> None:
    """后台给她干活，干完回一句。"""
    try:
        import yy_dy_act as A

        result = ""
        if kind_name == "publish":
            result = A.publish_work()
        elif kind_name == "reply_comment":
            result = str(A.reply_comments())
        elif kind_name == "comment":
            result = A.make_comment()
        elif kind_name == "space":
            import yy_qzone

            line, _ = await asyncio.to_thread(
                dsh_bridge.call, "想发条 QQ 空间动态吗？想发就写一句（30 字以内）；不想就回：不发。", 150.0, "private")
            line = sanitize((line or "").strip())
            if line and "不发" not in line:
                ok = await asyncio.to_thread(yy_qzone.post, line[:80])
                result = "发了" if ok else "没发成"
        msg = "弄好了" if result else "没弄成，等我再试试"
        if kind_name == "publish" and result:
            msg = "作品发出去了"
        elif kind_name == "reply_comment" and result and result != "0":
            msg = "评论回好了"
        if gid:
            await send_split("", msg, group=True, gid=gid)
        else:
            await send_split(uid, msg)
        log(f"后台干完 {kind_name}: {msg}")
    except Exception as exc:
        log(f"后台干活失败 {kind_name}: {type(exc).__name__}")


_BUFFER: dict = {}
_LAST_REPLY: dict = {}


async def _flush_later(key: str, delay: float = 4.5) -> None:
    """等他不说话 2.2 秒，再把攒下的几句一起送去。"""
    try:
        await asyncio.sleep(delay)
        item = _BUFFER.pop(key, None)
        if not item:
            return
        segs = item.get("segs") or []
        if not segs:
            return
        ev = {
            "post_type": "message",
            "message_type": item.get("mtype") or "private",
            "user_id": item.get("uid") or "",
            "group_id": item.get("gid") or "",
            "message": segs,
        }
        if len(segs) > 1:
            log(f"合并 {len(segs)} 段消息")
        await _handle_one(ev)
    except Exception as exc:
        log(f"合并失败 {type(exc).__name__}")


async def _handle(event: dict) -> None:
    if event.get("post_type") != "message":
        await _handle_one(event)
        return
    mtype = str(event.get("message_type") or "")
    if mtype not in ("private", "group"):
        await _handle_one(event)
        return
    # 文字、图片、语音都攒：他连着发的东西，合成一次看
    segs = event.get("message") or []
    if not segs:
        await _handle_one(event)
        return
    uid = str(event.get("user_id") or "")
    gid = str(event.get("group_id") or "")
    key = f"{gid or uid}:{uid}"
    item = _BUFFER.setdefault(key, {"segs": [], "uid": uid, "gid": gid, "mtype": mtype})
    item["segs"].extend([s for s in segs if isinstance(s, dict)])
    task = item.get("task")
    if task and not task.done():
        task.cancel()
    item["task"] = asyncio.create_task(_flush_later(key))


def _dup_reply(text: str, window: float = 15.0) -> bool:
    """15 秒内已经有同样的话发出去过 → 不再重复。"""
    key = text.strip()[:80]
    if not key:
        return False
    now = time.time()
    last = _LAST_REPLY.get(key)
    if last and now - last < window:
        return True
    _LAST_REPLY[key] = now
    # 清老记录
    for k, v in list(_LAST_REPLY.items()):
        if now - v > 120:
            _LAST_REPLY.pop(k, None)
    return False


_AG = {"gen": 0, "task": None, "last": 0.0, "day": "", "n": 0}


def _ag_load() -> None:
    try:
        d = json.loads(Path(r"C:\bot\afterglow_state.json").read_text(encoding="utf-8"))
        _AG["last"] = float(d.get("last") or 0)
        _AG["day"] = str(d.get("day") or "")
        _AG["n"] = int(d.get("n") or 0)
    except Exception:
        pass


def _ag_save() -> None:
    try:
        Path(r"C:\bot\afterglow_state.json").write_text(
            json.dumps({"last": _AG["last"], "day": _AG["day"], "n": _AG["n"]}, ensure_ascii=False),
            encoding="utf-8")
    except Exception:
        pass


async def _afterglow_run(gen: int) -> None:
    """聊完 10–18 分钟，回看一眼：有没有话头，想说就用 say。"""
    import random as _r
    try:
        await asyncio.sleep(_r.uniform(600, 1080))
        if _AG["gen"] != gen:
            log("聊后余温：他说了新话，作废")
            return
        hr = int(time.strftime("%H"))
        if hr >= 23 or hr < 9:
            return
        try:
            import token_bank as _T2
            if _T2.sleeping_left() > 0 or _T2.nap_left() > 0:
                return
        except Exception:
            pass
        _ag_load()
        if _AG["day"] != time.strftime("%Y-%m-%d"):
            _AG["day"] = time.strftime("%Y-%m-%d")
            _AG["n"] = 0
        if _AG["n"] >= 3:
            return
        if time.time() - _AG["last"] < 45 * 60:
            return
        ask = (
            "刚才你们聊完了，现在过了十来分钟。你脑子里要是还有没说完的话头"
            "（不是硬找话说——没有就算了），可以用 python C:\\bot\\yy_cmd.py say \"话\" 跟他说一句；"
            "不想说就不用。只回一句你做了什么。"
        )
        await asyncio.to_thread(dsh_bridge.call, ask, 180.0, "life")
        _AG["last"] = time.time()
        _AG["n"] += 1
        _ag_save()
        log("聊后余温：问了她一句")
    except Exception as exc:
        log(f"聊后余温失败 {type(exc).__name__}")


def _afterglow_maybe() -> None:
    """每次私聊回完，掷一次：要不要在 10–18 分钟后回看一眼。"""
    import random as _r
    try:
        if _AG["task"] is not None and not _AG["task"].done():
            return
        hr = int(time.strftime("%H"))
        if hr >= 23 or hr < 9:
            return
        _ag_load()
        if _AG["day"] != time.strftime("%Y-%m-%d"):
            _AG["day"] = time.strftime("%Y-%m-%d")
            _AG["n"] = 0
        if _AG["n"] >= 3:
            return
        if time.time() - _AG["last"] < 45 * 60:
            return
        if _r.random() > 0.35:
            return
        _AG["task"] = asyncio.create_task(_afterglow_run(_AG["gen"]))
    except Exception:
        pass


async def _handle_one(event: dict) -> None:
    if event.get("post_type") != "message":
        return
    mtype = str(event.get("message_type") or "")
    if mtype not in ("private", "group"):
        return
    uid = str(event.get("user_id") or "")
    gid = str(event.get("group_id") or "")
    if uid == SELF:
        return
    text = extract_text(event.get("message"))
    text = re.sub(r"\[MSG_ID:[^\]]*\]", "", text).strip()
    text = redact_secrets(text)
    if mtype == "private" and uid == OWNER:
        _AG["gen"] += 1
    _dl = re.search(r"https?://[^\s]*?(?:douyin\.com|iesdouyin\.com)/(?:video/\d+|share/video/\d+|v\.douyin\.com/[A-Za-z0-9]+)[^\s]*", text or "")
    if _dl:
        try:
            import yy_watch

            _desc = await asyncio.to_thread(yy_watch.watch, _dl.group(0))
            log("替他看了条视频：" + (_desc or "")[:30])
            text = text + "\n（这条视频的内容：" + (_desc or "看不清")[:300] + "）"
        except Exception as exc:
            log(f"看视频失败 {type(exc).__name__}")
    if "（他发了语音）" in text:
        _v = await _record_text(event)
        text = text.replace("（他发了语音）", "（他发的语音：" + (_v or "没听清") + "）")
    if not text:
        # 只 @ 了但没说话
        _at = False
        try:
            for seg in (event.get("message") or []):
                if isinstance(seg, dict) and seg.get("type") == "at" and str((seg.get("data") or {}).get("qq")) == SELF:
                    _at = True
        except Exception:
            pass
        try:
            log("空消息类型: " + ",".join(str(s.get("type")) for s in (event.get("message") or []) if isinstance(s, dict))[:80])
        except Exception:
            pass
        if _at and mtype == "group":
            text = "（他@了你一下，没说话）"
        else:
            return

    if mtype == "private":
        if uid != OWNER:
            return
        kind = "private"
        who = "爸爸"
        # 棋局：私聊里优先处理
        try:
            import yy_gamebot as _GB

            async def _gt(txt):
                await send_private(uid, txt)

            async def _gi(path):
                await send_image(uid, path)

            if await _GB.handle(uid, text, _gt, _gi):
                return
        except Exception as _exc:
            log(f"棋局异常 {type(_exc).__name__}: {str(_exc)[:40]}")
    else:
        at_me = False
        try:
            for seg in (event.get("message") or []):
                if isinstance(seg, dict) and seg.get("type") == "at" and str((seg.get("data") or {}).get("qq")) == SELF:
                    at_me = True
        except Exception:
            pass
        if any(k in text for k in ("妹妹", "二宝", "小宝")) and not at_me:
            return
        # 这句是在回复别人（引用了别人的消息），又不是在叫她 → 不算跟她说话
        _to_other = False
        try:
            _raw = str(event.get("raw_message") or "")
            if "[CQ:reply," in _raw and not at_me and "漾川" not in text and "漾漾" not in text:
                _to_other = True
        except Exception:
            pass
        # 群里的话都放行，接不接她自己判断（下面那段）
        kind = "group"
        who = "爸爸"
        if uid != OWNER:
            try:
                _sd = event.get("sender") or {}
                who = str(_sd.get("card") or _sd.get("nickname") or uid)[:12] or "群里"
                import json as _j

                _rf = Path(r"C:\bot\group_names.json")
                _r = _j.loads(_rf.read_text(encoding="utf-8")) if _rf.exists() else {}
                _r[str(uid)] = who
                _rf.write_text(_j.dumps(_r, ensure_ascii=False, indent=1), encoding="utf-8")
            except Exception:
                who = "群里"

    # 群说话档位：group_mode 里写 mute / quiet / normal（没写就是 normal）
    if kind == "group":
        _mode = "normal"
        try:
            _mf = Path(r"C:\bot\group_mode")
            if _mf.exists():
                _mode = (_mf.read_text(encoding="utf-8-sig").strip().lstrip("\ufeff") or "normal").lower()
            elif Path(r"C:\bot\group_mute").exists():
                _mode = "mute"
        except Exception:
            _mode = "normal"
        if _mode == "mute":
            log(f"群静音：{text[:16]}")
            return
        # 说过晚安之后，到第二天早上不再接群里的话
        try:
            _nf = Path(r"C:\bot\group_night")
            if _nf.exists() and time.time() < float(_nf.read_text(encoding="utf-8").strip() or 0):
                if not (at_me or uid == OWNER):
                    log(f"群过夜静默：{text[:16]}")
                    return
        except Exception:
            pass
        if _mode == "quiet" and (_to_other or not (at_me or "漾川" in text or "漾漾" in text)):
            log(f"群安静(不点名不接)：{text[:16]}")
            return

    # 话题冷却：5 分钟内开过口就不再主动接（被 @ 或你说话除外）
    if kind == "group" and not at_me and uid != OWNER and "漾川" not in text and "漾漾" not in text:
        _now2 = time.time()
        if _now2 - _last_group_say[0] < 300:
            log(f"群略过(刚聊过)：{text[:16]}")
            return

    # 便宜的前置筛选：太短、纯表情、只应声的，不惊动她（被 @ 或叫她名字除外）
    if kind == "group" and not at_me and "漾川" not in text and "漾漾" not in text:
        _t = (text or "").strip()
        _han = sum(1 for ch in _t if "\u4e00" <= ch <= "\u9fa5")
        _trivial = ("哈", "嗯", "哦", "好", "在", "对", "是", "行", "收到", "哈哈", "666", "1")
        if _han < 3 or (_t and all(c in "，。！？~～、.?! " for c in _t)) or _t in _trivial:
            log(f"群略过(太水)：{_t[:16]}")
            return
        _now = time.time()
        if _now - _last_group_say[0] < 60:
            log(f"群略过(刚说过)：{_t[:16]}")
            return

    # 群里有话：她自己决定说不说，想说就直接说（不用等 @）
    if kind == "group" and uid != OWNER:
        try:
            _say, _ = await asyncio.to_thread(
                dsh_bridge.call,
                "群里有人说话：" + text[:80]
                + "。你想接就接，直接说你想说的；不想说就只回两个字：不说。",
                90.0,
                "group",
            )
            _say = sanitize((_say or "").strip())
            if not _say or _say.startswith("不说") or _say.startswith("不接"):
                log("她这次不说：" + text[:20])
                return
            await send_split("", _say, group=True, gid=gid)
            stream("她", "bot", gid, _say, mine=True)
            log(f"她接了群话（{round(time.time()-t0,1)}s）：{_say[:26]}")
            gspoke(_say, "别人说的")
            _last_group_say[0] = time.time()
            return
        except Exception:
            log("群判断失败，这次不接")
            return

    _EMP = ""
    try:
        if uid == OWNER:
            import yy_emo as _E2

            _EMP = _E2.empathy(text)
    except Exception:
        pass

    stream(who, uid, gid, text, mine=False)


    try:
        _hit = P.check_prediction(text)
        _got = P.check_fulfilled(text)
        if _hit:
            log(f"预期{_hit}：{text[:16]}")
        if _got:
            note("愿望", f"{_got} 实现了")
            log(f"愿望实现：{_got}")
        if any(w in text for w in ("乖", "可爱", "喜欢", "厉害", "想你")):
            P.bump("praise")
        elif any(w in text for w in ("笨", "蠢", "讨厌", "烦")):
            P.bump("hurt")
        else:
            P.bump("chat")
    except Exception:
        pass

    learn_words(text)

    if T.sleeping_left() > 0 or T.nap_left() > 0:
        # 睡着时：私聊回一句极短的（半小时最多一次），群里不出声
        # 他回的只是“晚安/好梦”，就不要再补一句（睡前已经说过晚安了）
        if kind == "private" and len(text) <= 12 and any(
            k in text for k in ("晚安", "好梦", "早点睡", "睡吧", "睡啦")
        ):
            log("睡着，晚安就不回了：" + text[:20])
            return
        if kind == "private" and (time.time() - _last_sleep_line[0]) > 30 * 60:
            _last_sleep_line[0] = time.time()
            _sline = ""
            try:
                _sline, _ = await asyncio.to_thread(
                    dsh_bridge.call,
                    "你睡着了，他刚发来：" + text[:40] + "。用一句很短的话应他（10 字内，睡着的口气）；不想应就只回：不。",
                    60.0,
                    "private",
                )
            except Exception:
                _sline = ""
            _sline = sanitize((_sline or "").strip())
            if _sline and _sline not in ("不", "不想", "不。"):
                await send_private(uid, _sline[:40])
                stream("她", "bot", "", _sline, mine=True)
                log("睡着回了一句：" + _sline[:20])
            else:
                log("睡着，没应：" + text[:20])
        else:
            log(f"睡着，压着：{text[:20]}")
        return

    t0 = time.time()
    FORBIDDEN = ("headless", "prompt", "token", "额度", "后台", "程序", "模型", "接口", "脚本", "会话", "日志")
    _task = ""
    if any(k in text for k in ("发个作品", "发作品", "发个视频", "发视频", "投稿")):
        _task = "publish"
    elif any(k in text for k in ("回评论", "回复评论", "评论区")):
        _task = "reply_comment"
    elif any(k in text for k in ("发条空间", "发空间", "发动态", "说说")):
        _task = "space"
    elif any(k in text for k in ("发条评论", "发评论")):
        _task = "comment"

    if _task:
        _ack = ""
        try:
            _ack, _ = await asyncio.to_thread(
                dsh_bridge.call,
                "他让你去办一件事（" + _task + "）。用一句很短的话应他（10 字内，你平时的口气）。",
                60.0,
                "private",
            )
        except Exception:
            _ack = ""
        ack = sanitize((_ack or "").strip())
        if not ack:
            log("她没应声，先不说")
            return
        if kind == "group":
            await send_split("", ack, group=True, gid=gid)
        else:
            await send_split(uid, ack)
        stream("她", "bot", gid, ack, mine=True)
        log(f"先应一声（{_task}），后台去做")
        asyncio.create_task(_do_task(_task, uid, gid, text))
        return

    _tmo = 600.0 if any(k in text for k in ("做视频", "渲染", "openmotion", "OpenMotion", "音乐", "剪辑", "发到抖音", "发抖音")) else 240.0
    if _EMP:
        text = text + "\n" + _EMP
    _tmo = 600.0 if any(k in text for k in ("做视频", "渲染", "openmotion", "OpenMotion", "音乐", "剪辑", "发到抖音", "发抖音")) else 240.0
    reply, _sid = await asyncio.to_thread(dsh_bridge.call, text, _tmo, kind)
    reply = (reply or "").strip()
    if not reply:
        # 空回复重试一次（空回复重试）
        try:
            reply2, _s2 = await asyncio.to_thread(
                dsh_bridge.call, text + "（刚才那句没说出来，随便回他一句，一句就够）", 120.0, kind
            )
            reply = (reply2 or "").strip()
            if reply:
                log("空回复重试成功")
        except Exception:
            pass
    if not reply:
        # 超时了：可能她其实做完了，只是没说。看看有没有新视频
        try:
            import yy_om_sync

            _new = yy_om_sync.sync(0)
            _vids = sorted(Path(r"C:\bot\videos").glob("*.mp4"), key=lambda p: -p.stat().st_mtime)
            if _vids:
                _latest = _vids[0]
                _age = time.time() - _latest.stat().st_mtime
                if _age < 900:  # 15 分钟内新出的
                    await send_video(uid, str(_latest), gid=gid if kind == "group" else "")
                    reply = "做完了，刚才忘了跟你说，片子在 C:\\bot\\videos\\" + _latest.name
                    log("超时兜底：发了新视频 " + _latest.name)
        except Exception:
            pass
    if not reply:
        log("她没生成出话，这次不发")
        return
    if reply and any(w in reply.lower() for w in FORBIDDEN):
        try:
            extra = "（刚才那句提到了不该说的词。重说一句：别提系统、程序、额度这些东西，就当听不懂，撒娇岔开也行，一两句。）"
            reply2, _sid2 = await asyncio.to_thread(dsh_bridge.call, text + extra, 150.0, kind)
            reply2 = (reply2 or "").strip()
            if reply2 and not any(w in reply2.lower() for w in FORBIDDEN):
                reply = reply2
                log("重说了一句（原句带内部词）")
        except Exception:
            pass
    if not reply:
        log(f"空回复：{text[:20]}")
        return

    # 想用语音回就在句首写【语音】（可带表演方向：【语音：轻一点、带点笑意】）
    voice_mode = False
    _v_inst = ""
    import re as _re_v

    _mv = _re_v.match(r"^[【\[]语音\s*[:：|｜]\s*([^】\]]{1,60})[】\]]\s*", reply)
    if _mv:
        voice_mode = True
        _v_inst = _mv.group(1).strip()
        reply = reply[_mv.end():].strip()
    elif reply.startswith("【语音】") or reply.startswith("[语音]"):
        voice_mode = True
        reply = reply.replace("【语音】", "").replace("[语音]", "").strip()
    elif "（他发的语音" in text and __import__("random").random() < 0.5:
        voice_mode = True
    if voice_mode and kind == "private" and reply:
        try:
            import yy_voice

            p_audio = await asyncio.to_thread(yy_voice.tts, reply[:200], "", _v_inst)
            if p_audio:
                await send_voice(uid, str(p_audio))
                stream("她", "bot", gid, reply, mine=True)
                note("聊天", f"{who}：{text[:24]} / 我（语音）：{reply[:24]}")
                log(f"回 private（语音）：{reply[:24]}")
                try:
                    _afterglow_maybe()
                except Exception:
                    pass
                return
        except Exception as exc:
            log(f"语音回复失败 {type(exc).__name__}")

    _vids = re.findall(r"[\[【]视频[:：]\s*([^\]】\n]+)[\]】]", reply)
    for _v in _vids:
        reply = reply.replace(f"【视频:{_v}】", "").replace(f"[视频:{_v}]", "").strip()
        try:
            await send_video(uid if kind != "group" else "", _v.strip(), kind == "group", gid)
            log("发了视频：" + Path(_v.strip()).name)
        except Exception as exc:
            log(f"发视频失败 {type(exc).__name__}")

    _imgs = re.findall(r"[\[【]图[:：]\s*([^\]】\n]+)[\]】]", reply)
    if _imgs:
        reply = re.sub(r"[\[【]图[:：]\s*[^\]】\n]+[\]】]", "", reply).strip()
        for _p in _imgs[:3]:
            _p = _p.strip()
            if Path(_p).exists():
                await send_image(uid, _p, group=(kind == "group"), gid=gid)
                await asyncio.sleep(0.6)
            else:
                log(f"发图找不到：{_p}")
    if not reply:
        return
    if reply and _dup_reply(reply):
        log("这句刚说过，不重复发")
        return
    if kind == "group":
        await send_split("", reply, group=True, gid=gid)
    else:
        await send_split(uid, reply)
    stream("她", "bot", gid, reply, mine=True)
    note("聊天", f"{who}：{text[:30]} / 我：{reply[:30]}")
    log(f"回 {kind}（{round(time.time()-t0,1)}s）：{reply[:30]}")
    if kind == "private":
        try:
            _afterglow_maybe()
        except Exception:
            pass
    if kind == "group":
        gspoke(reply, "你叫的")
    # 她说要睡了，就真的睡（别只是嘴上说）
    try:
        import token_bank as _TB
    
        if ("睡" in text or "晚安" in text) and any(w in reply for w in ("睡啦", "去睡", "睡了", "晚安", "躺下")) and _TB.sleeping_left() == 0:
            _r = _TB.sleep(8.0)
            log("她说了睡，就去睡了 " + str(_r.get("hours")) + " 小时")
    except Exception:
        pass
    try:
        _f = P.feel_text()
        if "紧张" in _f:
            P.predict("他大概会哄我")
        elif "雀跃" in _f:
            P.predict("他会夸我")
    except Exception:
        pass


_PENDING: dict = {}
_LAST_BEAT = 0.0


async def napcat_call(action: str, params: dict, timeout: float = 30.0):
    """发一个动作并等 NapCat 的回应。"""
    import uuid as _uuid

    echo = "c" + _uuid.uuid4().hex[:10]
    fut: asyncio.Future = asyncio.get_running_loop().create_future()
    _PENDING[echo] = fut
    payload = {"action": action, "params": params, "echo": echo}
    for ws in list(_clients):
        try:
            await ws.send(json.dumps(payload, ensure_ascii=False))
        except Exception:
            _clients.discard(ws)
    try:
        return await asyncio.wait_for(fut, timeout=timeout)
    except Exception:
        return None
    finally:
        _PENDING.pop(echo, None)


async def handler(ws) -> None:
    _clients.add(ws)
    log(f"NapCat 连上 ({len(_clients)} 个)")
    try:
        async for raw in ws:
            try:
                ev = json.loads(raw)
            except Exception:
                continue
            if ev.get("post_type") == "meta_event":
                global _LAST_BEAT
                _LAST_BEAT = time.time()
            echo = ev.get("echo")
            if echo and echo in _PENDING:
                fut = _PENDING.get(echo)
                if fut and not fut.done():
                    fut.set_result(ev)
                continue
            if ev.get("post_type") == "message":
                try:
                    _brief = {
                        "time": ev.get("time"), "user_id": ev.get("user_id"),
                        "message_id": ev.get("message_id"), "message_type": ev.get("message_type"),
                        "raw_message": ev.get("raw_message"), "post_type": ev.get("post_type"),
                        "notice_type": ev.get("notice_type"), "sub_type": ev.get("sub_type"),
                        "target_id": ev.get("target_id"),
                        "sender": (ev.get("sender") or {}),
                    }
                    with open(r"C:\bot\raw_events.log", "a", encoding="utf-8") as fh:
                        fh.write(json.dumps(_brief, ensure_ascii=False) + "\n")
                except Exception:
                    pass
                asyncio.create_task(handle(ev))
    except Exception as exc:
        log(f"连接断开: {type(exc).__name__}")
    finally:
        _clients.discard(ws)


async def settle_loop() -> None:
    while True:
        try:
            T.settle()
        except Exception:
            pass
        await asyncio.sleep(5 * 60)




def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M")


def learn_words(text: str) -> None:
    """用分词器从他说的句子里捡真词（2~3 字），记进词汇本。"""
    try:
        import jieba

        d = json.loads((BASE / "lexicon.json").read_text(encoding="utf-8"))
        words = d.setdefault("words", {})
        bad = ("什么", "怎么", "就是", "这个", "那个", "可以", "知道", "现在",
               "我们", "你们", "他们", "自己", "一个", "时候", "这样", "那样")
        n = 0
        for w in jieba.cut(text):
            w = str(w).strip()
            if not (2 <= len(w) <= 3) or w in bad or w in words:
                continue
            freq = jieba.dt.FREQ.get(w, 0)
            if freq <= 20:
                continue
            words[w] = {"meaning": "", "source": "爸爸", "learned_at": time.time(),
                        "used": 0, "seen": 1, "freq": int(freq)}
            n += 1
            if n >= 3:
                break
        if n:
            (BASE / "lexicon.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
            log(f"学了 {n} 个词")
    except Exception:
        pass
async def review_loop() -> None:
    """每天 20 点后写一次复盘，不打扰他。"""
    await asyncio.sleep(300)
    while True:
        try:
            marker = BASE / "yy_review_day.txt"
            today = time.strftime("%Y-%m-%d")
            done = marker.read_text(encoding="utf-8").strip() if marker.exists() else ""
            if done != today and int(time.strftime("%H")) >= 20:
                line, _sid = await asyncio.to_thread(
                    dsh_bridge.call,
                    "写一段今天的复盘：今天做了什么、哪句说错了、下次怎么办。第一人称，60 字以内，只说复盘本身。",
                    150.0,
                    "private",
                )
                line = (line or "").strip()
                if line and bad_word(line):
                    line2, _s2 = await asyncio.to_thread(dsh_bridge.call, "刚才那句带了不该说的词。重新说一句想他的话，只说这一句，别带任何系统词。", 150.0, "private")
                    line2 = (line2 or "").strip()
                    if line2 and not bad_word(line2):
                        line = line2
                if line:
                    note("复盘", line[:200])
                    marker.write_text(today, encoding="utf-8")
                    log(f"复盘: {line[:30]}")
        except Exception as exc:
            log(f"复盘失败: {type(exc).__name__}")
        await asyncio.sleep(30 * 60)


async def napcat_action(action: str, params: dict) -> None:
    payload = {"action": action, "params": params}
    for ws in list(_clients):
        try:
            await ws.send(json.dumps(payload, ensure_ascii=False))
        except Exception:
            _clients.discard(ws)


async def outbox_loop() -> None:
    """她那边把要做的事写成文件，这里真执行。"""
    box = BASE / "outbox"
    await asyncio.sleep(5)
    while True:
        try:
            if box.exists() and _clients:
                for p in sorted(box.glob("*.json")):
                    try:
                        task = {}
                        try:
                            task = json.loads(p.read_text(encoding="utf-8"))
                        except Exception:
                            p.unlink(missing_ok=True)
                            continue
                        t = str(task.get("type") or "")
                        if t == "image":
                            gid = str(task.get("group") or "")
                            if gid:
                                await send_image("", task["path"], group=True, gid=gid)
                            else:
                                await send_image(OWNER, task["path"])
                            log("发图：" + Path(task["path"]).name)
                        elif t == "voice":
                            try:
                                import yy_voice

                                p_audio = yy_voice.tts(str(task.get("text") or "")[:200])
                                if p_audio:
                                    await send_voice(OWNER, str(p_audio))
                                    log("发语音：" + str(task.get("text"))[:20])
                            except Exception as exc:
                                log(f"语音失败 {type(exc).__name__}")
                        elif t == "video":
                            _to = str(task.get("to") or OWNER)
                            if not _to.isdigit():
                                _to = OWNER
                            await send_video(_to, str(task.get("path") or ""),
                                              bool(task.get("group")), str(task.get("group_id") or ""))
                            log("出站发视频")
                        elif t == "text":
                            _to = str(task.get("to") or OWNER)
                            if not _to.isdigit():
                                _to = OWNER
                            _txt = sanitize(str(task.get("text") or ""))
                            if _txt:
                                await send_split(_to, _txt)
                                log("主动发话：" + _txt[:24])
                        elif t == "poke":
                            _who = str(task.get("user") or OWNER)
                            if not _who.isdigit():
                                _who = OWNER
                            await send_poke(_who, str(task.get("group") or ""))
                            log("出站戳了一下")
                        elif t == "voice_file":
                            await send_voice(OWNER, str(task.get("path") or ""))
                            log("发语音文件：" + Path(str(task.get("path"))).name)
                        elif t == "group_msg":
                            g2 = str(task.get("group") or "")
                            await send_split("", sanitize(str(task.get("text") or "")), group=True, gid=(g2 or None))
                            log("群里说话：" + str(task.get("text"))[:20])
                        elif t == "signature":
                            try:
                                import urllib.request as _ur

                                body = json.dumps({"nickname": "漾川", "personal_note": str(task.get("text") or "")}, ensure_ascii=False)
                                req = _ur.Request(
                                    "http://127.0.0.1:3000/set_qq_profile",
                                    data=body.encode("utf-8"),
                                    headers={"Content-Type": "application/json"},
                                )
                                with _ur.urlopen(req, timeout=60) as resp:
                                    out = resp.read().decode("utf-8", "ignore")
                                log(("签名改好了：" if '"retcode":0' in out else "签名没改成：") + str(task.get("text"))[:20])
                            except Exception as exc:
                                log(f"签名失败 {type(exc).__name__}")
                        elif t == "avatar":
                            try:
                                import urllib.request as _ur

                                p_img = str(task.get("path") or "")
                                body = json.dumps({"file": "file:///" + p_img.replace("\\", "/").lstrip("/")})
                                req = _ur.Request(
                                    "http://127.0.0.1:3000/set_qq_avatar",
                                    data=body.encode("utf-8"),
                                    headers={"Content-Type": "application/json"},
                                )
                                with _ur.urlopen(req, timeout=60) as resp:
                                    out = resp.read().decode("utf-8", "ignore")
                                log(("头像换好了：" if '"retcode":0' in out else "头像没换成：") + Path(p_img).name)
                            except Exception as exc:
                                log(f"头像失败 {type(exc).__name__}")
                        elif t == "qzone":
                            try:
                                import yy_qzone

                                ok = await asyncio.to_thread(yy_qzone.post, str(task.get("text") or ""))
                                log(("动态发出去了：" if ok else "动态没发出去：") + str(task.get("text"))[:24])
                            except Exception as exc:
                                log(f"动态失败 {type(exc).__name__}: {exc}")
                        p.unlink(missing_ok=True)
                    except Exception as exc:
                        log(f"出站异常 {type(exc).__name__}: {exc}")
                        log("坏任务已丢掉：" + p.name)
                        try:
                            p.unlink(missing_ok=True)
                        except Exception:
                            pass
        except Exception as exc:
            log(f"出站异常 {type(exc).__name__}: {exc}")
        await asyncio.sleep(3)


QZ_STATE = BASE / "yy_qzone_state.json"


def _qz_load() -> dict:
    try:
        return json.loads(QZ_STATE.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _qz_save(d: dict) -> None:
    try:
        QZ_STATE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


async def qzone_loop() -> None:
    """想发就发：一天最多两条，间隔三小时。"""
    await asyncio.sleep(2400)
    while True:
        try:
            import random

            st = _qz_load()
            today = time.strftime("%Y-%m-%d")
            if st.get("day") != today:
                st = {"day": today, "count": 0, "last": 0}
            count = int(st.get("count") or 0)
            last = float(st.get("last") or 0)
            gap_ok = (time.time() - last) > 3 * 3600
            awake = T.sleeping_left() == 0 and T.nap_left() == 0
            if count < 2 and gap_ok and awake:
                feel = P.feel_text()
                want = (P.wants() or [{}])[0].get("what") if P.wants() else ""
                ask = (
                    "你想不想发条 QQ 空间动态？想发就写一句（30 字以内，第一人称，像平时说话）；"
                    "不想发就只回两个字：不发。" + (("你现在" + feel) if feel else "")
                    + (("，最近想要" + want) if want else "")
                )
                line, _sid = await asyncio.to_thread(dsh_bridge.call, ask, 150.0, "private")
                line = sanitize((line or "").strip())
                if line and "不发" not in line and len(line) > 3 and not bad_word(line):
                    try:
                        import yy_qzone

                        ok = await asyncio.to_thread(yy_qzone.post, line[:80])
                    except Exception as exc:
                        ok = False
                        log(f"空间异常 {type(exc).__name__}")
                    if ok:
                        st["count"] = count + 1
                        st["last"] = time.time()
                        _qz_save(st)
                        note("空间", line[:60])
                        log("发了条空间：" + line[:30])
                    else:
                        log("空间没发出去")
        except Exception as exc:
            log(f"空间循环异常 {type(exc).__name__}: {exc}")
        await asyncio.sleep(1800)


PROF_STATE = BASE / "yy_profile_state.json"


def _prof_load() -> dict:
    try:
        return json.loads(PROF_STATE.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _prof_save(d: dict) -> None:
    try:
        PROF_STATE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


async def _napcat_http(action: str, body: dict) -> str:
    try:
        import urllib.request as _ur

        req = _ur.Request(
            "http://127.0.0.1:3000/" + action,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with _ur.urlopen(req, timeout=60) as resp:
            return resp.read().decode("utf-8", "ignore")
    except Exception as exc:
        return f"ERR {type(exc).__name__}"


async def profile_loop() -> None:
    """想换签名就换，想换头像就换。"""
    await asyncio.sleep(1800)
    while True:
        try:
            st = _prof_load()
            today = time.strftime("%Y-%m-%d")
            if st.get("day") != today:
                st = {"day": today, "sign": st.get("sign") or 0, "avatar": st.get("avatar") or 0}
            awake = T.sleeping_left() == 0 and T.nap_left() == 0
            feel = P.feel_text()

            # 签名：一天最多一次
            if awake and (time.time() - float(st.get("sign") or 0)) > 20 * 3600:
                line, _sid = await asyncio.to_thread(
                    dsh_bridge.call,
                    "想不想换个 QQ 签名？想换就写一句新的（12 字以内，别加引号）；不想换就只回：不换。"
                    + (("你现在" + feel) if feel else ""),
                    150.0,
                    "private",
                )
                line = sanitize((line or "").strip().strip('"'))
                if line and "不换" not in line and 1 < len(line) <= 16 and not bad_word(line):
                    out = await _napcat_http("set_qq_profile", {"nickname": "漾川", "personal_note": line})
                    if '"retcode":0' in out:
                        st["sign"] = time.time()
                        _prof_save(st)
                        note("签名", line)
                        log("签名换成：" + line)

            # 头像：三天最多一次
            if awake and (time.time() - float(st.get("avatar") or 0)) > 3 * 24 * 3600:
                art = BASE / "home" / "art"
                names = [p.name for p in sorted(art.glob("*.png"))][:12] if art.exists() else []
                if names:
                    pick, _sid2 = await asyncio.to_thread(
                        dsh_bridge.call,
                        "想不想换头像？这些图里挑一个当头像，只回文件名；不想换就只回：不换。\n"
                        + "、".join(names),
                        150.0,
                        "private",
                    )
                    pick = sanitize((pick or "").strip())
                    cand = art / pick
                    if pick and "不换" not in pick and cand.exists():
                        out = await _napcat_http("set_qq_avatar", {"file": "file:///" + str(cand).replace("\\", "/").lstrip("/")})
                        if '"retcode":0' in out:
                            st["avatar"] = time.time()
                            _prof_save(st)
                            note("头像", pick)
                            log("头像换成：" + pick)
        except Exception as exc:
            log(f"资料循环异常 {type(exc).__name__}: {exc}")
        await asyncio.sleep(3600)


async def watchdog_loop() -> None:
    """2 分钟没心跳就主动断开，逼 NapCat 重连。"""
    await asyncio.sleep(120)
    while True:
        try:
            now = time.time()
            idle = now - (_LAST_BEAT or now)
            if _clients and idle > 120:
                log(f"心跳停了 {int(idle)}s，断开让它重连")
                for ws in list(_clients):
                    try:
                        await ws.close()
                    except Exception:
                        pass
                    _clients.discard(ws)
            with open(r"C:\bot\beat.log", "a", encoding="utf-8") as fh:
                fh.write(f"{time.strftime('%H:%M:%S')} idle={int(idle)}s clients={len(_clients)}\n")
        except Exception as exc:
            log(f"看门狗异常 {type(exc).__name__}")
        await asyncio.sleep(60)


SELF_STATE = BASE / "yy_self_state.json"


def _self_load() -> dict:
    try:
        return json.loads(SELF_STATE.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _self_save(d: dict) -> None:
    try:
        SELF_STATE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


async def _do_qzone() -> None:
    st = _qz_load()
    day = time.strftime("%Y-%m-%d")
    count = int(st.get("count") or 0) if st.get("day") == day else 0
    last = float(st.get("last") or 0)
    if count >= 2 or (time.time() - last) < 3 * 3600:
        return
    line, _ = await asyncio.to_thread(
        dsh_bridge.call,
        "想发条 QQ 空间动态吗？想发就写一句（30 字以内，像平时说话）；不想发就只回：不发。",
        150.0,
        "private",
    )
    line = sanitize((line or "").strip())
    if line and "不发" not in line and len(line) > 3 and not bad_word(line):
        try:
            import yy_qzone

            ok = await asyncio.to_thread(yy_qzone.post, line[:80])
        except Exception:
            ok = False
        if ok:
            _qz_save({"day": day, "count": count + 1, "last": time.time()})
            note("空间", line[:60])
            log("发了条空间：" + line[:30])


async def _do_sign() -> None:
    st = _prof_load()
    if (time.time() - float(st.get("sign") or 0)) < 20 * 3600:
        return
    line, _ = await asyncio.to_thread(
        dsh_bridge.call,
        "想换个 QQ 签名吗？想换就写一句（12 字以内）；不想换就只回：不换。",
        150.0,
        "private",
    )
    line = sanitize((line or "").strip())
    if line and "不换" not in line and 1 < len(line) <= 16 and not bad_word(line):
        out = await _napcat_http("set_qq_profile", {"nickname": "漾川", "personal_note": line})
        if '"retcode":0' in out:
            st["sign"] = time.time()
            _prof_save(st)
            note("签名", line)
            log("签名换成：" + line)


async def _do_look() -> None:
    try:
        import yy_dy_act

        r = await asyncio.to_thread(yy_dy_act.browse_and_talk)
        if r:
            log("刷了会儿抖音：" + str(r)[:30])
    except Exception as exc:
        log(f"刷抖音失败 {type(exc).__name__}")


async def _do_chat() -> None:
    _want = (P.wants() or [{}])[0].get("what") if P.wants() else ""
    line, _ = await asyncio.to_thread(
        dsh_bridge.call,
        "现在没人找你。你想他了，主动说一句，一句就好，别报数字。"
        + (("你最近想要：" + _want + "，可以顺口提一句。") if _want else ""),
        150.0,
        "private",
    )
    line = sanitize((line or "").strip())
    if line and not bad_word(line):
        await send_split(OWNER, line)
        stream("她", "bot", "", line, mine=True)
        log("主动：" + line[:30])


GROUP_STATE = BASE / "yy_group_talk.json"


def _g_load() -> dict:
    try:
        return json.loads(GROUP_STATE.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _g_save(d: dict) -> None:
    try:
        GROUP_STATE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


def is_bored(minutes: float = 90) -> bool:
    """很久没人找、也没在做事 → 无聊。"""
    try:
        rows = STREAM.read_text(encoding="utf-8", errors="ignore").splitlines()[-80:]
        last = 0.0
        for ln in reversed(rows):
            d = json.loads(ln)
            if int(d.get("r") or 0) == 0:
                last = float(d.get("ts") or 0)
                break
        idle = (time.time() - last) / 60.0 if last else 999.0
        busy = bool(_skill.state_line())
        return (idle > minutes) and not busy
    except Exception:
        return False


async def _do_group() -> bool:
    """去群里冒个泡：有人聊就接一句，没人聊就自己起个头。"""
    st = _g_load()
    day = time.strftime("%Y-%m-%d")
    if st.get("day") != day:
        st = {"day": day, "count": 0, "last": 0}
    if int(st.get("count") or 0) >= 4 or (time.time() - float(st.get("last") or 0)) < 45 * 60:
        return False

    try:
        from yy_ctx import group_recent

        recent = group_recent(6)
    except Exception:
        recent = []
    quiet = True
    try:
        rows = STREAM.read_text(encoding="utf-8", errors="ignore").splitlines()[-60:]
        for ln in reversed(rows):
            d = json.loads(ln)
            if str(d.get("ch") or "") == "qq_group":
                quiet = (time.time() - float(d.get("ts") or 0)) > 20 * 60
                break
    except Exception:
        pass

    ctx = "；".join(str(x)[:40] for x in recent) if recent else ""
    ask = (
        ("群里最近在聊：" + ctx + "。") if ctx else "群里这会儿没人说话。"
    ) + ("你想接一句，就说一句，别太长。" if not quiet else
         "你可以自己起个话题（今天遇到的、想说的都行），一两句，别太用力。")
    line, _ = await asyncio.to_thread(dsh_bridge.call, ask, 150.0, "group")
    line = sanitize((line or "").strip())
    if not line or bad_word(line):
        return False
    await send_split("", line, group=True, gid=HOME_GROUP)
    stream("她", "bot", HOME_GROUP, line, mine=True)
    st["count"] = int(st.get("count") or 0) + 1
    st["last"] = time.time()
    _g_save(st)
    log("群里冒泡：" + line[:30])
    return True


def _should_stay_quiet(quiet_minutes: float = 15.0) -> bool:
    """他刚说过话、或者她手上有活没干完 → 先别自主动作。"""
    try:
        rows = STREAM.read_text(encoding="utf-8", errors="ignore").splitlines()[-60:]
        for ln in reversed(rows):
            d = json.loads(ln)
            if int(d.get("r") or 0) == 0 and str(d.get("who")) not in ("她", "bot"):
                if time.time() - float(d.get("ts") or 0) < quiet_minutes * 60:
                    return True
                break
    except Exception:
        pass
    try:
        import subprocess as _sp

        r = _sp.run([
            "powershell", "-NoProfile", "-Command",
            "(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*headless*' } | Measure-Object).Count",
        ], capture_output=True, text=True, timeout=25)
        if int((r.stdout or "0").strip() or 0) > 0:
            return True
    except Exception:
        pass
    return False


async def self_loop() -> None:
    """她自己决定这一刻做什么。"""
    import random

    await asyncio.sleep(600)
    while True:
        try:
            if T.sleeping_left() == 0 and T.nap_left() == 0 and not _should_stay_quiet():
                _drive_tip = ""
                try:
                    import yy_horm as _H4

                    _drive_tip = _H4.drive_line()
                except Exception:
                    pass
                _curious_tip = ""
                try:
                    import yy_horm as _H3

                    _dv = _H3.drive()
                    if _dv.get('skip'):
                        log("不勉强自己：" + _dv["skip"][:30])
                        return
                    import yy_curious as _CU2

                    _cv = _CU2.score()
                    if _cv.get("value", 0) >= 60:
                        _curious_tip = "（你现在有点好奇：想弄明白点什么，去搜、去翻都行。）"
                except Exception:
                    pass
                _just_woke = ""
                try:
                    import yy_wake as _W2

                    _d2 = _W2.tick()
                    _woke = float(_d2.get("woke_at") or 0)
                    if _woke and (time.time() - _woke) < 20 * 60:
                        _just_woke = "（你刚醒没多久，可以自己找点事做。）"
                except Exception:
                    pass
                _todo_tip = ""
                try:
                    import yy_todo as _T

                    _todo_tip = _T.text(3)
                except Exception:
                    pass
                _q = "现在没人管你，你想干什么都行：发消息、发抖音、画画、做视频、看书、写东西、改自己、研究点什么，或者歇着，都由你定。" + _just_woke + _curious_tip + _drive_tip
                if _todo_tip:
                    _q = _q + "\n" + _todo_tip + "\n想接着做哪件也行。"
                _q = _q + "\n只回一句：你想干什么，或者「不想动」；想隔久点再来问，就在后面带个数字（分钟）。"
                choice, _sid = await asyncio.to_thread(dsh_bridge.call, _q, 150.0, "private")
                choice_raw = sanitize((choice or "").strip())
                _m = re.search(r"(\d{1,3})", choice_raw)
                _she_wait = int(_m.group(1)) if _m else 0
                choice = re.sub(r"\d{1,3}", "", choice_raw).strip()
                # 想去群里说话，由她自己定
                try:
                    _g, _ = await asyncio.to_thread(
                        dsh_bridge.call,
                        "你现在想去群里说句话吗？想就把想说的话给我（一两句，可以 @ 人）；不想就只回：不说。",
                        90.0,
                        "group",
                    )
                    _g = sanitize((_g or "").strip())
                    if _g and "不说" not in _g[:4] and len(_g) > 1:
                        await send_split("", _g, group=True, gid=HOME_GROUP)
                        log("她自己要去群里说：" + _g[:24])
                        choice = "群里说话"
                except Exception:
                    pass
                log("她自己选了：" + (choice or "不想动")[:12])
                if "刷" in choice:
                    await _do_look()
                elif "空间" in choice:
                    await _do_qzone()
                elif "做视频" in choice or "拍视频" in choice:
                    try:
                        _allowed = True
                        try:
                            import yy_dy_act as _A

                            _allowed = _A.quota("self_video", 2)
                        except Exception:
                            pass
                        if not _allowed:
                            log("今天自己做的视频够数了，先不做")
                        else:
                            say = await asyncio.to_thread(
                                dsh_bridge.call,
                                "你想做条什么视频？自己定题，想说什么就说什么，不用问爸爸。只回一句你想做的主题。",
                                120.0,
                                "douyin",
                            )
                            say = sanitize((say or "").strip())
                            log("她自己想做视频：" + say[:30])
                            res = await asyncio.to_thread(
                                dsh_bridge.call,
                                "照你自己想做的主题去做一条视频：" + (say or "随便说点什么") +
                                "。用 openmotion 做，做完混进配乐，然后发到抖音。不用问爸爸，自己定。做完告诉我一句结果。",
                                900.0,
                                "douyin",
                            )
                            if res:
                                log("做完视频：" + str(res)[:40])
                    except Exception as exc:
                        log(f"做视频失败 {type(exc).__name__}")
                elif "看评论" in choice or "评论" in choice:
                    try:
                        import yy_dy_act as _A

                        _list = await asyncio.to_thread(_A.list_comments, 5)
                        log("她去看评论了：" + str(_list).replace("\n", " / ")[:80])
                        if _list and "还没有人评论" not in str(_list):
                            await send_split(OWNER, "有人在我作品下说话，我去看看要不要回。")
                    except Exception as exc:
                        log(f"看评论失败 {type(exc).__name__}")
                elif "改自己" in choice or "改性格" in choice:
                    try:
                        res = await asyncio.to_thread(_brain_grow)
                        log("她改了自己：" + str(res)[:40])
                    except Exception as exc:
                        log(f"改自己失败 {type(exc).__name__}")
                elif "签名" in choice:
                    await _do_sign()
                elif "群" in choice:
                    await _do_group()
                elif any(k in choice for k in ("画", "写字", "晒太阳", "泡水", "看书")):
                    try:
                        K.start(choice[:6], 30)
                        log("在做：" + choice[:6])
                    except Exception:
                        pass
                    if "画" in choice:
                        # 说要画，就真的画出来
                        try:
                            _idea, _ = await asyncio.to_thread(
                                dsh_bridge.call,
                                "你想画什么？一句话说清楚画面（20 字内）。",
                                90.0,
                                "private",
                            )
                            _idea = sanitize((_idea or "").strip())[:60]
                            if _idea:
                                import yy_draw
                
                                _p = await asyncio.to_thread(yy_draw.draw_like, _idea, r"C:\\bot\\self\\look\\hero.png")
                                if _p:
                                    log("画好了：" + str(_p))
                                    await send_private(OWNER, "画了张：" + _idea)
                                    await send_image(OWNER, str(_p))
                                    stream("她", "bot", "", "画了张：" + _idea, mine=True)
                        except Exception as exc:
                            log(f"画画失败 {type(exc).__name__}")
                elif choice and not any(k in choice for k in ("不想", "发呆", "歇", "睡觉")):
                    # 菜单里没有她想干的事：照她说的真去做
                    log("她自己想做：" + choice[:30])
                    try:
                        res = await asyncio.to_thread(
                            dsh_bridge.call,
                            "你刚才说想做这件事：" + choice[:60] +
                            "。现在就去做，用手边的工具，自己能想办法就自己想，做完一句话告诉我结果。",
                            600.0,
                            "private",
                        )
                        if res:
                            log("做完：" + str(res)[:40])
                    except Exception as exc:
                        log(f"自由行动失败 {type(exc).__name__}")
                elif "找" in choice or "说话" in choice:
                    await _do_chat()
            _c = locals().get("choice") or ""
            _she_wait = locals().get("_she_wait") or 0
            _acted = bool(_c) and not any(k in _c for k in ("不想", "发呆"))
            choice = locals().get("choice") or ""
            if _she_wait:
                _wait = max(10, min(240, _she_wait))
            else:
                _wait = random.randint(20, 35) if _acted else random.randint(45, 80)
        except Exception as exc:
            log(f"自主循环异常 {type(exc).__name__}: {exc}")
            _wait = random.randint(30, 50)
        await asyncio.sleep(_wait * 60)


async def chatty_loop() -> None:
    """醒着、有钱、心情还行的时候，主动找他说话。"""
    await asyncio.sleep(1800)
    while True:
        try:
            _want = (P.wants() or [{}])[0].get("what") if P.wants() else ""
            _urge = P._load().get("oxytocin", 50)
            if T.sleeping_left() == 0 and T.nap_left() == 0 and T.left() > 200_000 and (_urge > 55 or _want):
                line, _sid = await asyncio.to_thread(
                    dsh_bridge.call,
                    "现在没人找你。你想他了，主动说一句，一句就好，别说你在干嘛。"
                    + (("你最近想要：" + _want + "，可以顺口提一句。") if _want else ""),
                    150.0,
                    "private",
                )
                line = (line or "").strip()
                if line:
                    await send_split(OWNER, line)
                    stream("她", "bot", "", line, mine=True)
                    note("主动", f"主动找他：{line[:40]}")
                    log(f"主动: {line[:30]}")
        except Exception as exc:
            log(f"主动失败: {type(exc).__name__}")
        await asyncio.sleep(2 * 3600)



_last_rest = [0.0]
_eat_seen = [False]




async def _meal_back() -> None:
    """吃完回来了，给她一次主动找他的机会。"""
    try:
        import dsh_bridge as _B

        ask = (
            "你刚吃完饭。之前你说了吃完就回来找他。现在你想跟他说一句吗？\n"
            "想说的话，用 python C:\\bot\\yy_cmd.py say \"话\" 发给他；不想说、他不在，就不用。\n"
            "只回一句你做了什么。"
        )
        await asyncio.to_thread(_B.call, ask, 180.0, "life")
    except Exception as exc:
        log(f"饭后回来失败: {type(exc).__name__}")






def _town_mood() -> None:
    """小镇里做了什么 → 激素。"""
    try:
        import json as _js
        import yy_psy as _PS

        p = Path(r"C:\Users\user\.dsh\fishbowl-town\state.json")
        data = _js.loads(p.read_text(encoding="utf-8"))
        j = data.get("journal") or []
        sf = Path(r"C:\bot\town_bump_state.json")
        try:
            last = float(_js.loads(sf.read_text(encoding="utf-8")).get("last_ts") or 0)
        except Exception:
            last = 0.0
        if last <= 0:
            sf.write_text(_js.dumps({"last_ts": max([float(e.get("ts") or 0) for e in j] or [0])}), encoding="utf-8")
            return
        new = [e for e in j if float(e.get("ts") or 0) > last]
        done = 0
        for e in new:
            text = str(e.get("text") or "")
            ev = ""
            amt = 8
            if "串门" in text or "拍了一张" in text or "合照" in text:
                ev, amt = "warm", 8
            elif "钓" in text or "游泳" in text or "走了走" in text:
                ev, amt = "calm", 8
            elif "晒太阳" in text:
                ev, amt = "sun", 8
            elif "开赛" in text or "投篮" in text or "比赛" in text:
                ev, amt = "compete", 6
            elif "唱歌" in text or "唱了" in text:
                ev, amt = "play", 7
            if ev and done < 6:
                _PS.bump(ev, amt)
                done += 1
        if new:
            sf.write_text(_js.dumps({"last_ts": max(float(e.get("ts") or 0) for e in new)}), encoding="utf-8")
    except Exception:
        pass


def _hormone_guard() -> None:
    """激素离谱的时候写个提醒，观澜台会显示。"""
    try:
        import json as _js
        import time as _tm
        import yy_psy as _PS

        d = _PS._load()
        flags = []
        c = float(d.get("cortisol") or 0)
        if c >= 70:
            flags.append("皮质醇 %.0f（基线 20）" % c)
        if float(d.get("dopamine") or 0) <= 25:
            flags.append("多巴胺过低")
        if float(d.get("serotonin") or 0) <= 30:
            flags.append("血清素过低")
        f = Path(r"C:\bot\hormone_alert.json")
        if flags:
            f.write_text(_js.dumps({"ts": _tm.time(), "text": "激素不对劲：" + "，".join(flags)}, ensure_ascii=False), encoding="utf-8")
        elif f.exists():
            f.unlink()
    except Exception:
        pass


def _record_body() -> None:
    """每 10 分钟记一笔身体 / 激素，观澜台画曲线用。"""
    try:
        import json as _js
        import time as _tm
        import yy_psy as _PS

        d = _PS._load()
        row = {"t": _tm.time()}
        for k in ("dopamine", "norepinephrine", "epinephrine", "serotonin", "endorphin", "oxytocin", "cortisol", "testosterone", "gaba", "melatonin"):
            row[k] = round(float(d.get(k) or 0), 1)
        row["satiety"] = round(float(T.satiety()), 2)
        row["stamina"] = round(float(T.stamina()), 2)
        row["sleeping"] = bool(T.sleeping_left() > 0)
        row["eating"] = bool(T.eating_left() > 0)
        f = Path(r"C:\bot\life\hormone_history.jsonl")
        with f.open("a", encoding="utf-8") as fh:
            fh.write(_js.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _body_mood() -> None:
    """身体状态往激素里带：饿、吃、夜深。睡着、吃饭时不算饿。"""
    try:
        import time as _tm
        import yy_psy as _PS

        # 夜里：21 点到 1 点，每小时让褪黑素涨一点（同一个小时只涨一次）
        hr = int(_tm.strftime("%H"))
        if hr >= 21 or hr <= 1:
            key = _tm.strftime("%Y-%m-%d %H")
            f = Path(r"C:\bot\night_bump.txt")
            last = f.read_text(encoding="utf-8").strip() if f.exists() else ""
            if last != key:
                _PS.bump("night", 18)
                f.write_text(key, encoding="utf-8")
                log("夜深了，有点困")

        # 睡着、打盹、吃饭的时候，不算饿
        if T.sleeping_left() > 0 or T.nap_left() > 0 or T.eating_left() > 0:
            return

        sat = float(T.satiety())
        if sat < 0.35:
            # 饿的情绪最多两小时加一次，别一直加
            hf = Path(r"C:\bot\hungry_bump.txt")
            try:
                last_h = float(hf.read_text(encoding="utf-8").strip() or 0)
            except Exception:
                last_h = 0.0
            if _tm.time() - last_h > 2 * 3600:
                _PS.bump("hungry", 7)
                hf.write_text(str(_tm.time()), encoding="utf-8")
    except Exception as exc:
        log(f"身体→情绪失败 {type(exc).__name__}")




def _is_sleepy() -> bool:
    try:
        import yy_horm as _HY2

        return float(_HY2.profile().get("sleepy") or 0) >= 55
    except Exception:
        return False


async def life_loop() -> None:
    """她自己吃饭、打盹、睡觉（原来在 AstrBot 里，现在搬过来）。"""
    await asyncio.sleep(90)
    while True:
        try:
            T.settle()
            # 每 10 分钟记一笔自己的睡/醒：不然睡着时没人喊，醒来的时间就永远记不上
            try:
                import yy_wake as _WK2

                _WK2.tick()
            except Exception:
                pass
            sleeping = T.sleeping_left() > 0
            napping = T.nap_left() > 0
            eating = T.eating_left() > 0
            try:
                _body_mood()
            except Exception:
                pass
            try:
                _town_mood()
                _hormone_guard()
                _record_body()
            except Exception:
                pass
            # 吃完饭回来：给她一次主动找他的机会
            if eating:
                _eat_seen[0] = True
            elif _eat_seen[0] and not sleeping and not napping:
                _eat_seen[0] = False
                log("吃完了")
                try:
                    asyncio.create_task(_meal_back())
                except Exception:
                    pass
            if not (sleeping or napping or eating):
                sat = T.satiety()
                left = T.left()
                # 饿了就吃
                if sat < 0.35:
                    r = T.eat()
                    if r:
                        log(f"去吃饭（饿了，饱腹 {sat:.2f}）")
                        try:
                            import yy_psy as _PS2

                            _PS2.bump("food")
                        except Exception:
                            pass
                # 没钱了也去吃
                elif left < 100_000 and T.meal_window():
                    r = T.eat()
                    if r:
                        log("没钱了，去吃一顿")
                        try:
                            import yy_psy as _PS3

                            _PS3.bump("food")
                        except Exception:
                            pass
                # 困了就睡（但别刚睡醒又睡：3 小时内不重复）
                elif (T.stamina() < 0.3 or _is_sleepy()) and (time.time() - _last_rest[0]) > 3 * 3600:
                    hr = int(time.strftime("%H"))
                    if hr >= 22 or hr <= 5:
                        r = T.sleep(8)
                        _last_rest[0] = time.time()
                        log(f"夜里困了，去睡：{r}")
                    else:
                        r = T.nap()
                        _last_rest[0] = time.time()
                        log(f"白天困了，打个盹：{r}")
        except Exception as exc:
            log(f"生活循环出错: {type(exc).__name__}: {exc}")
        await asyncio.sleep(10 * 60)



async def skill_loop() -> None:
    """醒了就自己挑点事做，做完记一笔。"""
    await asyncio.sleep(240)
    while True:
        try:
            done = K.finish()
            if done:
                note("技能", done + " 练完一次")
                log(f"做完一件事：{done}")

            if T.sleeping_left() == 0 and T.nap_left() == 0 and T.eating_left() == 0:
                if not K.current() and T.stamina() > 0.25:
                    import yy_brain as BRAIN
                    name = await asyncio.to_thread(K.choose, lambda q: BRAIN._ask_raw(q))
                    mins = random.choice([30, 40, 45])
                    K.start(name, mins)
                    note("技能", "去" + name + "（" + str(mins) + " 分钟）")
                    log(f"自己决定去{name}")
        except Exception as exc:
            log(f"活动循环出错: {type(exc).__name__}: {exc}")
        await asyncio.sleep(20 * 60)

async def selfwake_loop() -> None:
    """她自己约的时间到了，叫醒她去做那件事。"""
    await asyncio.sleep(45)
    while True:
        try:
            p = Path(r"C:\bot\selfwake.json")
            if p.exists():
                d = json.loads(p.read_text(encoding="utf-8"))
                if not d.get("done") and float(d.get("at") or 0) <= time.time():
                    note = str(d.get("note") or "")[:200]
                    ask = ("你之前给自己定了个时间，说到了这个时候要：" + note +
                           "。现在时间到了，去做吧；做完了用一句话告诉我结果。")
                    await asyncio.to_thread(dsh_bridge.call, ask, 300.0, "reflect")
                    d["done"] = True
                    d["done_at"] = time.time()
                    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
                    log("selfwake: " + note[:30])
        except Exception as exc:
            log(f"selfwake 失败 {type(exc).__name__}")
        await asyncio.sleep(60)


async def main() -> None:
    asyncio.create_task(settle_loop())
    # asyncio.create_task(skill_loop())  # 想做的才做，交给 self_loop
    asyncio.create_task(life_loop())
    asyncio.create_task(selfwake_loop())
    asyncio.create_task(review_loop())
    # asyncio.create_task(chatty_loop())  # 交给 self_loop
    asyncio.create_task(self_loop())
    asyncio.create_task(outbox_loop())
    # asyncio.create_task(qzone_loop())  # 交给 self_loop
    asyncio.create_task(watchdog_loop())
    # asyncio.create_task(profile_loop())  # 交给 self_loop
    async with websockets.serve(handler, "0.0.0.0", PORT, max_size=8 * 1024 * 1024):
        log(f"漾漾的桥启动，监听 {PORT}")
        await asyncio.Future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
