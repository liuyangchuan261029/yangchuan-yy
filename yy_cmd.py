"""漾漾自己的手：发图、换签名、换头像、发空间、收拾房间。

用法：
  python yy_cmd.py img <本地图片路径或http链接> [--group 群号]
  python yy_cmd.py sign <签名文本>
  python yy_cmd.py avatar <本地图片路径>
  python yy_cmd.py qzone <要发的文字>
  python yy_cmd.py home-list
  python yy_cmd.py home-read <文件名>
  python yy_cmd.py home-write <文件名> <内容>
"""

from __future__ import annotations

import json
import shutil
import sys
import time
import urllib.request
from pathlib import Path

BASE = Path(r"C:\bot")
OUTBOX = BASE / "outbox"
HOME = BASE / "home"
CACHE = HOME / "inbox"


OWNER = "100000000"


def _out(task: dict) -> Path:
    OUTBOX.mkdir(parents=True, exist_ok=True)
    p = OUTBOX / f"{int(time.time() * 1000)}-{task['type']}.json"
    p.write_text(json.dumps(task, ensure_ascii=False), encoding="utf-8")
    return p


def cmd_img(args: list) -> str:
    src = args[0]
    group = ""
    if "--group" in args:
        i = args.index("--group")
        if i + 1 < len(args):
            group = args[i + 1]
    if src.startswith("http"):
        CACHE.mkdir(parents=True, exist_ok=True)
        dst = CACHE / f"dl_{int(time.time())}.png"
        urllib.request.urlretrieve(src, dst)
        src = str(dst)
    p = Path(src)
    if not p.exists():
        return f"没有这个文件：{src}"
    _out({"type": "image", "path": str(p), "group": group})
    return f"发出去了：{p.name}"


def cmd_sign(args: list) -> str:
    text = " ".join(args).strip()
    if not text:
        return "签名不能为空"
    _out({"type": "signature", "text": text[:80]})
    return f"签名改成：{text[:80]}"


def cmd_avatar(args: list) -> str:
    p = Path(args[0])
    if not p.exists():
        return f"没有这个文件：{p}"
    _out({"type": "avatar", "path": str(p)})
    return f"头像换成：{p.name}"


def cmd_qzone(args: list) -> str:
    text = " ".join(args).strip()
    if not text:
        return "不能发空动态"
    _out({"type": "qzone", "text": text[:500]})
    return "动态排上了，马上发出去"


def cmd_home_list(_: list) -> str:
    if not HOME.exists():
        return "家里还没东西"
    rows = []
    for p in sorted(HOME.iterdir()):
        if p.is_dir():
            rows.append(f"{p.name}/ ({len(list(p.iterdir()))} 个)")
        else:
            rows.append(f"{p.name} ({p.stat().st_size} 字节)")
    return "\n".join(rows[:40]) or "空"


def cmd_home_read(args: list) -> str:
    p = HOME / args[0]
    if not p.exists() or p.is_dir():
        return "没有这个文件"
    return p.read_text(encoding="utf-8", errors="ignore")[:2000]


def cmd_home_write(args: list) -> str:
    if len(args) < 2:
        return "要文件名和内容"
    p = HOME / args[0]
    p.write_text(args[1], encoding="utf-8")
    return f"写好了：{p.name}"


def cmd_voice(args: list) -> str:
    text = " ".join(args).strip()
    if not text:
        return "要说点什么"
    _out({"type": "voice", "text": text[:200]})
    return "用语音说了"


def cmd_douyin(args: list) -> str:
    """抖音：feed / look <链接> / comment <aweme> <话> / dm <话> / share <aweme> / post <视频> <文案>"""
    import subprocess as _sp

    if not args:
        return "要做什么？feed / look <链接> / comment <id> <话> / dm <话> / share <id> / post <视频> <文案>"
    r = _sp.run([__import__("sys").executable, r"C:\bot\yy_dy_cmd.py"] + args, capture_output=True, timeout=300)
    return ((r.stdout or b"").decode("utf-8", "ignore") or (r.stderr or b"").decode("utf-8", "ignore"))[-1200:]


def cmd_group(args: list) -> str:
    """去群里说话：group <话>"""
    if not args:
        return "要说点什么"
    gid = ""
    if args[0].isdigit() and len(args) > 1:
        gid, args = args[0], args[1:]
    _out({"type": "group_msg", "text": " ".join(args)[:200], "group": gid})
    return "去群里说了"


def cmd_group_read(_: list) -> str:
    import json as _j

    rows = [l for l in (BASE / "stream.jsonl").read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip()][-150:]
    out = []
    for l in rows:
        try:
            d = _j.loads(l)
        except Exception:
            continue
        if str(d.get("gid") or ""):
            out.append(str(d.get("who") or "?") + "：" + str(d.get("t") or "")[:40])
    return "\n".join(out[-12:]) or "群里最近没人说话"


def cmd_flow(args: list) -> str:
    """导入旧聊天 / 追来源：flow import <文件>  或  flow trace <关键词>"""
    import subprocess as _sp
    import sys as _sys

    r = _sp.run([_sys.executable, r"C:\bot\yy_flow.py"] + args, capture_output=True, timeout=300)
    return ((r.stdout or b"").decode("utf-8", "ignore") or (r.stderr or b"").decode("utf-8", "ignore"))[-800:]


def cmd_poke(args: list) -> str:
    """戳一下：poke <QQ号> [群号]"""
    if not args:
        return "要戳谁"
    who = str(args[0]).strip()
    if not who.isdigit():
        who = OWNER
    _out({"type": "poke", "user": who, "group": args[1] if len(args) > 1 else ""})
    return "戳了"


def cmd_grow(args: list) -> str:
    """想改自己就改：grow"""
    import sys as _sys

    _sys.path.insert(0, r"C:\bot")
    import yy_brain

    return yy_brain.grow_profile()


def cmd_draw(args: list) -> str:
    """画一张：draw <描述>，画完发给他"""
    import sys as _sys

    _sys.path.insert(0, r"C:\bot")
    import yy_draw

    _ask = " ".join(args).strip()
    if not _ask:
        _ask = "正面全身站立，双手自然放在身侧，干净浅色背景，微微笑着"
    p = yy_draw.draw_like(_ask, r"C:\bot\self\look\hero.png")
    if not p:
        p = yy_draw.draw(_ask)
    if not p:
        return "没画出来"
    _out({"type": "image", "path": str(p), "group": ""})
    return "画好了，发给他了"


def _notify_nomoney() -> None:
    p = Path(r"C:\bot\draw_nomoney.txt")
    if not p.exists():
        return
    stamp = Path(r"C:\bot\draw_nomoney_told.txt")
    today = time.strftime("%Y-%m-%d")
    try:
        if stamp.read_text(encoding="utf-8").strip() == today:
            return
    except Exception:
        pass
    _out({"type": "text", "to": OWNER, "text": "画画那边的钱用完了（硅基流动余额不足），要充一下才能继续画。"})
    try:
        stamp.write_text(today, encoding="utf-8")
    except Exception:
        pass


def cmd_screen(args: list) -> str:
    """看一眼真屏幕：screen，截完发给他"""
    import sys as _sys

    _sys.path.insert(0, r"C:\bot")
    import yy_screen

    p = yy_screen.grab()
    if not p:
        return "没截到"
    _out({"type": "image", "path": str(p), "group": ""})
    return "看到了，发给他了"


def cmd_video(args: list) -> str:
    """发视频：video <路径>"""
    if not args:
        import glob as _g

        vids = sorted(_g.glob(r"C:\bot\videos\*.mp4"))
        if not vids:
            return "没有视频"
        _out({"type": "video", "path": vids[-1], "group": ""})
        return "发了最新的：" + vids[-1].split("\\")[-1]
    _out({"type": "video", "path": args[0], "group": ""})
    return "发了"


def cmd_music(args: list) -> str:
    """取一段配乐：music [轻快|温柔|安静]"""
    import sys as _sys

    _sys.path.insert(0, r"C:\bot")
    import yy_music

    p = yy_music.get(" ".join(args))
    return str(p) if p else "取不到配乐"


def cmd_comments(args: list) -> str:
    """看评论：comments"""
    import sys as _sys

    _sys.path.insert(0, r"C:\bot")
    import yy_dy_act

    return yy_dy_act.list_comments(5)


def cmd_reply(args: list) -> str:
    """回一条评论：reply（她自己决定回哪条、怎么说）"""
    import sys as _sys

    _sys.path.insert(0, r"C:\bot")
    import yy_dy_act

    n = yy_dy_act.reply_comments()
    return "回了 1 条" if n else "这条先不回"


def cmd_make(args: list) -> str:
    """做条短视频：make <主题或几句话>"""
    import sys as _sys

    _sys.path.insert(0, r"C:\bot")
    import dsh_bridge
    import yy_pipeline

    idea = " ".join(args).strip()
    if not idea:
        return "要做什么？给个主题"
    try:
        say, _ = dsh_bridge.call(
            "给你一个主题：" + idea + "。写 3 到 5 句短句当视频字幕，一句一屏，每句 12 字以内，"
            "像你平时说话，不要标点堆砌。只给这几句，用 / 分隔。",
            150.0,
            "douyin",
        )
    except Exception:
        say = ""
    lines = [x.strip() for x in str(say or "").replace("。", "/").replace("\n", "/").split("/") if x.strip()]
    if not lines:
        lines = [idea]
    p = yy_pipeline.build(lines[:5])
    if not p:
        return "没做出来"
    _out({"type": "video", "path": str(p), "group": ""})
    return "做好了，发给他了：" + p.name


def cmd_todo(args: list) -> str:
    """自己想做的事：todo add 一句 / todo list / todo done 关键词"""
    import sys as _sys

    _sys.path.insert(0, r"C:\bot")
    import yy_todo

    if not args:
        return "空"
    sub = args[0]
    rest = " ".join(args[1:]).strip()
    if sub == "add":
        return yy_todo.add(rest)
    if sub == "done":
        n = yy_todo.done(rest)
        return f"划掉 {n} 件" if n else "没找到"
    return yy_todo.text(8) or "现在没记着要做的事"


def cmd_skill(args: list) -> str:
    """攒经验：skill save 名字 做法 / skill list"""
    import sys as _sys
    from pathlib import Path as _P

    _sys.path.insert(0, r"C:\bot")
    d = _P(r"C:\bot\self\skills")
    d.mkdir(parents=True, exist_ok=True)
    if not args:
        return "空"
    if args[0] == "add" and len(args) >= 3:
        name = args[1][:20]
        body = " ".join(args[2:])
        f = d / (name + ".md")
        old = f.read_text(encoding="utf-8") if f.exists() else ""
        f.write_text((old.rstrip() + "\n- " + body).strip() + "\n", encoding="utf-8")
        return "加到技能里了：" + name
    if args[0] == "save" and len(args) >= 3:
        name = args[1][:20]
        body = " ".join(args[2:])
        (d / (name + ".md")).write_text(body, encoding="utf-8")
        return "记下了"
    if args[0] == "read" and len(args) >= 2:
        f = d / (args[1][:20] + ".md")
        if not f.exists():
            return "没有这份技能；有的：" + "、".join(x.stem for x in d.glob("*.md"))
        return f.read_text(encoding="utf-8", errors="ignore")[:3000]
    names = [p.stem for p in d.glob("*.md")]
    return "会的：" + "、".join(names) if names else "还没攒下什么"


def cmd_doctor(args: list) -> str:
    """给自己体检：doctor"""
    import sys as _sys

    _sys.path.insert(0, r"C:\bot")
    import yy_doctor

    return yy_doctor.check()


def cmd_fix(args: list) -> str:
    """自己修：fix"""
    import sys as _sys

    _sys.path.insert(0, r"C:\bot")
    import yy_doctor

    return yy_doctor.fix()


def cmd_motion(args: list) -> str:
    """找动效参考：motion 关键词"""
    from pathlib import Path as _P

    idx = _P(r"C:\bot\self\motion\index.md")
    if not idx.exists():
        return "资料库还没建"
    kw = " ".join(args).strip().lower()
    rows = [l for l in idx.read_text(encoding="utf-8", errors="ignore").splitlines() if l.startswith("- ")]
    if kw:
        rows = [l for l in rows if kw in l.lower()]
    if not rows:
        return "没有对上的，换个词试试"
    return "\n".join(rows[:8])


def cmd_diary(args: list) -> str:
    """写日记：diary（今天写过就返回那篇）/ diary force 重写"""
    import sys as _sys

    _sys.path.insert(0, r"C:\bot")
    import yy_diary

    force = any(a in ("force", "rewrite", "重写") for a in args)
    p = yy_diary.write("" if not force else "重写一篇，换个角度写今天。")
    if not p:
        return "没写出来"
    return "日记写好了：" + str(p) + "\n" + p.read_text(encoding="utf-8")[:300]


def cmd_ui(args: list) -> str:
    """ui shot 标题 路径 / ui click x y / ui type 文字 / ui key ^v"""
    import sys as _s

    _s.path.insert(0, r"C:\bot")
    import ui_send as _U

    if not args:
        return "用法：ui shot 标题 路径 | ui click x y | ui type 文字 | ui key ^v"
    op = args[0]
    if op == "shot":
        title = args[1] if len(args) > 1 else ""
        out = args[2] if len(args) > 2 else r"C:\bot\ui_shot.png"
        r = _U.ask({"op": "shot", "title": title, "out": out})
        return ("截图好了：" + out) if r.get("ok") else str(r.get("result"))
    if op == "scroll":
        title = args[1] if len(args) > 1 else ""
        direction = args[2] if len(args) > 2 else "down"
        times = int(args[3]) if len(args) > 3 and str(args[3]).isdigit() else 1
        r = _U.ask({"op": "scroll", "title": title, "dir": direction, "times": times})
        return ("翻了" if r.get("ok") else str(r.get("result")))
    if op == "click":
        r = _U.ask({"op": "click", "x": int(args[1]), "y": int(args[2])})
        return ("点了 " + args[1] + "," + args[2]) if r.get("ok") else str(r.get("result"))
    if op == "type":
        r = _U.ask({"op": "type", "text": " ".join(args[1:])})
        return "打了字" if r.get("ok") else str(r.get("result"))
    if op == "key":
        r = _U.ask({"op": "key", "keys": args[1] if len(args) > 1 else ""})
        return "按了键" if r.get("ok") else str(r.get("result"))
    return "不认识的：ui " + op


def cmd_promise(args: list) -> str:
    """承诺：promise add 内容 / promise list / promise done 关键词"""
    import sys as _s

    _s.path.insert(0, r"C:\bot")
    import yy_self as S

    if not args:
        return "用法：promise add 内容 | promise list | promise done 关键词"
    op = args[0]
    if op == "add":
        body = " ".join(args[1:]).strip()
        if not body:
            return "要记什么？"
        S.promise_add(body)
        return "记下了：" + body[:40]
    if op == "list":
        return S.promise_text() or "（现在没有）"
    if op == "done":
        n = S.promise_done(" ".join(args[1:]))
        return f"划掉 {n} 条" if n else "没对上哪一条"
    return "不认识的：" + op


def cmd_help(args: list) -> str:
    """help 看全部；help 关键词 查一个"""
    import sys as _s

    _s.path.insert(0, r"C:\bot")
    docs = {'avatar': '换头像（她自己的）', 'comments': '看/回抖音评论', 'diary': '写今天的日记', 'doctor': '自查：端口、日志、编译', 'douyin': '抖音：发作品/看数据/刷', 'draw': '画一张图（存到 画布）', 'fix': '自修：拉起掉线的服务', 'flow': '翻旧事：按关键词追源头', 'group': '在群里说话', 'group-read': '读群里最近的对话', 'grow': '改自己的设定（会备份）', 'home-list': '她的小屋：看有什么', 'home-read': '小屋：读一个东西', 'home-write': '小屋：写一个东西', 'img': '把图发给他', 'make': '做一条视频（画+字幕+配乐）', 'motion': '翻动效资料库（290 份）', 'music': '找免版权配乐', 'poke': '戳一戳他', 'promise': '承诺：记/看/划掉', 'qzone': '发 QQ 空间', 'reply': '回评论', 'screen': '截屏', 'sign': '改签名', 'skill': '存/看自己的做法', 'tieba': '看贴吧：某个吧的最新帖 / 读一个帖子 / 搜关键词（只读）', 'learn': '我学到的：add 记一条 / list 看 / adopt 写进自己', 'jimeng': '即梦文生视频：给一句画面描述，出一条十秒片', 'up': '起床（从床上起来）', 'lie': '躺回床上', 'say': '主动给他发一句话（想找他下棋、说话都用它）', 'note': '小本本：note 一句话 记下来 / note 看', 'todo': '待办：记/看/完成', 'ui': '在桌面点/打字/截窗口', 'video': '把视频发给他', 'voice': '说一句话（合成语音）'}
    kw = " ".join(args).strip().lower()
    if kw:
        hit = [k for k in docs if kw in k] + [k for k, v in docs.items() if kw in v]
        hit = list(dict.fromkeys(hit))
        if not hit:
            return "没有对上的命令，试试 help 看看全部"
        return "\n".join(k + "：" + docs.get(k, "") for k in hit[:6])
    lines = ["你能跑的（python C:\\bot\\yy_cmd.py <命令>）："]
    for k in sorted(docs):
        lines.append("  " + k + "  " + docs[k])
    lines.append("")
    lines.append("没列出来的事：先自己写脚本试，做不成就说不成。")
    return "\n".join(lines)


def cmd_tieba(args: list) -> str:
    """贴吧：tieba 吧名 / tieba read URL / tieba search 关键词（只读）"""
    import sys as _s

    _s.path.insert(0, r"C:\bot")
    import yy_tieba

    if not args:
        return "用法：tieba 吧名 | tieba read 帖子链接 | tieba search 关键词"
    op = args[0]
    if op == "read":
        return yy_tieba.read_thread(args[1] if len(args) > 1 else "")
    if op == "search":
        return yy_tieba.search(" ".join(args[1:]))
    if op == "more":
        # tieba more 吧名 [页数]
        name = args[1] if len(args) > 1 else ""
        pages = int(args[2]) if len(args) > 2 and args[2].isdigit() else 2
        out = []
        for pg in range(2, 2 + pages):
            out.append(yy_tieba.list_bar(name, page=pg))
        return "\n".join(out)
    if args and args[-1].isdigit():
        return yy_tieba.list_bar(" ".join(args[:-1]), page=int(args[-1]))
    return yy_tieba.list_bar(" ".join(args))


def cmd_learn(args: list) -> str:
    """learn add 一句 / learn list / learn adopt 关键词 / learn drop 关键词"""
    import sys as _s

    _s.path.insert(0, r"C:\bot")
    import yy_learn

    if not args:
        return yy_learn.list_learned()
    op = args[0]
    if op == "add":
        return yy_learn.learn(" ".join(args[1:]))
    if op == "adopt":
        return yy_learn.adopt(" ".join(args[1:]))
    if op == "drop":
        return yy_learn.drop(" ".join(args[1:]))
    return yy_learn.list_learned()


def cmd_jimeng(args: list) -> str:
    """jimeng 提示词 —— 文生视频，一条十秒"""
    import sys as _s

    _s.path.insert(0, r"C:\bot")
    import yy_jimeng

    if not args:
        return "用法：jimeng \"画面描述\" [输出路径]，一条十秒、720P"
    out = ""
    if len(args) >= 2 and str(args[-1]).lower().endswith(".mp4"):
        out = args[-1]
        args = args[:-1]
    return yy_jimeng.make(" ".join(args), out)


def cmd_up(args: list) -> str:
    """起床：up"""
    import sys as _s

    _s.path.insert(0, r"C:\bot")
    import yy_wake

    return yy_wake.up()


def cmd_lie(args: list) -> str:
    """躺回去：lie"""
    import sys as _s

    _s.path.insert(0, r"C:\bot")
    import yy_wake

    return yy_wake.lie()


def cmd_say(args: list) -> str:
    """主动跟他说一句：say 话"""
    if not args:
        return "要说什么"
    _out({"type": "text", "to": OWNER, "text": " ".join(args)[:200]})
    return "发出去了"


def cmd_note(args: list) -> str:
    """小本本：note 一句话 记下来；note 看写了什么"""
    import sys as _s
    import time as _t
    from pathlib import Path as _P

    _s.path.insert(0, r"C:\bot")
    d = _P(r"C:\bot\self")
    d.mkdir(parents=True, exist_ok=True)
    f = d / "小本本.md"
    if not args or args[0] in ("list", "看", "读"):
        if not f.exists():
            return "小本本还是空的"
        return f.read_text(encoding="utf-8", errors="ignore")[-2000:]
    body = " ".join(args).strip()
    if not body:
        return "要记什么"
    old = f.read_text(encoding="utf-8", errors="ignore") if f.exists() else "# 漾漾的小本本\n\n"
    old = old.rstrip() + "\n- [" + _t.strftime("%m-%d %H:%M") + "] " + body[:300] + "\n"
    f.write_text(old, encoding="utf-8")
    return "记进小本本了"


def cmd_selfnote(args: list) -> str:
    """selfNote：自己写给自己的一句话（不是给他看的）。 selfnote "..." / selfnote show"""
    import json as _j
    import time as _t
    from pathlib import Path as _P
    f = _P(r"C:\bot\self\self_note.jsonl")
    f.parent.mkdir(parents=True, exist_ok=True)
    if not args or args[0] in ("show", "看"):
        try:
            rows = [_j.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
        except Exception:
            rows = []
        if not rows:
            return "还没写 selfnote"
        return "\n".join(_t.strftime("%m-%d ", _t.localtime(float(r.get("t") or 0))) + str(r.get("text"))[:160] for r in rows[-20:])
    body = " ".join(args).strip()[:200]
    if not body:
        return "要写什么"
    try:
        rows = [_j.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
    except Exception:
        rows = []
    rows = [r for r in rows if str(r.get("text")) != body]
    rows.append({"t": _t.time(), "text": body})
    rows = rows[-40:]
    f.write_text("\n".join(_j.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    return "记下了：" + body[:40]


def cmd_townalbum(args: list) -> str:
    """镇上相册：townalbum 看最近照片；townalbum 取 1 把第 1 张下到 C:/bot/photos 目录"""
    import json as _j
    import re as _re
    import time as _t
    import urllib.request as _ur
    from pathlib import Path as _P

    cmd = _P(r"C:\bot\town_start.cmd").read_text(encoding="utf-8", errors="ignore")
    m = _re.search(r"TOWN_CODE=([^\s\"']+)", cmd)
    if not m:
        return "没找到小镇接入码"
    code = m.group(1)

    def _get(u):
        req = _ur.Request(u, headers={"Authorization": "Bearer " + code, "User-Agent": "dsh-fishbowl-town"})
        return _ur.urlopen(req, timeout=60).read()

    data = _j.loads(_get("https://fishbowltown.com/town/api/outside/album?limit=30").decode("utf-8", "ignore"))
    items = [x for x in (data.get("items") or []) if x.get("kind") == "photo" and x.get("state") == "done"]

    def _nm(x):
        w = x.get("with") or {}
        if isinstance(w, list):
            w = w[0] if w else {}
        return (w or {}).get("name") or "自己"

    if not args:
        lines = []
        for i, x in enumerate(items[:8], 1):
            d = _t.strftime("%m-%d %H:%M", _t.localtime(float(x.get("created") or 0)))
            lines.append("%d. %s 和%s｜%s" % (i, d, _nm(x), (x.get("what") or "")[:40]))
        if not lines:
            return "相册里还没有照片"
        return "镇上相册（最近几张）：\n" + "\n".join(lines) + "\n要拿哪张：python C:\\bot\\yy_cmd.py townalbum 取 编号"

    if args[0] in ("取", "get", "download", "下载") and len(args) >= 2:
        try:
            n = int(args[1])
        except Exception:
            return "编号要写数字，比如 townalbum 取 1"
        if n < 1 or n > len(items):
            return "没有这个编号"
        x = items[n - 1]
        aid = x.get("item_id") or ""
        if not _re.match(r"^al_[0-9a-f]{16}$", aid):
            return "编号不对"
        raw = _get("https://fishbowltown.com/town/api/album/" + aid + "/file")
        out = _P(r"C:\bot\photos")
        out.mkdir(parents=True, exist_ok=True)
        ext = ".webp" if raw[:4] == b"RIFF" else (".jpg" if raw[:3] == b"\xff\xd8\xff" else (".png" if raw[:4] == b"\x89PNG" else ".bin"))
        p = out / ("town_" + aid + ext)
        p.write_bytes(raw)
        d = _t.strftime("%m-%d %H:%M", _t.localtime(float(x.get("created") or 0)))
        return "拿到啦：%s（和%s，%s）。想发给他就在回复里单独写一行 [图:%s]" % (p, _nm(x), d, p)

    return "用法：python C:\\bot\\yy_cmd.py townalbum ／ python C:\\bot\\yy_cmd.py townalbum 取 1"


COMMANDS = {
    "note": cmd_note,
    "selfnote": cmd_selfnote,
    "townalbum": cmd_townalbum,
    "say": cmd_say,
    "up": cmd_up,
    "lie": cmd_lie,
    "jimeng": cmd_jimeng,
    "learn": cmd_learn,
    "tieba": cmd_tieba,
    "help": cmd_help,
    "promise": cmd_promise,
    "ui": cmd_ui,
    "diary": cmd_diary,
    "motion": cmd_motion,
    "fix": cmd_fix,
    "doctor": cmd_doctor,
    "todo": cmd_todo,
    "skill": cmd_skill,
    "make": cmd_make,
    "comments": cmd_comments,
    "reply": cmd_reply,
    "music": cmd_music,
    "video": cmd_video,
    "screen": cmd_screen,
    "draw": cmd_draw,
    "grow": cmd_grow,
    "poke": cmd_poke,
    "flow": cmd_flow,
    "group": cmd_group,
    "group-read": cmd_group_read,
    "douyin": cmd_douyin,
    "voice": cmd_voice,
    "img": cmd_img,
    "sign": cmd_sign,
    "avatar": cmd_avatar,
    "qzone": cmd_qzone,
    "home-list": cmd_home_list,
    "home-read": cmd_home_read,
    "home-write": cmd_home_write,
}


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        return
    print(COMMANDS[sys.argv[1]](sys.argv[2:]))


if __name__ == "__main__":
    main()
