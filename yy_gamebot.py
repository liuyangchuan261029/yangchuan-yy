"""QQ 私聊里的棋局：他一步、她一步。"""

from __future__ import annotations

import asyncio
import random
import re
import time

import yy_game as G

MOVE_RE = re.compile(r"[A-Oa-o]\s*\d{1,2}|[a-i]\d\s*[-→]\s*[a-i]\d\s*\d?|[a-i]\d[a-i]\d")


def _find_move(text: str, kind: str):
    if kind == "gomoku":
        m = re.search(r"[A-Oa-o]\s*\d{1,2}", text or "")
        return m.group(0).replace(" ", "").upper() if m else ""
    m = re.search(r"[a-i]\s*\d\s*[-→>]+\s*[a-i]\s*\d", text or "")
    if not m:
        m = re.search(r"[a-i]\d[a-i]\d", text or "")
    return m.group(0).replace(" ", "").lower() if m else ""


from pathlib import Path

HIST_DIR = Path(r"C:\bot\games")
HIST_DIR.mkdir(parents=True, exist_ok=True)


def _record_move(g: dict, side: str, move: str) -> None:
    g.setdefault("hist", []).append([side, move])


def _save_record(g: dict, result: str) -> str:
    import json
    import time as _t

    rec = {"at": _t.strftime("%Y-%m-%d %H:%M:%S"), "type": g["type"], "result": result,
           "owner_side": g.get("owner_side", ""), "bot_side": g.get("bot_side", ""),
           "hist": g.get("hist", [])}
    p = HIST_DIR / ("%s-%s.json" % (_t.strftime("%m%d_%H%M"), g["type"]))
    p.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    return str(p)


def _hist_text(g: dict) -> str:
    rows = []
    for i, (side, mv) in enumerate(g.get("hist", []), 1):
        rows.append(f"{i}. {G._side_name(side, g)} {mv}")
    return "\n".join(rows) or "（没记到棋谱）"


async def _review(g: dict, result: str, send_text) -> None:
    """下完让她自己想一句，存进'我学到的'。"""
    try:
        import asyncio as _a
        import dsh_bridge

        nm = G._side_name(g["bot_side"], g)
        prompt = (
            f"刚下完一局{'五子棋' if g['type'] == 'gomoku' else '象棋'}，"
            f"你是{nm}，结果是{result}。\n棋谱：\n{_hist_text(g)}\n\n"
            "你自己想一句这局学到的东西（下次怎么下得更好），用 "
            "python C:\\bot\\yy_cmd.py learn add \"...\" 记下来，再把它补进技能：python C:\\bot\\yy_cmd.py skill add 下棋心得 \"...\"。只回一句你记了什么。"
        )
        r = await _a.to_thread(dsh_bridge.call, prompt, 120.0, "reflect")
        log = (r[0] if isinstance(r, tuple) else r) or ""
        await send_text("这局记下来了：" + str(log)[:60])
    except Exception:
        pass


async def _finish(g: dict, winner_side: str, send_text, send_img) -> None:
    """收局：存棋谱、发结果、让她复盘。"""
    g["active"] = False
    g["turn"] = ""
    result = "win" if winner_side == (g.get("bot_side") or "") else "lose"
    _save_record(g, result)
    G.save(g)
    await send_img(str(G.render(g)))
    if result == "win":
        await send_text("漾漾下到这儿——回了。你再来一局？")
    else:
        await send_text("这步把你赢了？不——是漾漾输了。你最厉害。")
    try:
        import asyncio as _a

        _a.create_task(_review(g, "漾漾赢了" if result == "win" else "漾漾输了", send_text))
    except Exception:
        pass


async def _ask_her(g, side: str) -> str:
    import dsh_bridge

    nm = G._side_name(side, g)
    if g["type"] == "gomoku":
        board = G.gomoku_text(g)
        tip = "坐标用 A1 这种：列 A-O（左到右），行 1-15（上到下）。"
    else:
        board = G.chess_text(g)
        tip = "坐标用 a1-a3 这种：列 a-i（左到右），行 1-10（下到上，红方在下面）。"
    legal = G.legal_sample(g, side, 20)
    lessons = ""
    try:
        import json as _j

        lf = Path(r"C:\bot\self\learned.jsonl")
        if lf.exists():
            rows = [_j.loads(x) for x in lf.read_text(encoding="utf-8", errors="ignore").splitlines() if x.strip()]
            hit = [str(r.get("text")) for r in rows
                   if any(k in str(r.get("text")) for k in ("棋", "五子", "象", "活三", "冲四", "车", "马"))]
            if hit:
                lessons = "你最近下棋学到的：\n" + "\n".join("- " + h for h in hit[-4:]) + "\n\n"
    except Exception:
        pass
    prompt = (
        f"你在跟爸爸下{'五子棋' if g['type'] == 'gomoku' else '象棋'}，你是{nm}。\n"
        + lessons
        + f"现在轮到你了，棋盘如下：\n{board}\n\n"
        + f"{tip}\n"
        + ("可走的例子：" + "、".join(legal) + "\n" if legal else "")
        + "只能回一步棋，不要解释。比如：" + ("H8" if g["type"] == "gomoku" else "a1-a3")
    )
    try:
        r = await asyncio.to_thread(dsh_bridge.call, prompt, 90.0, "game")
        reply = r[0] if isinstance(r, tuple) else r
    except Exception:
        reply = ""
    return _find_move(str(reply or ""), g["type"])


def _fallback(g, side: str) -> str:
    if g["type"] == "gomoku":
        empty = [(r, c) for r in range(G.GOMOKU_N) for c in range(G.GOMOKU_N) if g["board"][r][c] == "."]
        if not empty:
            return ""
        r, c = random.choice(empty)
        return f"{G.G_COLS[c]}{r + 1}"
    legal = G.legal_sample(g, side, 200)
    return random.choice(legal) if legal else ""


def _turn_of(g: dict, who: str) -> str:
    return g.get("owner_side" if who == "owner" else "bot_side", "")


def new_game(kind: str) -> dict:
    g = G.new_gomoku() if kind == "gomoku" else G.new_chess()
    g["created"] = time.time()
    return g


async def handle(uid: str, text: str, send_text, send_img) -> bool:
    t = (text or "").strip()
    low = t.lower()
    g = G.load()

    # 开局
    if t in ("五子棋", "下五子棋") or low in ("gomoku",):
        g = new_game("gomoku")
        g["active"] = False
        g["owner_side"] = ""
        g["bot_side"] = ""
        G.save(g)
        await send_text("五子棋，15 路，黑子先走。你要黑子还是白子？回我「黑」或「白」。")
        return True
    if t in ("象棋", "下象棋") or low in ("chess", "xiangqi"):
        g = new_game("chess")
        g["active"] = False
        g["owner_side"] = ""
        g["bot_side"] = ""
        G.save(g)
        await send_text("象棋，红方先走。你要红方还是黑方？回我「红」或「黑」。")
        return True

    if not g:
        return False

    # 选边
    if not g.get("active") and not g.get("owner_side"):
        if g["type"] == "gomoku" and t in ("黑", "白"):
            me = "B" if t == "黑" else "W"
        elif g["type"] == "chess" and t in ("红", "黑"):
            me = "R" if t == "红" else "B"
        else:
            return False
        g["owner_side"] = me
        g["bot_side"] = "W" if me == "B" else "B" if g["type"] == "gomoku" else ("B" if me == "R" else "R")
        g["turn"] = "B" if g["type"] == "gomoku" else "R"
        g["active"] = True
        G.save(g)
        img = G.render(g)
        await send_img(str(img))
        first = "黑子" if g["type"] == "gomoku" else "红方"
        if g["turn"] == g["bot_side"]:
            await send_text(
                f"好，你是{G._side_name(me, g)}，漾漾是{G._side_name(g['bot_side'], g)}。"
                f"{first}先走，漾漾先落子。"
            )
            await _bot_turn(g, send_text, send_img)
        else:
            await send_text(
                f"好，你是{G._side_name(me, g)}，漾漾是{G._side_name(g['bot_side'], g)}。"
                f"{first}先走，该你了。"
            )
        return True

    if t in ("结束棋局", "不下了", "退出棋局", "结束"):
        g["active"] = False
        G.save(g)
        await send_text("好，棋局收了。")
        return True
    if t in ("认输", "投降"):
        g["active"] = False
        G.save(g)
        await send_text("这局漾漾赢了？那漾漾记着啦。")
        return True
    if t == "棋盘":
        await send_img(str(G.render(g)))
        return True
    if not g.get("active"):
        return False

    # 他走
    if g["turn"] != g["owner_side"]:
        # 可能是重复消息
        if _find_move(t, g["type"]):
            await send_text("等漾漾走完，还没到你的回合。")
            return True
        return False

    mv = _find_move(t, g["type"]) or (t if re.fullmatch(r"[a-zA-Z]\d{1,2}(-[a-zA-Z]\d{1,2})?", t) else "")
    if not mv:
        return False
    ok, msg = G.apply(g, mv, g["turn"])
    if ok:
        _record_move(g, g["turn"], mv)
    if not ok:
        await send_text("这步不行：" + msg)
        return True
    if msg == "win":
        await _finish(g, g["turn"], send_text, send_img)
        return True

    G.save(g)
    await _bot_turn(g, send_text, send_img)
    return True


async def _bot_turn(g: dict, send_text, send_img) -> None:
    """轮到她走。"""
    her_side = g["bot_side"]
    her_move = await _ask_her(g, her_side)
    ok2 = False
    if her_move:
        ok2, m2 = G.apply(g, her_move, her_side)
        if ok2:
            _record_move(g, her_side, her_move)
    if not ok2:
        her_move = _fallback(g, her_side)
        if her_move:
            ok2, m2 = G.apply(g, her_move, her_side)
    if not her_move or not ok2:
        await send_text("漾漾想不出来了，你先歇着，这局先停一下。")
        return
    if m2 == "win":
        await _finish(g, her_side, send_text, send_img)
        return
    G.save(g)
    await send_img(str(G.render(g)))
    await send_text("漾漾走：" + her_move)
