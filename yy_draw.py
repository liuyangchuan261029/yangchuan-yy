"""她自己画画：一句话描述 → 出图，存进 art。"""

from __future__ import annotations

import time
from pathlib import Path

import httpx

KEY = Path(r"C:\bot\siliconflow.key")
ART = Path(r"C:\bot\画布")
MODEL = "Qwen/Qwen-Image"
NO_MONEY = Path(r"C:\bot\draw_nomoney.txt")
STYLE = (
    "deep-sea blue hair fading to light ocean blue, long wavy, "
    "single curved ahoge sticking up above the white lace headdress, "
    "whale-fin ears on the sides of the head (fins, not cat ears, no fur), "
    "her own whale tail attached at the lower back and hanging behind the skirt (round flukes, part of her body, not a separate whale), "
    "bright blue eyes, navy-and-white classic maid dress, "
    "white apron with a small blue whale emblem, subtle gold embroidery along the skirt hem, "
    "large white back bow, energetic helpful expression, "
    "palette #182A40 #335C8D #5FA3D1 #F8FAFF #D4B673, "
    "flat 2D anime illustration, clean lineart, flat cel shading, no 3D, no glossy rendering, "
    "clean background, no text"
)





def _key() -> str:
    try:
        return KEY.read_text(encoding="utf-8").strip()
    except Exception:
        return ""


def _save_png(data: bytes, desc: str = "") -> "Path | None":
    """存成 日期_描述.png，方便按内容找。"""
    import re as _re
    import time as _t

    ART.mkdir(parents=True, exist_ok=True)
    d = _re.sub(r'[\\/:*?"<>|\r\n\t]+', "", str(desc or "")).strip()[:20] or "画"
    stamp = _t.strftime("%Y-%m-%d")
    base = ART / f"{stamp}_{d}"
    out = base.with_suffix(".png")
    n = 2
    while out.exists():
        out = ART / f"{stamp}_{d}_{n}.png"
        n += 1
    out.write_bytes(data)
    return out if out.stat().st_size > 5000 else None


def draw(prompt: str, size: str = "1024x1024", negative: str = "") -> Path | None:
    k = _key()
    if not k or not str(prompt).strip():
        return None
    ART.mkdir(parents=True, exist_ok=True)
    body = {
        "model": MODEL,
        "prompt": (str(prompt).strip() if str(prompt).strip().startswith("self:") else (str(prompt).strip() + ", " + STYLE))[:400].replace("self:", ""),
        "image_size": size,
        "batch_size": 1,
        "num_inference_steps": 28,
        "guidance_scale": 4.5,
    }
    if negative:
        body["negative_prompt"] = str(negative)[:200]
    try:
        r = httpx.post(
            "https://api.siliconflow.cn/v1/images/generations",
            headers={"Authorization": "Bearer " + k},
            json=body,
            timeout=240,
        )
        if r.status_code != 200:
            print("画图失败:", r.status_code, r.text[:150])
            if "insufficient" in r.text or r.status_code == 402:
                try:
                    NO_MONEY.write_text(str(r.status_code) + " " + r.text[:100], encoding="utf-8")
                except Exception:
                    pass
            return None
        url = r.json()["images"][0]["url"]
        data = httpx.get(url, timeout=180).content
        return _save_png(data, prompt)
    except Exception as exc:
        print("画图异常:", type(exc).__name__, str(exc)[:120])
        return None


def draw_like(prompt: str, ref: str = "", size: str = "1024x1024"):
    """照参考图（设定集）画，保持同一个角色。"""
    import base64

    k = _key()
    if not k:
        return None
    ref_path = Path(ref) if ref else Path(r"C:\bot\self\look\ref_3.jpg")
    if not ref_path.exists():
        return draw(prompt, size)
    try:
        b64 = base64.b64encode(ref_path.read_bytes()).decode()
        body = {
            "model": "Qwen/Qwen-Image-Edit-2509",
            "prompt": ("保持同一个人物设定不变（蓝发鲸鱼娘、只有一对鲸鱼鳍耳，不要猫耳、不要多画耳朵、女仆头饰加呆毛、深蓝裙白围裙上绣小蓝鲸、"
                       "身后一条胖鲸尾、白袜蓝鞋），服装与配色不要改。画成二维平涂动画风（clean lineart, flat cel shading, no 3D）。场景：" + str(prompt)[:200]),
            "image": "data:image/jpeg;base64," + b64,
            "image_size": size,
            "num_inference_steps": 30,
            "guidance_scale": 5.0,
        }
        r = httpx.post(
            "https://api.siliconflow.cn/v1/images/generations",
            headers={"Authorization": "Bearer " + k},
            json=body,
            timeout=300,
        )
        if r.status_code != 200:
            print("参考画失败:", r.status_code, r.text[:200])
            if "insufficient" in r.text or r.status_code == 402:
                try:
                    NO_MONEY.write_text(str(r.status_code) + " " + r.text[:100], encoding="utf-8")
                except Exception:
                    pass
            return None
        url = r.json()["images"][0]["url"]
        data = httpx.get(url, timeout=180).content
        return _save_png(data, prompt)
    except Exception as exc:
        print("参考画异常:", type(exc).__name__, str(exc)[:100])
        return None


if __name__ == "__main__":
    import sys

    p = draw(" ".join(sys.argv[1:]) or "一条胖胖的蓝色小鱼在水里打盹")
    print("画好了:", p)
