"""两张 wink 壁纸。"""

import sys

sys.path.insert(0, r"C:\bot")
from PIL import Image

import yy_draw

BASE = (
    "上半身特写、竖构图手机壁纸，"
    "{action}，"
    "一只眼睛闭起来眨眼，另一只睁着看向镜头，嘴角翘起来笑，脸颊泛红，"
    "穿着蓬松的白色碎花泡泡袖连衣裙（女仆风蕾丝边、浅蓝袖口），胸口挂一个灰蓝色小花结，"
    "柔和暖光，浅粉米色干净背景，画面简洁留白，适合做手机壁纸"
)

SHOTS = [
    ("戴着暗红色细框眼镜，一只手抬起来用指头轻轻扶着眼镜框，身体前倾凑近镜头", "wink_1"),
    ("双手举到脸颊两侧、手指蜷起来像小爪子托着腮，头微微歪着", "wink_2"),
]

for action, name in SHOTS:
    prompt = BASE.format(action=action)
    p = yy_draw.draw_like(prompt, r"C:\bot\self\look\hero.png", size="960x1280")
    if not p:
        p = yy_draw.draw(prompt, size="960x1280")
    if not p:
        print("FAIL", name)
        continue
    im = Image.open(p).convert("RGB")
    w, h = im.size
    out = rf"C:\bot\home\art\{name}.png"
    im.crop((0, 0, w, h - 65)).save(out)
    print("OK", out)
