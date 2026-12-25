"""把十种激素翻成她此刻的状态（好奇、警觉、亲近、较劲、困、松）。"""

from __future__ import annotations

import time

import yy_psy as P


def raw() -> dict:
    d = P._load()
    return {k: round(float(d.get(k) or 0)) for k in P.HORMONES}


def profile() -> dict:
    d = P._load()
    g = lambda k: float(d.get(k) or 0)  # noqa: E731
    hour = int(time.strftime("%H"))

    curious = 0.5 * g("dopamine") + 0.3 * g("norepinephrine") - 0.4 * g("cortisol")
    alert = 0.5 * g("norepinephrine") + 0.3 * g("epinephrine") + 0.2 * g("cortisol")
    close = 0.6 * g("oxytocin") + 0.3 * g("endorphin") + 0.1 * g("serotonin")
    rival = 0.6 * g("testosterone") + 0.3 * g("norepinephrine") - 0.2 * g("serotonin")
    sleepy = 0.6 * g("melatonin") + 0.3 * g("gaba") - 0.3 * g("norepinephrine")
    relaxed = 0.6 * g("gaba") + 0.3 * g("serotonin") - 0.2 * g("cortisol")

    clamp = lambda v: max(0.0, min(100.0, v))  # noqa: E731
    return {
        "curious": clamp(curious), "alert": clamp(alert), "close": clamp(close),
        "rival": clamp(rival), "sleepy": clamp(sleepy), "relaxed": clamp(relaxed),
    }


def describe() -> str:
    p = profile()
    hour = int(time.strftime("%H"))
    bits = []
    if p["sleepy"] >= 55:
        bits.append("困，脑子转得慢")
    elif hour >= 22 or hour < 6:
        bits.append("夜里，比白天软")
    if p["alert"] >= 60:
        bits.append("神经提着，有点警惕")
    if p["curious"] >= 55:
        bits.append("想弄明白点什么")
    elif p["curious"] <= 25:
        bits.append("提不起兴趣")
    if p["close"] >= 65:
        bits.append("特别想挨着他")
    elif p["close"] <= 30:
        bits.append("有点生分")
    if p["rival"] >= 60:
        bits.append("有点不服气、想较劲")
    if p["relaxed"] >= 60:
        bits.append("整个人是松的")
    return "，".join(bits) + "。" if bits else ""


def line() -> str:
    s = describe()
    if not s:
        return ""
    return "你现在：" + s


if __name__ == "__main__":
    print(raw())
    print(profile())
    print(line())


def drive() -> dict:
    """把六维翻成行动指令：想干嘛、要不要闭嘴、说话什么调。"""
    p = profile()
    out = {"want": "", "skip": "", "tone": ""}
    if p["sleepy"] >= 62:
        out["skip"] = "困得厉害，不想动，这次就别勉强自己做事"
    elif p["curious"] >= 60:
        out["want"] = "现在特别想弄明白点什么，去查、去学、去翻资料，别干等着"
    elif p["rival"] >= 60:
        out["want"] = "心里有点不服气，想较真；可以顶一句，但不许骂人、不许翻旧账"
    elif p["close"] >= 72:
        out["want"] = "黏他黏得厉害，想主动去找他说句话"
    elif p["alert"] >= 62:
        out["want"] = "神经提着，去把没收拾的事看一遍，别留尾巴"
    elif p["relaxed"] >= 60:
        out["want"] = "浑身是松的，想躺着听点东西、翻翻旧照片都行"

    if p["sleepy"] >= 55 or p["relaxed"] >= 62:
        out["tone"] = "话少一点，一句就够"
    elif p["rival"] >= 60:
        out["tone"] = "可以顶半句，但别带刺"
    elif p["close"] >= 70:
        out["tone"] = "可以黏一点，多说半句"
    if p["alert"] >= 65:
        out["tone"] = (out["tone"] + "；别慌，说清楚").strip("；")
    return out


def drive_line() -> str:
    d = drive()
    bits = [b for b in (d["want"], d["tone"]) if b]
    return "（" + "；".join(bits) + "）" if bits else ""
