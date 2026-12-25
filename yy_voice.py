"""她的嘴和耳朵：文字→语音、语音→文字。"""

from __future__ import annotations

import subprocess
import sys
import time
import re
from pathlib import Path

import httpx

BASE = Path(r"C:\bot")
KEY = BASE / "siliconflow.key"
OUT = BASE / "voice" / "out"
REF = BASE / "voice" / "t.mp3"
FFMPEG = BASE / "ffmpeg" / "ffmpeg.exe"

TTS_MODEL = "FunAudioLLM/CosyVoice2-0.5B"
ASR_MODEL = "FunAudioLLM/SenseVoiceSmall"
VOICE_URI = "speech:y_t:dbiv8qtsssvc73ef6b8g:hnpjjsrl"


def _voice_conf() -> tuple:
    try:
        import json as _j

        d = _j.loads((BASE / "voice" / "uri.json").read_text(encoding="utf-8"))
        return str(d.get("uri") or ""), float(d.get("speed") or 0.9)
    except Exception:
        return "", 0.9


def _download(url: str, name: str) -> Path | None:
    import urllib.request

    try:
        CACHE = BASE / "home" / "inbox"
        CACHE.mkdir(parents=True, exist_ok=True)
        p = CACHE / name
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=25) as r:
            p.write_bytes(r.read())
        return p if p.exists() else None
    except Exception:
        return None


def key() -> str:
    return KEY.read_text(encoding="utf-8").strip()


def to_wav(src: Path, dst: Path | None = None) -> Path | None:
    if src.suffix.lower() in (".wav", ".mp3") and src.suffix.lower() == ".wav":
        return src
    dst = dst or (OUT / (src.stem + ".wav"))
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            [str(FFMPEG), "-y", "-i", str(src), "-ar", "16000", "-ac", "1", str(dst)],
            capture_output=True,
            timeout=90,
        )
        return dst if dst.exists() else None
    except Exception:
        return None


EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\U00002700-\U000027BF\U0001F1E6-\U0001F1FF"
    "\U00002600-\U000026FF\U0000FE0F\U00002B00-\U00002BFF]+"
)


def clean_for_tts(text: str) -> str:
    """把读起来会坏的东西去掉：表情、markdown、网址、长标点。"""
    s = str(text or "")
    s = EMOJI.sub("", s)
    s = re.sub(r"https?://\S+", "，", s)
    s = re.sub(r"[*_~`#>|]+", "", s)
    s = re.sub(r"[A-Za-z]{2,}", "，", s)  # 英文词直读会坏
    s = re.sub(r"[（(][^）)]{0,8}[）)]", "，", s)   # （笑）这类旁白
    s = re.sub(r"[…\.]{2,}", "，", s)
    s = re.sub(r"[—\-]{2,}", "，", s)
    s = re.sub(r"[，,、]{2,}", "，", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = s.strip("，。、 ")
    return s


def _speechable(s: str) -> bool:
    """至少有两个中文或一个有点长度的句子才值得读。"""
    han = len(re.findall(r"[\u4e00-\u9fa5]", s))
    return han >= 2 or (han >= 1 and len(s) >= 6)


def _duration(p: Path) -> float:
    try:
        import subprocess

        r = subprocess.run([r"C:\bot\ffmpeg\ffmpeg.exe", "-hide_banner", "-i", str(p)],
                           capture_output=True, text=True, errors="ignore")
        for line in (r.stderr or "").splitlines():
            if "Duration" in line:
                t = line.split("Duration:")[1].split(",")[0].strip()
                h, m, sec = t.split(":")
                return int(h) * 3600 + int(m) * 60 + float(sec)
    except Exception:
        pass
    return 0.0


BREEZE_KEY_FILE = Path(r"C:\bot\breeze.key")
BREEZE_VOICE_FILE = Path(r"C:\bot\breeze_voice.txt")
BREEZE_URL = "https://api.breeze.blue/v1/text-to-speech/"
DEFAULT_BREEZE_VOICE = "voc_8yud7hz7c9q2"  # 大肥鱼·迷糊版


def _breeze_key() -> str:
    try:
        return BREEZE_KEY_FILE.read_text(encoding="utf-8").strip()
    except Exception:
        return ""


def _breeze_voice() -> str:
    try:
        v = BREEZE_VOICE_FILE.read_text(encoding="utf-8").strip()
    except Exception:
        v = ""
    return v or DEFAULT_BREEZE_VOICE


def breeze_tts(said: str, dst: Path, instructions: str = "") -> bool:
    """BreezeBlue 语音。成功写文件返回 True。"""
    k = _breeze_key()
    if not k:
        return False
    try:
        body = {"text": said[:500], "model_id": "breeze-tts-2", "language_code": "zh"}
        if instructions:
            body["instructions"] = instructions
        r = httpx.post(BREEZE_URL + _breeze_voice(), params={"output_format": "mp3"},
                       headers={"xi-api-key": k, "Content-Type": "application/json"},
                       json=body, timeout=120)
        if r.status_code != 200:
            print("Breeze TTS 失败:", r.status_code, r.text[:200])
            return False
        dst.write_bytes(r.content)
        return dst.exists() and dst.stat().st_size > 1000
    except Exception as exc:
        print("Breeze TTS 异常:", type(exc).__name__, str(exc)[:120])
        return False


def tts(text: str, voice: str = "", instructions: str = "") -> Path | None:
    said = clean_for_tts(text)
    if not _speechable(said):
        print("TTS 跳过（没可读的字）:", str(text)[:30])
        return None
    OUT.mkdir(parents=True, exist_ok=True)
    dst = OUT / f"say_{int(time.time()*1000)}.mp3"
    # 有 BreezeBlue 的 key 就用它（新音色）；失败再退回 SiliconFlow
    if _breeze_key() and breeze_tts(said, dst, instructions):
        _d = _duration(dst)
        _expect = len(said) * 0.16
        if _d and _d < max(0.6, _expect * 0.5):
            print(f"Breeze 疑似没读全（{_d:.1f}s），退回 SiliconFlow")
        else:
            return dst
    _u, _sp = _voice_conf()
    voice = voice or (_u or VOICE_URI)
    try:
        r = httpx.post(
            "https://api.siliconflow.cn/v1/audio/speech",
            headers={"Authorization": "Bearer " + key()},
            json={"model": TTS_MODEL, "input": said[:200], "voice": voice, "response_format": "mp3", "speed": _sp},
            timeout=90,
        )
        if r.status_code != 200:
            print("TTS 失败:", r.status_code, r.text[:200])
            return None
        dst.write_bytes(r.content)
        _d = _duration(dst)
        _expect = len(said) * 0.16
        if _d and _d < max(0.6, _expect * 0.5):
            print(f"TTS 疑似没读全（{_d:.1f}s，应约 {_expect:.1f}s），重试")
            r2 = httpx.post(
                "https://api.siliconflow.cn/v1/audio/speech",
                headers={"Authorization": "Bearer " + key()},
                json={"model": TTS_MODEL, "input": said[:200], "voice": voice,
                      "response_format": "mp3", "speed": _sp},
                timeout=90,
            )
            if r2.status_code == 200:
                dst.write_bytes(r2.content)
        return dst
    except Exception as exc:
        print("TTS 异常:", type(exc).__name__, str(exc)[:120])
        return None


def asr(audio: Path) -> str:
    wav = to_wav(audio)
    if not wav:
        return ""
    try:
        with wav.open("rb") as fh:
            r = httpx.post(
                "https://api.siliconflow.cn/v1/audio/transcriptions",
                headers={"Authorization": "Bearer " + key()},
                files={"file": (wav.name, fh, "audio/wav")},
                data={"model": ASR_MODEL},
                timeout=120,
            )
        if r.status_code != 200:
            print("ASR 失败:", r.status_code, r.text[:200])
            return ""
        return str((r.json() or {}).get("text") or "").strip()
    except Exception as exc:
        print("ASR 异常:", type(exc).__name__, str(exc)[:120])
        return ""


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "tts"
    if cmd == "tts":
        p = tts(" ".join(sys.argv[2:]) or "漾漾在呢")
        print("音频:", p)
    elif cmd == "asr":
        print("听到:", asr(Path(sys.argv[2])))
