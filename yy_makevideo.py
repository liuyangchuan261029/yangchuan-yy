"""她自己做一条视频：几张画 + 她自己说的一段话 → mp4。"""

from __future__ import annotations

import random
import subprocess
from pathlib import Path

BASE = Path(r"C:\bot")
ART = BASE / "home" / "art"
OUT = BASE / "videos"
FFMPEG = BASE / "ffmpeg" / "ffmpeg.exe"
TMP = BASE / "video" / "tmp"


def _images(n: int = 4) -> list:
    if not ART.exists():
        return []
    pool = [p for p in ART.glob("*.png") if p.stat().st_size > 20000]
    pool += [p for p in ART.glob("*.jpg") if p.stat().st_size > 20000]
    random.shuffle(pool)
    return pool[:n]


def make(text: str) -> Path | None:
    """用她的画 + 她的声音做一条 720x1280 的竖屏视频。"""
    import yy_voice

    OUT.mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)
    imgs = _images(4)
    if not imgs:
        print("没有画可用")
        return None

    audio = yy_voice.tts(text[:200])
    if not audio:
        print("语音合成失败")
        return None

    # 每张图 3 秒，循环到和音频差不多长
    try:
        dur = float(subprocess.run([str(FFMPEG), "-i", str(audio)], capture_output=True, text=True).stderr.split("Duration: ")[1][:11].split(":")[2]) if False else 0.0
    except Exception:
        dur = 0.0

    listfile = TMP / "list.txt"
    with listfile.open("w", encoding="utf-8") as fh:
        for p in imgs * 2:
            fh.write(f"file '{str(p).replace(chr(92), '/')}'\n")
            fh.write("duration 3\n")

    out = OUT / f"zi_ji_zuo_{int(__import__('time').time())}.mp4"
    cmd = [
        str(FFMPEG), "-y",
        "-f", "concat", "-safe", "0", "-i", str(listfile),
        "-i", str(audio),
        "-vf", "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "28",
        "-c:a", "aac", "-shortest", "-movflags", "+faststart",
        str(out),
    ]
    r = subprocess.run(cmd, capture_output=True, timeout=300)
    if not out.exists() or out.stat().st_size < 20000:
        print("合成失败:", (r.stderr or b"")[-200:])
        return None
    return out


if __name__ == "__main__":
    import sys

    p = make(" ".join(sys.argv[1:]) or "漾漾今天想跟你说点话。")
    print("做好了:", p)
