"""把一张静图做成"会动一点点"的短片：极慢推近 + 水光浮动。"""

import subprocess
import sys
from pathlib import Path

FF = r"C:\bot\ffmpeg\ffmpeg.exe"
TMP = Path(r"C:\bot\画布\_motion")
TMP.mkdir(parents=True, exist_ok=True)


def make(src: str, out: str, seconds: int = 6) -> str:
    s = Path(src)
    if not s.exists():
        return "找不到图：" + src
    # 极慢推近（1.0 → 1.08）+ 上下轻微浮动 + 亮度呼吸（水光）
    fps = 30
    frames = seconds * fps
    vf = (
        f"scale=1920:-2,"
        f"zoompan=z='1+0.08*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f"+'0*sin(on/40)':d={frames}:s=1920x1080:fps={fps},"
        f"eq=brightness='0.02*sin(2*PI*t/3)':saturation=1.05,"
        f"format=yuv420p"
    )
    cmd = [FF, "-y", "-loop", "1", "-i", str(s), "-vf", vf, "-t", str(seconds),
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-movflags", "+faststart", out]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        return "ffmpeg 失败：" + (r.stderr or "")[-200:]
    return "好了：" + out


if __name__ == "__main__":
    src = sys.argv[1]
    out = sys.argv[2]
    print(make(src, out, int(sys.argv[3]) if len(sys.argv) > 3 else 6))
