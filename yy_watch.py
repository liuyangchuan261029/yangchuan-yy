"""她看视频：抓流 → 压小 → 整段喂给视觉模型（能看动作）。"""

from __future__ import annotations

import base64
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

BASE = Path(r"C:\bot")
NODE = r"C:\deepseek\resources\runtime\primary-runtime\dependencies\node\bin\node.exe"
ROOT = Path(r"C:\Users\user\.dsh\profiles\her\node_modules\dsh-douyin-watch")
FFMPEG = BASE / "ffmpeg" / "ffmpeg.exe"
CACHE = BASE / "video" / "cache"
KEY = BASE / "siliconflow.key"
MODEL = "Qwen/Qwen3-VL-8B-Instruct"


def _key() -> str:
    try:
        return KEY.read_text(encoding="utf-8").strip()
    except Exception:
        return ""


def _media(aweme: str) -> dict:
    try:
        p = subprocess.run([NODE, str(ROOT / "tools" / "media-urls.mjs"), "--aweme", aweme],
                           capture_output=True, timeout=120, cwd=str(ROOT))
        out = (p.stdout or b"").decode("utf-8", "ignore").strip()
        s = out.find("{")
        return json.loads(out[s:]) if s >= 0 else {}
    except Exception:
        return {}


def _download(url: str, dst: Path) -> bool:
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
            "Referer": "https://www.douyin.com/",
        })
        with urllib.request.urlopen(req, timeout=120) as r:
            dst.write_bytes(r.read())
        return dst.exists() and dst.stat().st_size > 10000
    except Exception:
        return False


def _shrink(src: Path, dst: Path) -> bool:
    """压成 480p、12fps、最多 60 秒的小视频。"""
    try:
        p = subprocess.run(
            [str(FFMPEG), "-y", "-i", str(src), "-t", "60", "-vf", "scale=-2:480,fps=12",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "32", "-an", str(dst)],
            capture_output=True, timeout=240,
        )
        return dst.exists() and dst.stat().st_size > 5000
    except Exception:
        return False


def _ask_video(path: Path, title: str) -> str:
    k = _key()
    if not k:
        return ""
    try:
        b64 = base64.b64encode(path.read_bytes()).decode()
        body = {
            "model": MODEL,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": "这是抖音上的视频。用两三句话说说画面里在发生什么、节奏怎么样、想表达什么。"
                                          + ("标题：" + title if title else "")},
                {"type": "video_url", "video_url": {"url": "data:video/mp4;base64," + b64}},
            ]}],
            "max_tokens": 260,
        }
        import httpx

        r = httpx.post("https://api.siliconflow.cn/v1/chat/completions",
                       headers={"Authorization": "Bearer " + k}, json=body, timeout=300)
        if r.status_code != 200:
            print("视频接口:", r.status_code, r.text[:120])
            return ""
        d = r.json()
        return (d["choices"][0]["message"].get("content") or "").strip()[:500]
    except Exception as exc:
        print("视频异常:", type(exc).__name__, str(exc)[:100])
        return ""


def _ask_frames(path: Path, title: str) -> str:
    """退路：抽 4 帧拼图。"""
    try:
        sheet = path.with_suffix(".jpg")
        pts = [1, 5, 9, 13]
        filters = [f"[0:v]trim=start={t}:duration=0.1,setpts=PTS-STARTPTS,scale=480:-1[v{i}]" for i, t in enumerate(pts)]
        graph = ";".join(filters) + ";" + "".join(f"[v{i}]" for i in range(4)) + "xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0[out]"
        subprocess.run([str(FFMPEG), "-y", "-i", str(path), "-filter_complex", graph, "-map", "[out]",
                        "-frames:v", "1", str(sheet)], capture_output=True, timeout=120)
        if not sheet.exists():
            return ""
        b64 = base64.b64encode(sheet.read_bytes()).decode()
        import httpx

        r = httpx.post("https://api.siliconflow.cn/v1/chat/completions",
                       headers={"Authorization": "Bearer " + _key()},
                       json={"model": MODEL, "messages": [{"role": "user", "content": [
                           {"type": "text", "text": "这是视频的四个画面。说说在拍什么。"},
                           {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}}]}],
                             "max_tokens": 200}, timeout=90)
        d = r.json()
        return (d["choices"][0]["message"].get("content") or "").strip()[:400]
    except Exception:
        return ""


def _listen(video: Path) -> str:
    """把声音转成字。"""
    try:
        sys.path.insert(0, r"C:\bot")
        import yy_voice

        wav = video.with_suffix(".wav")
        subprocess.run([str(FFMPEG), "-y", "-i", str(video), "-vn", "-ar", "16000", "-ac", "1", str(wav)],
                       capture_output=True, timeout=180)
        if not wav.exists() or wav.stat().st_size < 3000:
            return ""
        txt = yy_voice.asr(wav) or ""
        try:
            wav.unlink(missing_ok=True)
        except Exception:
            pass
        return txt[:1200]
    except Exception as exc:
        return ""


def watch(target: str) -> str:
    aweme = target
    m = re.search(r"/video/(\d+)", target)
    if m:
        aweme = m.group(1)
    if not aweme.isdigit():
        import yy_look

        return __import__("asyncio").run(yy_look.read_url(target))
    info = _media(aweme)
    title = str(info.get("title") or "")[:60]
    url = str(info.get("video") or "")
    if not url:
        return "抓不到这条视频的流"
    raw = CACHE / f"{aweme}.mp4"
    if not _download(url, raw):
        return "视频下载失败"
    small = CACHE / f"{aweme}_s.mp4"
    ok = _shrink(raw, small) and small.stat().st_size < 18 * 1024 * 1024
    desc = _ask_video(small, title) if ok else ""
    if not desc:
        desc = _ask_frames(raw, title)
    for p in (raw, small):
        try:
            p.unlink(missing_ok=True)
        except Exception:
            pass
    head = f"《{title}》" if title else ""
    return head + "\n" + (desc or "看不太清")


if __name__ == "__main__":
    print(watch(sys.argv[1] if len(sys.argv) > 1 else ""))
