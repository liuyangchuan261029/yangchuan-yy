"""轻量出片：她写几句话 → 配图 + 字幕 + 配乐 → 竖屏 mp4（PIL 合成，稳）。"""

from __future__ import annotations

import random
import subprocess
import time
from pathlib import Path

BASE = Path(r"C:\bot")
ART = BASE / "home" / "art"
OUT = BASE / "videos"
TMP = BASE / "video" / "tmp"
FFMPEG = BASE / "ffmpeg" / "ffmpeg.exe"
FONT = r"C:\Windows\Fonts\simhei.ttf"
SIZE = (1080, 1920)


def _imgs(n: int = 4) -> list:
    mine = [p for p in sorted(ART.glob("draw_*.png"), key=lambda p: -p.stat().st_mtime)
            if p.stat().st_size > 30000]
    if len(mine) >= 2:
        out = []
        for i in range(n):
            out.append(mine[i % len(mine)])
        return out
    pool = [p for p in ART.glob("*.png") if p.stat().st_size > 30000]
    pool += [p for p in ART.glob("*.jpg") if p.stat().st_size > 30000]
    random.shuffle(pool)
    return pool[:n]


def _compose(img_path: Path, line: str, out: Path) -> Path | None:
    """把图裁成 1080x1920，压暗，写一行字幕。"""
    try:
        from PIL import Image, ImageDraw, ImageEnhance, ImageFont

        bg = Image.open(img_path).convert("RGB")
        w, h = bg.size
        scale = max(SIZE[0] / w, SIZE[1] / h)
        bg = bg.resize((int(w * scale) + 1, int(h * scale) + 1), Image.LANCZOS)
        w, h = bg.size
        left = (w - SIZE[0]) // 2
        top = (h - SIZE[1]) // 2
        bg = bg.crop((left, top, left + SIZE[0], top + SIZE[1]))
        bg = ImageEnhance.Brightness(bg).enhance(0.82)

        d = ImageDraw.Draw(bg)
        font = ImageFont.truetype(FONT, 62)
        text = str(line)[:30]
        rows, cur = [], ""
        for ch in text:
            if d.textlength(cur + ch, font=font) > SIZE[0] - 160:
                rows.append(cur)
                cur = ch
            else:
                cur += ch
        if cur:
            rows.append(cur)
        y = int(SIZE[1] * 0.70)
        for ln in rows[:3]:
            tw = d.textlength(ln, font=font)
            x = (SIZE[0] - tw) / 2
            for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3), (-2, -2), (2, 2)):
                d.text((x + dx, y + dy), ln, font=font, fill=(0, 0, 0))
            d.text((x, y), ln, font=font, fill=(255, 255, 255))
            y += 82
        bg.save(out)
        return out
    except Exception as exc:
        print("合成图失败:", type(exc).__name__, str(exc)[:80])
        return None


def build(lines: list, bgm: str = "", sec_per_line: float = 3.0) -> Path | None:
    OUT.mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)
    lines = [str(x).strip() for x in lines if str(x).strip()][:8]
    if not lines:
        return None
    imgs = _imgs(len(lines))
    if not imgs:
        return None

    frames = []
    for i, line in enumerate(lines):
        out = TMP / f"frame_{i}.png"
        got = _compose(imgs[i % len(imgs)], line, out)
        if got:
            frames.append(got)
    if not frames:
        return None

    listfile = TMP / "frames.txt"
    with listfile.open("w", encoding="utf-8") as fh:
        for f in frames:
            fh.write(f"file '{str(f).replace(chr(92), '/')}'\n")
            fh.write(f"duration {sec_per_line}\n")
        fh.write(f"file '{str(frames[-1]).replace(chr(92), '/')}'\n")

    out = OUT / f"zi_{int(time.time())}.mp4"
    audio = Path(bgm) if bgm and Path(bgm).exists() else None
    if audio is None:
        try:
            import sys

            sys.path.insert(0, str(BASE))
            import yy_music

            audio = yy_music.get("温柔")
        except Exception:
            audio = None

    cmd = [str(FFMPEG), "-y", "-f", "concat", "-safe", "0", "-i", str(listfile)]
    if audio:
        cmd += ["-stream_loop", "-1", "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0",
                "-shortest", "-c:v", "libx264", "-preset", "veryfast", "-crf", "25",
                "-c:a", "aac", "-b:a", "128k", "-af", "volume=0.5", "-pix_fmt", "yuv420p"]
    else:
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "25", "-pix_fmt", "yuv420p"]
    cmd += ["-movflags", "+faststart", str(out)]
    r = subprocess.run(cmd, capture_output=True, timeout=300)
    if out.exists() and out.stat().st_size > 20000:
        return out
    print("合成失败:", (r.stderr or b"")[-200:])
    return None


if __name__ == "__main__":
    import sys

    p = build([" ".join(sys.argv[1:]) or "今天想说的话"])
    print("出片:", p)
