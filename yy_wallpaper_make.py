"""用设定图拼一张竖屏壁纸（画图额度不够时的临时办法）。"""

from collections import deque
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

SRC = Path(r"C:\bot\home\art\v_1795669002135.jpg")  # 正面设定截图
OUT = Path(r"C:\bot\home\art\yangyang_wallpaper.png")

W, H = 1080, 1920

img = Image.open(SRC).convert("RGB")
ch = img.crop((110, 650, 470, 1330)).convert("RGBA")

# 从四边泛洪，把连到边缘的白底变透明（保留裙子里的白）
px = ch.load()
w, h = ch.size
seen = [[False] * w for _ in range(h)]
q = deque()
for x in range(w):
    q.append((x, 0))
    q.append((x, h - 1))
for y in range(h):
    q.append((0, y))
    q.append((w - 1, y))


def is_white(c):
    r, g, b, a = c
    return r > 236 and g > 236 and b > 236


while q:
    x, y = q.popleft()
    if x < 0 or y < 0 or x >= w or y >= h or seen[y][x]:
        continue
    seen[y][x] = True
    if not is_white(px[x, y]):
        continue
    px[x, y] = (255, 255, 255, 0)
    q.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))

# 背景：上深蓝下浅蓝渐变 + 柔光
top, bot = (14, 28, 50), (128, 180, 216)
bg = Image.new("RGB", (W, H))
dr = ImageDraw.Draw(bg)
for y in range(H):
    t = (y / (H - 1)) ** 0.85
    dr.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))

glow = Image.new("RGB", (W, H), (0, 0, 0))
gd = ImageDraw.Draw(glow)
for cx, cy, r, s in ((240, 360, 320, 85), (880, 1000, 420, 65), (520, 1680, 520, 55)):
    gd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(s, s, min(255, s + 20)))
glow = glow.filter(ImageFilter.GaussianBlur(120))
bg = ImageChops.add(bg, glow)

# 角色
scale = 1150 / ch.height
cw, chh = int(ch.width * scale), int(ch.height * scale)
ch2 = ch.resize((cw, chh), Image.LANCZOS)
bg.paste(ch2, ((W - cw) // 2, 440), ch2)

# 字（要在合成完的图像上画）
d = ImageDraw.Draw(bg)
font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 78)
label = "漾川 · 漾漾"
tw = d.textlength(label, font=font)
d.text(((W - tw) / 2, 1688), label, font=font, fill=(22, 40, 62))

bg.save(OUT)
print("OK", OUT)
