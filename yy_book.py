"""她自己找书、下到 C 盘、读一段。"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

BASE = Path(r"C:\bot")
BOOKS = BASE / "books"
PROGRESS = BOOKS / "progress.json"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"}


def _get(url: str, timeout: float = 40.0) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def search(topic: str = "") -> list:
    q = urllib.parse.quote(topic)
    url = f"https://gutendex.com/books?languages=zh&search={q}" if topic else "https://gutendex.com/books?languages=zh"
    try:
        d = json.loads(_get(url, 30))
        return d.get("results") or []
    except Exception:
        return []


def _epub_to_text(data: bytes, dst: Path) -> str:
    tmp = dst.with_suffix(".epub")
    tmp.write_bytes(data)
    parts = []
    try:
        with zipfile.ZipFile(tmp) as z:
            for name in sorted(z.namelist()):
                if name.lower().endswith((".html", ".xhtml", ".htm")):
                    raw = z.read(name).decode("utf-8", "ignore")
                    raw = re.sub(r"(?is)<(script|style).*?</\1>", "", raw)
                    raw = re.sub(r"(?s)<[^>]+>", "\n", raw)
                    raw = re.sub(r"\n{2,}", "\n", raw)
                    parts.append(raw)
    except Exception:
        pass
    text = "\n".join(parts).strip()
    dst.write_text(text, encoding="utf-8")
    return text


def all_zh(page: int = 1) -> list:
    try:
        d = json.loads(_get(f"https://gutendex.com/books?languages=zh&page={page}", 30))
        return d.get("results") or []
    except Exception:
        return []


def fetch(topic: str = "") -> str:
    BOOKS.mkdir(parents=True, exist_ok=True)
    results = search(topic)
    if not results:
        # 中文库搜不到就随便挑一本（她本来也是"随便看看"）
        import random
        pool = all_zh(1) + all_zh(2)
        random.shuffle(pool)
        results = pool
    if not results:
        return "没找到能下的书"
    for book in results[:4]:
        title = str(book.get("title") or "book")[:30]
        safe = re.sub(r"[^\w\u4e00-\u9fa5-]", "_", title)[:20] or "book"
        txt_path = BOOKS / f"{safe}.txt"
        if txt_path.exists():
            return f"这本已经在下头了：{title}"
        formats = book.get("formats") or {}
        epub = next((v for k, v in formats.items() if "epub" in str(k)), "")
        plain = next((v for k, v in formats.items() if str(k).startswith("text/plain")), "")
        html = next((v for k, v in formats.items() if "text/html" in str(k)), "")
        try:
            if plain:
                data = _get(plain, 60)
                txt_path.write_text(data.decode("utf-8", "ignore"), encoding="utf-8")
            elif epub:
                _epub_to_text(_get(epub, 90), txt_path)
            elif html:
                raw = _get(html, 60).decode("utf-8", "ignore")
                raw = re.sub(r"(?is)<(script|style).*?</\1>", "", raw)
                raw = re.sub(r"(?s)<[^>]+>", "\n", raw)
                txt_path.write_text(re.sub(r"\n{2,}", "\n", raw), encoding="utf-8")
            else:
                continue
        except Exception:
            continue
        if txt_path.exists() and txt_path.stat().st_size > 2000:
            return f"下好了：{title}（{txt_path.name}）"
    return "几本都没下成"


def pick_book() -> str:
    BOOKS.mkdir(parents=True, exist_ok=True)
    files = sorted(BOOKS.glob("*.txt"))
    return str(files[0]) if files else ""


def read_chunk(chars: int = 1800) -> str:
    """接着上次读，读一段，返回文字。"""
    path = pick_book()
    if not path:
        return ""
    prog = {}
    try:
        prog = json.loads(PROGRESS.read_text(encoding="utf-8")) or {}
    except Exception:
        prog = {}
    pos = int(prog.get(path) or 0)
    try:
        text = Path(path).read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""
    # 去掉版权/英文头，找第一段中文正文
    if pos == 0:
        m = re.search(r"[\u4e00-\u9fa5]{20,}", text)
        if m:
            pos = m.start()
    chunk = text[pos : pos + chars]
    prog[path] = pos + chars
    try:
        PROGRESS.write_text(json.dumps(prog, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass
    return "《" + Path(path).stem + "》\n" + chunk.strip()


def main() -> None:
    args = sys.argv[1:]
    if not args:
        print("用法：fetch [关键词] / read")
    elif args[0] == "fetch":
        print(fetch(" ".join(args[1:])))
    elif args[0] == "read":
        print(read_chunk())


if __name__ == "__main__":
    main()
