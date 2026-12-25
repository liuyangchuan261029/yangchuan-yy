"""两个人下棋：五子棋 / 象棋。棋盘画成图片发QQ。"""

from __future__ import annotations

import json
import random
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BOT = Path(r"C:\bot")
STATE = BOT / "game_state.json"
OUT = BOT / "game"
OUT.mkdir(parents=True, exist_ok=True)

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simsun.ttc",
]


def _font(size: int):
    for p in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    return ImageFont.load_default()


# ---------- 五子棋 ----------
GOMOKU_N = 15
G_COLS = "ABCDEFGHIJKLMNO"


def new_gomoku() -> dict:
    return {
        "type": "gomoku",
        "board": [["." for _ in range(GOMOKU_N)] for _ in range(GOMOKU_N)],
        "turn": "B",          # 黑先
        "owner_side": "",
        "last": [],
        "active": False,
        "at": time.time(),
    }


def parse_gomoku(move: str):
    m = str(move or "").strip().upper().replace(" ", "")
    if "-" in m:
        m = m.split("-")[-1]
    if not m or m[0] not in G_COLS:
        return None
    col = G_COLS.index(m[0])
    num = "".join(ch for ch in m[1:] if ch.isdigit())
    if not num:
        return None
    row = int(num) - 1
    if not (0 <= row < GOMOKU_N):
        return None
    return row, col


def _gomoku_win(board, row, col, mark) -> bool:
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        n = 1
        for s in (1, -1):
            r, c = row + dr * s, col + dc * s
            while 0 <= r < GOMOKU_N and 0 <= c < GOMOKU_N and board[r][c] == mark:
                n += 1
                r += dr * s
                c += dc * s
        if n >= 5:
            return True
    return False


def gomoku_move(g: dict, move: str, side: str):
    rc = parse_gomoku(move)
    if not rc:
        return False, "看不懂这个位置（用 A1 这种，列 A-O、行 1-15）"
    row, col = rc
    if g["board"][row][col] != ".":
        return False, "那儿已经有子了"
    g["board"][row][col] = side
    g["last"] = [row, col]
    if _gomoku_win(g["board"], row, col, side):
        g["active"] = False
        return True, "win"
    g["turn"] = "W" if side == "B" else "B"
    return True, ""


# ---------- 象棋 ----------
# 红方在下（rank 1-3），黑方在上（rank 8-10）；board[y][x]，y=0 顶部(黑底线) 到 y=9(红底线)
CHESS_PIECES = {
    "R": {"车": "车", "马": "马", "相": "相", "仕": "仕", "帅": "帅", "炮": "炮", "兵": "兵"},
    "B": {"车": "车", "马": "马", "象": "象", "士": "士", "将": "将", "炮": "炮", "卒": "卒"},
}
C_COLS = "abcdefghi"


def new_chess() -> dict:
    b = [["." for _ in range(9)] for _ in range(10)]
    back = ["车", "马", "象", "士", "将", "士", "象", "马", "车"]
    for x, p in enumerate(back):
        b[0][x] = p
        b[9][x] = p
    b[2][1] = "炮"
    b[2][7] = "炮"
    b[7][1] = "炮"
    b[7][7] = "炮"
    for x in range(0, 9, 2):
        b[3][x] = "卒"
        b[6][x] = "兵"
    # 记录颜色
    owner = {}
    for y in range(10):
        for x in range(9):
            if b[y][x] != ".":
                owner[(x, y)] = "B" if y <= 4 else "R"
    return {"type": "chess", "board": b, "owner": {f"{x},{y}": o for (x, y), o in owner.items()},
            "turn": "R", "owner_side": "", "last": [], "active": False, "at": time.time()}


def parse_chess(move: str):
    m = str(move or "").strip().lower().replace(" ", "").replace("，", ",")
    if "-" in m:
        a, b = m.split("-")[0], m.split("-")[1]
    elif "→" in m or "->" in m:
        a, b = m.split("→")[0] if "→" in m else m.split("->")[0], m.split("→")[-1] if "→" in m else m.split("->")[-1]
    elif len(m) == 4:
        a, b = m[:2], m[2:]
    else:
        return None
    try:
        x1, y1 = C_COLS.index(a[0]), 10 - int(a[1:])
        x2, y2 = C_COLS.index(b[0]), 10 - int(b[1:])
    except Exception:
        return None
    if not (0 <= x1 < 9 and 0 <= y1 < 10 and 0 <= x2 < 9 and 0 <= y2 < 10):
        return None
    return (x1, y1), (x2, y2)


def _chess_color(c: dict, x: int, y: int) -> str:
    return c["owner"].get(f"{x},{y}", "")


def _in_palace(x: int, y: int, side: str) -> bool:
    if not (3 <= x <= 5):
        return False
    return (0 <= y <= 2) if side == "B" else (7 <= y <= 9)


def _chess_pseudo(c: dict, x: int, y: int, dests: list) -> None:
    b = c["board"]
    side = _chess_color(c, x, y)
    p = b[y][x]
    if not side or p == ".":
        return

    def add(nx, ny):
        if not (0 <= nx < 9 and 0 <= ny < 10):
            return False
        t = b[ny][nx]
        if t != "." and _chess_color(c, nx, ny) == side:
            return False
        dests.append((nx, ny))
        return t == "."

    if p in ("车",):
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            while 0 <= nx < 9 and 0 <= ny < 10:
                if not add(nx, ny):
                    break
                nx, ny = nx + dx, ny + dy
    elif p in ("马",):
        for dx, dy in ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)):
            nx, ny = x + dx, y + dy
            # 马腿
            if abs(dx) == 2:
                lx, ly = x + dx // 2, y
            else:
                lx, ly = x, y + dy // 2
            if not (0 <= lx < 9 and 0 <= ly < 10) or b[ly][lx] != ".":
                continue
            if 0 <= nx < 9 and 0 <= ny < 10:
                if b[ny][nx] == "." or _chess_color(c, nx, ny) != side:
                    dests.append((nx, ny))
    elif p in ("象", "相"):
        for dx, dy in ((2, 2), (2, -2), (-2, 2), (-2, -2)):
            nx, ny = x + dx, y + dy
            lx, ly = x + dx // 2, y + dy // 2
            if not (0 <= nx < 9 and 0 <= ny < 10):
                continue
            if p == "象" and ny > 4:
                continue
            if p == "相" and ny < 5:
                continue
            if b[ly][lx] != ".":
                continue
            if b[ny][nx] == "." or _chess_color(c, nx, ny) != side:
                dests.append((nx, ny))
    elif p in ("士", "仕"):
        for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            nx, ny = x + dx, y + dy
            if _in_palace(nx, ny, side) and (b[ny][nx] == "." or _chess_color(c, nx, ny) != side):
                dests.append((nx, ny))
    elif p in ("将", "帅"):
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if _in_palace(nx, ny, side) and (b[ny][nx] == "." or _chess_color(c, nx, ny) != side):
                dests.append((nx, ny))
    elif p == "炮":
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            jumped = False
            while 0 <= nx < 9 and 0 <= ny < 10:
                t = b[ny][nx]
                if not jumped:
                    if t == ".":
                        dests.append((nx, ny))
                    else:
                        jumped = True
                else:
                    if t != ".":
                        if _chess_color(c, nx, ny) != side:
                            dests.append((nx, ny))
                        break
                nx, ny = nx + dx, ny + dy
    elif p == "兵":
        # 红兵向上（y 减小）
        dirs = [(0, -1)]
        if y <= 4:
            dirs += [(1, 0), (-1, 0)]
        for dx, dy in dirs:
            add(x + dx, y + dy)
    elif p == "卒":
        dirs = [(0, 1)]
        if y >= 5:
            dirs += [(1, 0), (-1, 0)]
        for dx, dy in dirs:
            add(x + dx, y + dy)


def _chess_moves(c: dict, side: str) -> list:
    out = []
    b = c["board"]
    for y in range(10):
        for x in range(9):
            if b[y][x] != "." and _chess_color(c, x, y) == side:
                ds = []
                _chess_pseudo(c, x, y, ds)
                for (nx, ny) in ds:
                    out.append(((x, y), (nx, ny)))
    return out


def _apply_move(c: dict, a, d) -> dict:
    b = [row[:] for row in c["board"]]
    owner = dict(c["owner"])
    (x1, y1), (x2, y2) = a, d
    p = b[y1][x1]
    col = owner.get(f"{x1},{y1}", "")
    b[y2][x2] = p
    b[y1][x1] = "."
    owner.pop(f"{x1},{y1}", None)
    owner[f"{x2},{y2}"] = col
    return {"board": b, "owner": owner}


def _king_pos(c: dict, side: str):
    b = c["board"]
    for y in range(10):
        for x in range(9):
            if b[y][x] in ("将", "帅") and _chess_color(c, x, y) == side:
                return x, y
    return None


def _in_check(c: dict, side: str) -> bool:
    k = _king_pos(c, side)
    if not k:
        return True
    x, y = k
    other = "B" if side == "R" else "R"
    for (a, d) in _chess_moves(c, other):
        if d == k:
            return True
    return False


def chess_move(c: dict, move: str, side: str):
    parsed = parse_chess(move)
    if not parsed:
        return False, "看不懂这步（用 a1-a3 这样：列 a-i、行 1-10）"
    a, d = parsed
    (x1, y1), (x2, y2) = a, d
    if _chess_color(c, x1, y1) != side:
        return False, "那格子不是你的子"
    ds = []
    _chess_pseudo(c, x1, y1, ds)
    if d not in ds:
        return False, "这步走不了"
    nxt = _apply_move(c, a, d)
    probe = dict(c, board=nxt["board"], owner=nxt["owner"])
    if _in_check(probe, side):
        return False, "这样走会被将"
    c["board"] = nxt["board"]
    c["owner"] = nxt["owner"]
    c["last"] = [y2, x2]
    # 将帅被吃
    if not _king_pos(c, "B" if side == "R" else "R"):
        c["active"] = False
        return True, "win"
    c["turn"] = "B" if side == "R" else "R"
    if not _chess_moves(c, c["turn"]):
        c["active"] = False
        return True, "win"
    return True, ""


# ---------- 画图 ----------
def render(g: dict) -> Path:
    if g["type"] == "gomoku":
        cell = 40
        pad = 40
        w = cell * (GOMOKU_N - 1) + pad * 2
        img = Image.new("RGB", (w, w), "#e8c78a")
        d = ImageDraw.Draw(img)
        for i in range(GOMOKU_N):
            x = pad + i * cell
            d.line([(x, pad), (x, w - pad)], fill="#7a5a2a", width=2)
            d.line([(pad, x), (w - pad, x)], fill="#7a5a2a", width=2)
        f = _font(14)
        for i, ch in enumerate(G_COLS):
            d.text((pad + i * cell - 5, 8), ch, fill="#5a4020", font=f)
            d.text((8, pad + i * cell - 7), str(i + 1), fill="#5a4020", font=f)
        for r in range(GOMOKU_N):
            for c2 in range(GOMOKU_N):
                v = g["board"][r][c2]
                if v == ".":
                    continue
                cx, cy = pad + c2 * cell, pad + r * cell
                fill = "#1a1a1a" if v == "B" else "#f5f5f5"
                d.ellipse([cx - 16, cy - 16, cx + 16, cy + 16], fill=fill, outline="#333333")
        if g.get("last"):
            r, c2 = g["last"]
            cx, cy = pad + c2 * cell, pad + r * cell
            d.rectangle([cx - 19, cy - 19, cx + 19, cy + 19], outline="#e02020", width=2)
        out = OUT / "gomoku.png"
        img.save(out)
        return out

    # 象棋
    cell = 64
    pad = 42
    w, h = cell * 8 + pad * 2, cell * 9 + pad * 2
    img = Image.new("RGB", (w, h), "#f0dcae")
    d = ImageDraw.Draw(img)
    for i in range(9):
        d.line([(pad + i * cell, pad), (pad + i * cell, pad + 9 * cell)], fill="#6a4a1a", width=2)
    for i in range(10):
        d.line([(pad, pad + i * cell), (pad + 8 * cell, pad + i * cell)], fill="#6a4a1a", width=2)
    # 河界断线
    y_riv = pad + 4 * cell
    d.rectangle([pad, y_riv + 2, pad + 8 * cell, y_riv + cell - 2], fill="#f0dcae")
    f = _font(30)
    f2 = _font(14)
    d.text((pad + 2 * cell, y_riv + 14), "楚 河", fill="#6a4a1a", font=f2)
    d.text((pad + 5 * cell + 10, y_riv + 14), "汉 界", fill="#6a4a1a", font=f2)
    for y in range(10):
        for x in range(9):
            p = g["board"][y][x]
            if p == ".":
                continue
            cx, cy = pad + x * cell, pad + y * cell
            side = _chess_color(g, x, y)
            col = "#c02020" if side == "R" else "#1a1a1a"
            d.ellipse([cx - 24, cy - 24, cx + 24, cy + 24], fill="#f7ecc8", outline="#6a4a1a", width=3)
            bbox = d.textbbox((0, 0), p, font=f)
            d.text((cx - (bbox[2] - bbox[0]) / 2, cy - (bbox[3] - bbox[1]) / 2 - 4), p, fill=col, font=f)
    if g.get("last"):
        y, x = g["last"]
        cx, cy = pad + x * cell, pad + y * cell
        d.rectangle([cx - 27, cy - 27, cx + 27, cy + 27], outline="#e02020", width=3)
    out = OUT / "chess.png"
    img.save(out)
    return out


# ---------- 状态 ----------
def load() -> dict | None:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return None


def save(g: dict) -> None:
    STATE.write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")


def active() -> dict | None:
    g = load()
    return g if g and g.get("active") else None


def _side_name(side: str, g: dict) -> str:
    if g["type"] == "gomoku":
        return {"B": "黑子", "W": "白子"}.get(side, side)
    return {"R": "红方", "B": "黑方"}.get(side, side)


def gomoku_text(g: dict) -> str:
    lines = []
    for r in range(GOMOKU_N):
        lines.append(" ".join(g["board"][r]))
    return "\n".join(lines)


def chess_text(g: dict) -> str:
    lines = ["   " + " ".join(list(C_COLS))]
    for y in range(10):
        row = []
        for x in range(9):
            p = g["board"][y][x]
            row.append(p if p != "." else "·")
        lines.append(f"{10-y:2d} " + " ".join(row))
    return "\n".join(lines)


def board_text(g: dict) -> str:
    return gomoku_text(g) if g["type"] == "gomoku" else chess_text(g)


def side_of(g: dict, who: str) -> str:
    return g.get("owner_side", "") if who == "owner" else g.get("bot_side", "")


def apply(g: dict, move: str, side: str):
    if g["type"] == "gomoku":
        return gomoku_move(g, move, side)
    return chess_move(g, move, side)


def legal_sample(g: dict, side: str, n: int = 20) -> list:
    if g["type"] == "chess":
        ms = _chess_moves(g, side)
        return [f"{C_COLS[a[0]]}{10-a[1]}-{C_COLS[d[0]]}{10-d[1]}" for a, d in ms[:n]]
    return []


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        print("本文件是做棋局用的，不直接跑。")
