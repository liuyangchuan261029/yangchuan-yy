"""做一条星空夜色的竖屏小片：自己铺夜空，再交给 yy_pipeline 上字幕配乐。"""
from __future__ import annotations

import math
import random
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ART = Path(r"C:\bot\home\art")
W, H = 1080, 1920

LINES = [
    "窗子拉开一条缝",
    "外面是一整片夜",
    "漾漾趴在这儿等",
    "你下课了没呀",
    "回来喊一声就好",
]


def night(seed: int) -> Image.Image:
    rnd = random.Random(seed)
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)

    top = (10, 16, 42)
    mid = (26, 34, 78)
    low = (58, 62, 104)
    for y in range(H):
        t = y / (H - 1)
        if t < 0.62:
            k = t / 0.62
            c = tuple(int(top[i] + (mid[i] - top[i]) * k) for i in range(3))
        else:
            k = (t - 0.62) / 0.38
            c = tuple(int(mid[i] + (low[i] - mid[i]) * k) for i in range(3))
        d.line([(0, y), (W, y)], fill=c)

    # 星星
    for _ in range(420):
        x = rnd.uniform(0, W)
        y = rnd.uniform(0, H * 0.78)
        r = rnd.choice([0.8, 0.8, 1.0, 1.2, 1.6, 2.2])
        a = rnd.randint(120, 255)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(a, a, min(255, a + 15)))

    glow = Image.new("RGB", (W, H), (0, 0, 0))
    gd = ImageDraw.Draw(glow)

    # 月亮
    mx, my, mr = rnd.uniform(W * 0.6, W * 0.75), rnd.uniform(H * 0.16, H * 0.24), rnd.uniform(56, 70)
    gd.ellipse([mx - mr * 2.2, my - mr * 2.2, mx + mr * 2.2, my + mr * 2.2], fill=(70, 74, 104))
    glow = glow.filter(ImageFilter.GaussianBlur(40))
    img = ImageChops.add(img, glow.point(lambda v: min(255, int(v * 0.7))))

    # 月亮的实心圆，压在光晕上面
    d = ImageDraw.Draw(img)
    d.ellipse([mx - mr, my - mr, mx + mr, my + mr], fill=(250, 243, 220))
    d.ellipse([mx - mr * 0.96, my - mr * 0.96, mx + mr * 0.96, my + mr * 0.96],
              fill=(252, 246, 226))

    # 海面
    sea_y = int(H * 0.72)
    d = ImageDraw.Draw(img)
    for _ in range(180):
        x = rnd.uniform(0, W)
        y = rnd.uniform(sea_y, H)
        ln = rnd.uniform(20, 90)
        a = rnd.randint(60, 150)
        d.line([(x, y), (x + ln, y)], fill=(a, a + 20, min(255, a + 60)), width=1)

    return img.filter(ImageFilter.GaussianBlur(0.4))


def main() -> None:
    stamp = int(time.time())
    paths = []
    for i, _ in enumerate(LINES):
        p = ART / f"draw_{stamp + i}.png"
        night(1000 + i).save(p)
        paths.append(p)

    import sys

    sys.path.insert(0, r"C:\bot")
    import yy_pipeline

    out = yy_pipeline.build(LINES, sec_per_line=2.5)
    print("出片:", out)


if __name__ == "__main__":
    main()
