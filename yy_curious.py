"""好奇心：跟激素、精力、时间挂钩。"""

from __future__ import annotations

import time

import token_bank as T
import yy_psy as P


def score() -> dict:
    d = P._load()
    dop = float(d.get("dopamine") or 50)
    cor = float(d.get("cortisol") or 20)
    oxy = float(d.get("oxytocin") or 50)
    nore = float(d.get("norepinephrine") or 40)
    try:
        energy = float(T.stamina() or 0.5)  # 0~1 左右
    except Exception:
        energy = 0.5

    # 多巴胺推着去探索；皮质醇压着；催产素让人想了解"人"
    v = 0.45 * dop + 0.2 * nore + 0.25 * energy * 100 - 0.4 * cor
    v = max(0.0, min(100.0, v))

    hour = int(time.strftime("%H"))
    if 0 <= hour < 6:
        v *= 0.5  # 半夜没什么好奇心
    elif 20 <= hour < 24:
        v *= 0.85

    lean = "人"
    if oxy < 45:
        lean = "事"
    elif dop > cor + 20:
        lean = "新东西"

    if v >= 70:
        why = "心里有点痒，想弄明白点什么"
    elif v >= 45:
        why = "有点想看点新东西，但不急"
    elif v >= 20:
        why = "提不太起兴趣"
    else:
        why = "不想动脑子"
    return {"value": round(v, 1), "why": why, "lean": lean}


def line() -> str:
    s = score()
    if s["value"] >= 45:
        return f"你现在的好奇心：{s['why']}（偏想看「{s['lean']}」）"
    return f"你现在的好奇心：{s['why']}"


if __name__ == "__main__":
    print(score())
    print(line())
