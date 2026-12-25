"""QQ ⇄ DSH 桥：把一句话交给 DSH 里的她，拿回她的回复。

用法：
  python dsh_bridge.py "你好"
  python dsh_bridge.py --reset        # 换一个新会话
  python dsh_bridge.py --status
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

DSH = r"C:\deepseek\resources\runtime\cli\bin\dsh.cmd"
PROFILE = "her"
STATE = Path(r"C:\bot\dsh_bridge_state.json")
LOCK = Path(r"C:\bot\dsh_bridge.lock")
CFG = r"C:\Users\user\.astrbot_launcher\instances\3811c59b-3360-47bc-bb3f-3db2f101f09d\core\data\cmd_config.json"


def deepseek_key() -> str:
    try:
        cfg = json.loads(Path(CFG).read_text(encoding="utf-8-sig"))
        for src in cfg.get("provider_sources") or []:
            if "deepseek" in str(src.get("api_base") or ""):
                k = src.get("key")
                if isinstance(k, list):
                    k = k[0] if k else ""
                if k:
                    return str(k).strip()
    except Exception:
        pass
    return os.environ.get("DEEPSEEK_API_KEY", "").strip()


def load_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def save_state(d: dict) -> None:
    try:
        STATE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


def _call_inner(text: str, timeout: float = 60.0, kind: str = "private", _retry: bool = False) -> tuple[str, str]:
    """返回 (回复文本, 会话id)。失败时回复文本为空。"""
    st = load_state()
    sid = st.get(kind) or (st.get("session_id") if kind == "private" else "") or ""

    # 背景：状态、最近的事、镇上、说话规则
    try:
        import yy_ctx

        _last_full = float(st.get("last_full") or 0)
        _need_full = (not sid) or (time.time() - _last_full > 1800)
        if _need_full:
            text = yy_ctx.build_group(text) if kind == "group" else yy_ctx.build(text, kind)
            st["last_full"] = time.time()
            save_state(st)
        else:
            text = yy_ctx.brief(text, kind)
    except Exception:
        pass

    # DSH headless 会把多行任务截在第一行，压成一行
    text = text.replace("\r", "").replace("\n", " / ")
    try:
        Path(r"C:\bot\last_prompt.txt").write_text(text, encoding="utf-8")
    except Exception:
        pass
    _cwd = Path(r"C:\Users\user\chat4")
    try:
        _cwd.mkdir(parents=True, exist_ok=True)
    except Exception:
        _cwd = Path(r"C:\Users\user\chat")
    cmd = [DSH, "--profile", PROFILE, "headless", "--json"]
    if sid:
        cmd += ["--session-id", sid]
    # 任务文本直接作为参数传（"-" 走 stdin 会被 CLI 拒绝）
    _safe_arg = str(text)
    for _a, _b in (("&", "＆"), ("|", "｜"), ("<", "＜"), (">", "＞"), ("^", "＾")):
        _safe_arg = _safe_arg.replace(_a, _b)
    cmd += [_safe_arg]

    env = dict(os.environ)
    env["ELECTRON_RUN_AS_NODE"] = ""
    key = deepseek_key()
    if key:
        env["DEEPSEEK_API_KEY"] = key
    env["PYTHONIOENCODING"] = "utf-8"
    # 让她 shell 里的 python/pip 指向真的解释器（不是微软商店的转发壳）
    env["PATH"] = r"C:\bot\bin;" + (env.get("PATH") or "")
    env["DSH_PERMISSION_MODE"] = "danger-full-access"
    env["WCU_TOOL_MODE"] = "lite"  # 只挂常用电脑操控工具，省上下文
    if os.environ.get("DSH_DEBUG"):
        env["DSH_DEBUG"] = "1"

    # 用文件接输出：走管道时，她那边起子进程会 0xC0000142
    import tempfile

    out_path = Path(tempfile.gettempdir()) / "dsh_bridge_out.txt"
    err_path = Path(tempfile.gettempdir()) / "dsh_bridge_err.txt"
    try:
        with out_path.open("wb") as fo, err_path.open("wb") as fe:
            subprocess.run(
                cmd,
                stdout=fo,
                stderr=fe,
                timeout=timeout,
                env=env,
                cwd=str(_cwd),
            )
    except subprocess.TimeoutExpired:
        return "", sid
    except Exception:
        return "", sid

    try:
        out = out_path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        out = ""
    _corrupt = False
    for _ln in out.splitlines():
        _ln = _ln.strip()
        if not _ln.startswith("{"):
            continue
        try:
            _ev = json.loads(_ln)
        except Exception:
            continue
        # 只认顶层的 error 事件，别把工具结果里碰巧读到的字当成报错
        if _ev.get("type") == "error":
            _txt = json.dumps(_ev, ensure_ascii=False).lower()
            if "active write " "handle" in _txt or "cor " "rupt" in _txt:
                _corrupt = True
                break
    if _corrupt:
        if _retry:
            return "", sid
        # 会话坏了：清掉这个 kind 的 session，换新的再来一次
        try:
            _st = {}
            _sp = Path(r"C:\bot\dsh_bridge_state.json")
            if _sp.exists():
                _st = json.loads(_sp.read_text(encoding="utf-8")) or {}
            _st.pop(kind, None)
            _st.pop("session_id", None)
            _st.pop("turns_" + kind, None)
            _st["last_full"] = 0
            _sp.write_text(json.dumps(_st, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
        log_line = "会话坏了，已重置：" + kind
        try:
            with open(r"C:\bot\yy.log", "a", encoding="utf-8") as fh:
                fh.write("[" + time.strftime("%m-%d %H:%M:%S") + "] " + log_line + "\n")
        except Exception:
            pass
        return call(text.split(" ——")[0] if " ——" in text else text, timeout, kind, True)

    # 记一条用量（给成本统计用）
    try:
        _u = {}
        for _line in out.splitlines():
            _line = _line.strip()
            if '"usage"' in _line:
                try:
                    _u = (json.loads(_line).get("usage") or {})
                except Exception:
                    pass
        if _u:
            with open(r"C:\bot\usage_msg.jsonl", "a", encoding="utf-8") as _fh:
                _fh.write(json.dumps({"ts": time.time(), "kind": kind,
                                      "in": _u.get("inputTokens"), "cache": _u.get("cacheReadTokens"),
                                      "out": _u.get("outputTokens"), "total": _u.get("totalTokens")},
                                     ensure_ascii=False) + "\n")
    except Exception:
        pass

    final_text = ""
    new_sid = sid
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except Exception:
            continue
        if ev.get("type") == "session" and ev.get("sessionId"):
            new_sid = ev["sessionId"]
        elif ev.get("type") == "final":
            final_text = str(ev.get("text") or "").strip()

    if new_sid and new_sid != sid:
        st[kind] = new_sid
        if kind == "private":
            st["session_id"] = new_sid
        st["created"] = time.time()
        save_state(st)
    if final_text:
        st["last_ok"] = time.time()
        _n = int(st.get('turns_' + kind) or 0) + 1
        st['turns_' + kind] = _n
        if _n >= 40:
            st.pop(kind, None)
            st.pop('turns_' + kind, None)
            st.pop('last_full', None)
            try:
                with open(r'C:\bot\yy.log', 'a', encoding='utf-8') as _fh:
                    import time as _t3
                    _fh.write('[' + _t3.strftime('%m-%d %H:%M:%S') + '] 会话轮换（' + kind + ' 到 40 轮）\n')
            except Exception:
                pass
        st["last_len"] = len(final_text)
        save_state(st)
    return final_text, new_sid


_LOCK_TLS = threading.local()


def _lock_owner_alive() -> bool:
    """锁是不是还有人握着：认 pid，活着就不抢；老格式（纯时间戳）只按时间算。"""
    try:
        info = json.loads(LOCK.read_text(encoding="utf-8", errors="ignore").strip())
        pid = int(info.get("pid") or 0)
    except Exception:
        try:
            return (time.time() - LOCK.stat().st_mtime) < 1200
        except Exception:
            return True
    if not pid:
        return True
    if sys.platform.startswith("win"):
        try:
            import ctypes

            k32 = ctypes.windll.kernel32
            k32.OpenProcess.restype = ctypes.c_void_p
            k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_uint32]
            h = k32.OpenProcess(0x1000, False, pid)
            if h:
                k32.CloseHandle(ctypes.c_void_p(h))
                return True
            return k32.GetLastError() == 5  # 没权限看，就当还活着
        except Exception:
            return True
    try:
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def _acquire_own_lock(wait: float):
    """排队锁：一次只让一个 call 进 dsh，免得撞出 active write handle。"""
    deadline = time.time() + wait
    token = json.dumps({"pid": os.getpid(), "ts": time.time()})
    while True:
        try:
            fd = os.open(str(LOCK), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, token.encode())
            finally:
                os.close(fd)
            return token
        except FileExistsError:
            if not _lock_owner_alive():
                try:
                    LOCK.unlink()
                except Exception:
                    pass
                continue
            if time.time() >= deadline:
                return None
            time.sleep(0.3)


def _release_own_lock(token: str) -> None:
    try:
        # 只删自己的锁，别把后来人的锁给删了
        if LOCK.read_text(encoding="utf-8", errors="ignore").strip() == token:
            LOCK.unlink()
    except Exception:
        pass


def call(text: str, timeout: float = 60.0, kind: str = "private", _retry: bool = False) -> tuple[str, str]:
    # _retry 是外层 call 里的重试，已经握着锁，不能再等自己
    if getattr(_LOCK_TLS, "held", False):
        return _call_inner(text, timeout, kind, _retry)
    token = _acquire_own_lock(timeout + 120)
    if not token:
        return "", ""
    _LOCK_TLS.held = True
    try:
        return _call_inner(text, timeout, kind, _retry)
    finally:
        _LOCK_TLS.held = False
        _release_own_lock(token)


def main() -> None:
    args = sys.argv[1:]
    if not args:
        print("用法: dsh_bridge.py '要问的话'")
        return
    if args[0] == "--reset":
        st = load_state()
        st.pop("session_id", None)
        save_state(st)
        print("会话已重置")
        return
    if args[0] == "--status":
        print(json.dumps(load_state(), ensure_ascii=False))
        return

    text = args[0]
    kind = sys.argv[2] if len(sys.argv) > 2 else "private"
    reply, sid = call(text, kind=kind)

    if reply:
        print(reply)
    else:
        print("", end="")


if __name__ == "__main__":
    main()
