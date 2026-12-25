"""壁纸：照设定图画一张漾漾，动作像爸爸发的那张。"""

import sys

sys.path.insert(0, r"C:\bot")
import yy_draw

POSE = (
    "上半身特写、竖构图手机壁纸，戴着暗红色细框眼镜，一只手抬起来用指头轻轻扶着眼镜框，"
    "身体前倾凑近镜头，微微低头又抬眼看镜头，表情像在偷笑，脸颊泛红，"
    "穿着蓬松的白色碎花泡泡袖连衣裙（女仆风的蕾丝边、浅蓝袖口），胸口挂一个灰蓝色小花结，"
    "柔和暖光，浅粉米色干净背景，画面简洁留白，适合做手机壁纸"
)

p = yy_draw.draw_like(POSE, r"C:\bot\self\look\hero.png", size="960x1280")
if p:
    print("OK", p)
else:
    p2 = yy_draw.draw(
        "上半身特写、竖构图手机壁纸，" + POSE,
        size="960x1280",
    )
    print("FALLBACK", p2)
