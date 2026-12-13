"""Find one series or download one explicitly numbered chapter."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.parse import urlsplit
import zipfile

from formats import FORMATS, verify
from setup_cli import EXE
from sources import DEFAULT_API, candidates, key, log, run_json


def executable():
    custom = os.environ.get("MANGA_DOWNLOADER")
    cli = shutil.which(custom or "manga-downloader")
    if not cli and not custom and EXE.is_file():
        cli = str(EXE)
    if not cli:
        raise ValueError(
            "找不到 Manga Downloader CLI。请运行 scripts/setup_cli.py 或设置 MANGA_DOWNLOADER"
        )
    return cli


def save(cli, url, number, flags, directory, fmt="cbz"):
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        command = [
            cli,
            "--format",
            "raw" if fmt == "folder" else fmt,
            "--output-dir",
            temp,
            *flags,
            url,
            str(number),
        ]
        proc = subprocess.run(
            command,
            capture_output=True,
            timeout=600,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode:
            raise ValueError((proc.stderr or proc.stdout).strip()[-400:] or "下载失败")
        files = [
            p
            for p in Path(temp).iterdir()
            if (
                p.is_dir()
                if fmt == "folder"
                else p.is_file() and p.suffix.lower() == f".{fmt}"
            )
        ]
        if len(files) != 1:
            raise ValueError(f"预期得到一个 {fmt.upper()} 文件，实际为 {len(files)} 个")
        output = files[0]
        pages = verify(output)
        target = directory / output.name
        try:
            if fmt == "folder":
                if target.exists() or target.is_symlink():
                    raise FileExistsError(target)
                output.rename(target)
            else:
                os.link(output, target)
            status = "downloaded"
        except FileExistsError:
            if (
                target.is_symlink()
                or target.is_dir() != output.is_dir()
                or verify(target) != pages
            ):
                raise FileExistsError(
                    f"同名文件或目录内容不同，已保留原件，请另选输出目录 {target}"
                )
            status = "identical"
        return dict(
            status=status,
            format=fmt,
            path=str(target),
            pages=len(pages),
            bytes=sum(p.stat().st_size for p in target.iterdir() if p.is_file())
            if target.is_dir()
            else target.stat().st_size,
        )


def inspect(book, titles, number, language, url):
    title = book.get("title")
    if not title or (titles and key(title) not in {key(t) for t in titles}):
        raise ValueError(f"标题不符 {title!r}")
    chapters = book.get("chapters") or []
    if not chapters:
        raise ValueError("没有可用章节")
    if number is not None:
        matches = [
            c
            for c in chapters
            if not c.get("unnumbered") and str(c.get("number")) == str(number)
        ]
        if len(matches) != 1 or matches[0].get("locked"):
            raise ValueError(f"第 {number} 话缺失、受限或有多个版本")
        chapters = matches
    langs = sorted({c["language"] for c in chapters if c.get("language")})
    if not langs and urlsplit(url).hostname in {"mangapill.com", "www.mangapill.com"}:
        langs = ["en"]
    if language and langs != [language]:
        raise ValueError(f"无法确认指定语言 {language}，当前为 {langs}")
    return dict(title=title, url=url, languages=langs, count=len(book["chapters"]))


def execute(args):
    cli = executable()
    titles = [t for t in [args.title, *args.alias] if t]
    flags = ["--language", args.language] if args.language else []
    if args.scanlator:
        flags.extend(["--scanlator", args.scanlator])
    for source, url in candidates(titles, args.api.resolve(), args.url):
        log(f"[list] {url}")
        try:
            book = run_json([cli, "list", "--json", *flags, url], 60)
            result = inspect(book, titles, args.chapter, args.language, url)
            result["source"] = source
            if args.chapter is not None:
                result["chapter"] = args.chapter
            if args.download:
                result.update(
                    save(
                        cli,
                        url,
                        args.chapter,
                        flags,
                        args.output.resolve(),
                        args.format,
                    )
                )
            else:
                result["numbers"] = [c.get("number") for c in book["chapters"]]
            return result
        except FileExistsError:
            raise
        except (
            OSError,
            ValueError,
            subprocess.TimeoutExpired,
            zipfile.BadZipFile,
        ) as exc:
            log(f"[跳过] {exc}")
    raise ValueError(
        "未找到可用版本。请用搜索引擎核对别名和作品主页，再传 --alias 或 --url"
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("title", nargs="?", help="作品名，直接提供主页时可省略")
    p.add_argument(
        "--alias", action="append", default=[], help="已核对的其他标题，可重复"
    )
    p.add_argument("--url", help="作品主页，跳过搜索")
    p.add_argument(
        "--api",
        type=Path,
        default=Path(os.getenv("COMIC_DOWNLOADER_ROOT", DEFAULT_API)),
    )
    p.add_argument("--language", help="语言代码，例如 en、zh")
    p.add_argument("--scanlator")
    p.add_argument("--chapter", type=int, help="筛选单话的整数编号")
    p.add_argument("--download", action="store_true", help="实际下载，默认只查目录")
    p.add_argument(
        "-f",
        "--format",
        type=str.lower,
        choices=FORMATS,
        default="cbz",
        help="下载格式，默认 cbz",
    )
    p.add_argument("-o", "--output", type=Path, default=Path.home() / "Downloads")
    args = p.parse_args()
    if not args.url and not (args.title and key(args.title)):
        p.error("需要作品名或 --url")
    if args.url and (
        urlsplit(args.url).scheme not in {"http", "https"}
        or not urlsplit(args.url).hostname
    ):
        p.error("请提供完整的 HTTP(S) 主页")
    if args.download and args.chapter is None:
        p.error("下载必须指定 --chapter")
    if args.chapter is not None and args.chapter < 0:
        p.error("话号不能小于 0")
    try:
        print(json.dumps(execute(args), ensure_ascii=False))
    except (OSError, ValueError, RuntimeError) as exc:
        log(str(exc))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
