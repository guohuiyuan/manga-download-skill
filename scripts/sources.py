"""Resolve titles lazily. Only the downloader decides whether a series is usable."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unicodedata
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

DEFAULT_API = Path.home() / "code" / "aiwork" / "comic_downloader"


def log(message):
    print(message, file=sys.stderr, flush=True)


def key(value):
    return "".join(
        c for c in unicodedata.normalize("NFKC", value).casefold() if c.isalnum()
    )


def run_json(command, timeout, cwd=None):
    result = subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        timeout=timeout,
        env={**os.environ, "PYTHONUTF8": "1"},
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode:
        raise ValueError(
            (result.stderr or result.stdout).strip()[-350:]
            or f"exit {result.returncode}"
        )
    data = json.loads(result.stdout)
    if not isinstance(data, dict) or data.get("ok") is False:
        raise ValueError("接口未返回有效结果")
    return data


def local(title, root):
    script = root / "main.py"
    if not script.is_file():
        raise ValueError(f"找不到 {script}")
    venv = root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if venv.exists():
        prefix = [str(venv)]
    elif shutil.which("uv"):
        prefix = ["uv", "run", "--frozen", "python"]
    else:
        prefix = [sys.executable]
    result = run_json([*prefix, "main.py", "agent", "search", "--", title], 150, root)
    failed = [
        row["source"]
        for row in result.get("sources", [])
        if row.get("status") != "success"
    ]
    if failed:
        log("未返回有效结果的部分本地源 " + ", ".join(failed))
    for row in result["results"]:
        if key(row["name"]) == key(title):
            yield row["url"]


def get(endpoint, **params):
    req = Request(
        endpoint + "?" + urlencode(params), headers={"User-Agent": "Mozilla/5.0"}
    )
    with urlopen(req, timeout=12) as response:
        return response.read(2_000_000)


# Automatic web discovery only follows known series paths. Other sites can be
# supplied explicitly after checking the result in a browser.
SERIES = re.compile(
    r"https://(?:www\.)?(?:mangapill\.com/manga/\d+/[\w-]+|"
    r"mangadex\.org/title/[\da-f-]{36}(?:/[\w-]+)?|mangafire\.to/manga/[\w.-]+|"
    r"mangahere\.cc/manga/[\w-]+|mangakatana\.com/manga/[\w.-]+|"
    r"manhua\.zaimanhua\.com/details/\d+|weebcentral\.com/series/[\w-]+/[\w-]+)/?",
    re.I,
)


def bing(title):
    content = get("https://www.bing.com/search", format="rss", q=f'"{title}" manga')
    for item in ElementTree.fromstring(content).findall(".//item"):
        url = item.findtext("link", "").split("?")[0].split("#")[0]
        if SERIES.fullmatch(url):
            yield url


def mangapill(title):
    html = get("https://mangapill.com/search", q=title).decode("utf-8")
    for path in re.findall(r'href="(/manga/\d+/[\w-]+)"', html):
        if key(path.rsplit("/", 1)[1]) == key(title):
            yield "https://mangapill.com" + path


def candidates(titles, root, url=None):
    if url:
        yield "url", url
        return
    seen = set()
    for name, search, queries in [
        ("comic_downloader", lambda q: local(q, root), titles[:1]),
        ("Bing", bing, titles),
        ("MangaPill", mangapill, titles),
    ]:
        for title in queries:
            log(f"[{name}] {title}")
            try:
                for link in search(title):
                    parsed = urlsplit(link)
                    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                        continue
                    if link.rstrip("/") not in seen:
                        seen.add(link.rstrip("/"))
                        yield name, link
            except (
                OSError,
                ValueError,
                KeyError,
                TypeError,
                ElementTree.ParseError,
                subprocess.TimeoutExpired,
            ) as exc:
                log(f"[{name}] {exc}")
