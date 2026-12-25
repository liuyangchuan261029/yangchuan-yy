"""给 yy_cmd 加抖音命令：她自己刷、评论、回评论、私信、分享、发作品。"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

BASE = Path(r"C:\bot")
NODE = r"C:\deepseek\resources\runtime\primary-runtime\dependencies\node\bin\node.exe"
ROOT = Path(r"C:\Users\user\.dsh\profiles\her\node_modules\dsh-douyin-watch")
sys.path.insert(0, str(BASE))


def _tool(script: str, args: list, timeout: float = 180.0) -> str:
    try:
        p = subprocess.run([NODE, str(ROOT / "tools" / script)] + args,
                           capture_output=True, timeout=timeout, cwd=str(ROOT))
        return ((p.stdout or b"").decode("utf-8", "ignore") or "")[-1500:]
    except Exception as exc:
        return f"失败 {type(exc).__name__}"


def feed() -> str:
    return _tool("feed-pick.mjs", ["--limit", "5"], 120)


def look(url: str) -> str:
    import yy_look

    return yy_look.feed() if not url else __import__("asyncio").run(yy_look.read_url(url))


def comment(aweme: str, text: str, reply_cid: str = "") -> str:
    args = ["--aweme", aweme, "--text", text]
    if reply_cid:
        args += ["--reply", reply_cid]
    return _tool("comment-api.mjs", args)


def dm(text: str, peer: str = "爸爸") -> str:
    return _tool("im-send.mjs", ["--to", peer, "--text", text], 150)


def dm_read(peer: str = "爸爸") -> str:
    return _tool("im-send.mjs", ["--to", peer, "--read"], 150)


def share(aweme: str, peer: str = "爸爸") -> str:
    return _tool("card-share.mjs", [aweme, peer])


def my_comments(aweme: str = "") -> str:
    args = ["--limit", "5"]
    if aweme:
        args = ["--aweme", aweme] + args
    return _tool("work-comments.mjs", args)


def publish(video: str, text: str) -> str:
    try:
        import yy_qzone  # noqa: F401  保证端口检查逻辑可用
        import yy_dy_pub

        res = __import__("asyncio").run(yy_dy_pub.publish(Path(video), text[:200], "公开", True))
        return "发出去了" if res.get("ok") else f"没发成：{str(res)[:100]}"
    except Exception as exc:
        return f"发作品失败 {type(exc).__name__}: {exc}"


def main() -> None:
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return
    cmd = args[0]
    rest = args[1:]
    if cmd == "feed":
        print(feed())
    elif cmd == "look":
        print(look(rest[0] if rest else ""))
    elif cmd == "comment":
        print(comment(rest[0], " ".join(rest[1:])))
    elif cmd == "reply":
        print(comment(rest[0], " ".join(rest[2:]), reply_cid=rest[1]))
    elif cmd == "dm":
        print(dm(" ".join(rest)))
    elif cmd == "dm-read":
        print(dm_read())
    elif cmd == "share":
        print(share(rest[0]))
    elif cmd == "my-comments":
        print(my_comments(rest[0] if rest else ""))
    elif cmd == "watch":
        import yy_watch

        print(yy_watch.watch(rest[0] if rest else ""))
    elif cmd == "post":
        print(publish(rest[0], " ".join(rest[1:])))
    else:
        print("不认识的命令：" + cmd)


if __name__ == "__main__":
    main()
