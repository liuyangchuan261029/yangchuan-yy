"""给漾漾补"大脑"：把每天的聊天压缩成记忆，写回 brain.db。

- 白天：什么都不做（聊天已经记在 stream.jsonl）
- 每天 03:00：把前一天/当天没处理过的聊天交给 DSH 提炼 3~5 条事实 + 1 条摘要
- 写进 memories 表（kind=fact / episode），并同步 FTS 索引
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
import time
from pathlib import Path

BASE = Path(r"C:\bot")
BRAIN = Path(
    r"C:\Users\user\.astrbot_launcher\instances"
    r"\3811c59b-3360-47bc-bb3f-3db2f101f09d\core\data\plugin_data"
    r"\astrbot_plugin_memory_brain\brain.db"
)
STREAM = BASE / "stream.jsonl"
MARK = BASE / "yy_brain_mark.json"
sys.path.insert(0, str(BASE))


def _mark() -> float:
    try:
        return float(json.loads(MARK.read_text(encoding="utf-8")).get("ts") or 0)
    except Exception:
        return 0.0


def _set_mark(ts: float) -> None:
    try:
        MARK.write_text(json.dumps({"ts": ts}, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _dialogue(since: float, limit: int = 120) -> str:
    rows = []
    try:
        for ln in STREAM.read_text(encoding="utf-8", errors="ignore").splitlines()[-600:]:
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if float(d.get("ts") or 0) <= since:
                continue
            who = "她" if d.get("uid") == "bot" else "他"
            t = re.sub(r"\[MSG_ID:[^\]]*\]", "", str(d.get("t") or ""))
            if t:
                rows.append(f"{who}：{t[:60]}")
    except Exception:
        pass
    return "\n".join(rows[-limit:])


def _insert(kind: str, text: str, importance: float) -> bool:
    try:
        con = sqlite3.connect(BRAIN, timeout=10)
        try:
            # 遗忘防复学：类似的内容已经归档/判过时/被取代，就别再捡回来
            try:
                from difflib import SequenceMatcher as _SM

                for (_ot,) in con.execute("select text from memories where status in ('archived','superseded','disputed')").fetchall():
                    if _SM(None, str(_ot)[:80], text[:80]).ratio() > 0.9:
                        return False
            except Exception:
                pass
            cur = con.execute(
                "insert into memories (kind, text, importance, valence, arousal, created_at,"
                " last_access, access_count, status, source, meta, visibility, archived_at)"
                " values (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (kind, text[:400], importance, 0.0, 0.0, time.time(), 0.0, 0,
                 "active", "yy_brain", "{}", "public", 0.0),
            )
            mid = cur.lastrowid
            try:
                con.execute("insert into memories_fts (rowid, text) values (?, ?)", (mid, text[:400]))
            except Exception:
                pass
            con.commit()
            return True
        finally:
            con.close()
    except Exception:
        return False


def _ask_raw(prompt: str, timeout: float = 180.0) -> str:
    """直接问 DSH，不带聊天背景（批量任务用）。"""
    import os
    import subprocess

    import dsh_bridge as B

    env = dict(os.environ)
    env["ELECTRON_RUN_AS_NODE"] = ""
    key = B.deepseek_key()
    if key:
        env["DEEPSEEK_API_KEY"] = key
    env["DSH_PERMISSION_MODE"] = "danger-full-access"
    env["PYTHONIOENCODING"] = "utf-8"
    prompt = prompt.replace("\r", " ").replace("\n", " / ").strip()
    try:
        p = subprocess.run(
            [B.DSH, "--profile", B.PROFILE, "headless", "--json", prompt],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            env=env,
            cwd=r"C:\Users\user\Documents",
        )
    except Exception:
        return ""
    out = (p.stdout or b"").decode("utf-8", "ignore")
    final = ""
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except Exception:
            continue
        if ev.get("type") == "final":
            final = str(ev.get("text") or "")
    return final.strip()


def consolidate() -> int:
    """把新聊天分段写进记忆（不依赖模型输出格式），再补一句概括。"""
    since = _mark()
    dialogue = _dialogue(since, limit=200)
    if len(dialogue) < 30:
        return 0

    # 1) 原样分段存（稳，不丢）
    n = 0
    chunks = [dialogue[i:i + 600] for i in range(0, len(dialogue), 600)][-6:]
    for c in chunks:
        if _insert("episode", c, 0.4):
            n += 1

    # 2) 让她用一句话概括这段（失败也无所谓）
    try:
        line = _ask_raw("用一句话（30 字内）概括下面这段聊天，只输出这句话：\n\n" + dialogue[-1200:], 150.0)
        line = (line or "").strip().strip('"')
        if 4 <= len(line) <= 80 and _insert("fact", line, 0.6):
            n += 1
    except Exception:
        pass

    # 3) 记进度
    last_ts = time.time()
    try:
        lines = STREAM.read_text(encoding="utf-8", errors="ignore").splitlines()[-1:]
        if lines:
            last_ts = float(json.loads(lines[0]).get("ts") or last_ts)
    except Exception:
        pass
    _set_mark(last_ts)
    return n


def _recent(days: float = 3, limit: int = 80) -> str:
    since = time.time() - days * 86400
    rows = []
    try:
        for ln in STREAM.read_text(encoding="utf-8", errors="ignore").splitlines()[-400:]:
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if float(d.get("ts") or 0) < since:
                continue
            who = "她" if d.get("uid") == "bot" else "他"
            t = re.sub(r"\[MSG_ID:[^\]]*\]", "", str(d.get("t") or ""))
            if t:
                rows.append(f"{who}：{t[:50]}")
    except Exception:
        pass
    return "\n".join(rows[-limit:])


def make_profile() -> int:
    """给他和她各写一段人物档案。"""
    text = _recent(7, 120)
    if len(text) < 60:
        return 0
    n = 0
    for who in ("他（主人，我爸爸）", "我（漾川，小名漾漾）"):
        q = (
            "根据下面这些聊天，写一段关于" + who + "的档案：长期的性格、习惯、喜好、跟对方的关系。"
            "不要写临时状态（今天累、近来蔫蔫的、肚子饿、刚才吃了什么、现在几点这类一律不写）；"
            "120 字以内，第三人称陈述，不要评价，只输出档案本身。\n\n" + text[-2000:]
        )
        line = _ask_raw(q, 180.0)
        line = (line or "").strip()
        if 10 <= len(line) <= 400 and _insert("profile", line, 0.75):
            n += 1
    try:
        con = sqlite3.connect(BRAIN, timeout=10)
        ids = [r[0] for r in con.execute("select id from memories where kind='profile' and status='active' order by id desc")]
        if len(ids) > 3:
            con.executemany("update memories set status='archived', archived_at=? where id=?", [(time.time(), i) for i in ids[3:]])
            con.commit()
        con.close()
    except Exception:
        pass
    return n


def make_reflection() -> int:
    """写一段这段时间的反思。"""
    text = _recent(3, 100)
    if len(text) < 60:
        return 0
    q = (
        "根据下面的聊天，写一段你（漾川，小名漾漾）自己的反思：哪句话说得不好、"
        "哪里惹爸爸不高兴、下次该怎么做。100 字以内，第一人称，只输出反思本身。\n\n" + text[-2000:]
    )
    line = _ask_raw(q, 180.0)
    line = (line or "").strip()
    if 10 <= len(line) <= 300 and _insert("reflection", line, 0.7):
        return 1
    return 0


def grow_profile() -> str:
    """每晚让她自己改一点设定（先备份）。"""
    src = Path(r"C:\bot\self\self_profile.json")
    if not src.exists():
        return "no-profile"
    bak = Path(r"C:\bot\self\backup")
    bak.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copy2(src, bak / ("self_profile_" + time.strftime("%Y%m%d") + ".json"))
    except Exception:
        pass
    try:
        cur = json.loads(src.read_text(encoding="utf-8"))
    except Exception:
        return "bad-json"

    ask = (
        "这是你现在的设定（JSON）：" + json.dumps(cur, ensure_ascii=False)[:1200]
        + " / 结合你最近的经历，想想有没有哪一条真的变了。"
        "只输出要改的部分，JSON：{\"current\": [\"最近在关注\"], \"speech_add\": [\"新习惯\"], "
        "\"likes_add\": [\"新喜欢的\"], \"dislikes_add\": [\"新不喜欢的\"]}。"
        "没变化就输出 {}。不要输出别的字。"
    )
    raw = _ask_raw(ask, 180.0)
    txt = (raw or "").strip()
    if "{" not in txt:
        return "no-change"
    txt = txt[txt.find("{") : txt.rfind("}") + 1]
    try:
        diff = json.loads(txt)
    except Exception:
        return "parse-fail"

    changed = []
    cur_list = diff.get("current")
    if isinstance(cur_list, list) and cur_list:
        cur["current"] = [str(x)[:40] for x in cur_list][:5]
        changed.append("current")
    for key, dst in (("speech_add", "speech"), ("likes_add", "likes"), ("dislikes_add", "dislikes")):
        for x in (diff.get(key) or [])[:1]:
            s = str(x)[:40]
            if s and s not in cur.get(dst, []):
                cur.setdefault(dst, []).append(s)
                changed.append(dst)
    if not changed:
        return "no-change"
    src.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
    return "grew:" + ",".join(changed)


def _count_all() -> int:
    try:
        con = sqlite3.connect(BRAIN, timeout=10)
        n = con.execute("select count(*) from memories").fetchone()[0]  # 总行数：归档也算，别把正常归档当事故
        con.close()
        return int(n)
    except Exception:
        return -1


def nightly() -> str:
    _before_cnt = _count_all()
    a = consolidate()
    b = make_profile()
    c = make_reflection()
    _gl = Path(r"C:\bot\yy_grow_last.txt")
    _last = 0.0
    try:
        _last = float(_gl.read_text(encoding="utf-8").strip() or 0)
    except Exception:
        _last = 0.0
    if time.time() - _last > 3 * 86400:
        d = grow_profile()
        try:
            _gl.write_text(str(time.time()), encoding="utf-8")
        except Exception:
            pass
    else:
        d = "还没到时候"
    try:
        import yy_self as S

        if S.need_month_summary():
            rows = [r[0] for r in S._db_rows("fact", 40)]
            rows += [r[0] for r in S._db_rows("profile", 6)]
            src = "\n".join(str(x)[:120] for x in rows)
            ask = ("这是你这个月攒下的事（节选）：" + src[:1500] + " / 用第一人称写一段『这一年我变成了谁』，80 字以内，别写成年终总结，只写你觉得自己变了什么。")
            y = (_ask_raw(ask, 180.0) or "").strip()
            if y:
                S.save_month_summary(y)
    except Exception:
        pass
    try:
        import yy_mem

        arc = yy_mem.decay_and_archive()
    except Exception as exc:
        arc = {'ok': False, 'why': type(exc).__name__}
    try:
        import yy_mem2 as _mm2

        _chk = _mm2.checkup()
        try:
            open(r"C:\bot\memory_dream.log", "a", encoding="utf-8").write(time.strftime("%m-%d %H:%M") + " " + str(_chk)[:200] + "\n")
        except Exception:
            pass
    except Exception:
        pass
    try:
        _after_cnt = _count_all()
        with open(r"C:\bot\memory_count_log.jsonl", "a", encoding="utf-8") as _fh:
            _fh.write(json.dumps({"t": time.time(), "before": _before_cnt, "after": _after_cnt}, ensure_ascii=False) + "\n")
        if _before_cnt - _after_cnt > 5:
            Path(r"C:\bot\memory_count_alert.json").write_text(
                json.dumps({"t": time.time(), "before": _before_cnt, "after": _after_cnt}, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return "聊天 " + str(a) + " 条、档案 " + str(b) + " 条、反思 " + str(c) + " 条"


if __name__ == "__main__":
    print(nightly())

# 每天记一次心境（供长期底色用）
try:
    import yy_emo as _emo

    _emo.bank_mood()
except Exception:
    pass
