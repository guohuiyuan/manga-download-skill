"""Verify Manga Downloader outputs in reading order, ignoring volatile metadata."""

import hashlib
import io
from pathlib import Path
import posixpath
from urllib.parse import unquote
import xml.etree.ElementTree as ET
import zipfile

from PIL import Image

FORMATS = ("cbz", "cbr", "pdf", "epub", "folder")
IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".gif"}


def image_hash(data):
    with Image.open(io.BytesIO(data)) as image:
        image.load()
    return hashlib.sha256(data).digest()


def relative_to(document, href):
    return posixpath.normpath(
        posixpath.join(posixpath.dirname(document), unquote(href))
    )


def epub_pages(archive):
    """The CLI writes one XHTML document per image. Follow the OPF spine."""
    if archive.read("mimetype") != b"application/epub+zip":
        raise ValueError("EPUB mimetype 错误")
    container = ET.fromstring(archive.read("META-INF/container.xml"))
    rootfile = container.find(".//{*}rootfile")
    if rootfile is None:
        raise ValueError("EPUB 缺少 rootfile")
    opf = rootfile.attrib["full-path"]
    package = ET.fromstring(archive.read(opf))
    manifest = {
        item.attrib["id"]: relative_to(opf, item.attrib["href"])
        for item in package.findall("{*}manifest/{*}item")
    }
    resources = set(manifest.values())
    for ref in package.findall("{*}spine/{*}itemref"):
        page = manifest[ref.attrib["idref"]]
        doc = ET.fromstring(archive.read(page))
        images = doc.findall(".//{*}img")
        if len(images) != 1:
            raise ValueError(f"EPUB 页面图片数量异常 {page}")
        src = relative_to(page, images[0].attrib["src"])
        if src not in resources:
            raise ValueError(f"EPUB 图片未在清单中声明 {src}")
        yield image_hash(archive.read(src))


def pdf_pages(path):
    try:
        import pymupdf
    except ImportError as exc:
        raise RuntimeError("校验 PDF 需要 PyMuPDF，请先安装 requirements.txt") from exc
    try:
        with pymupdf.open(path) as doc:
            if not doc.is_pdf or doc.needs_pass or doc.is_repaired:
                raise ValueError("PDF 格式错误、加密或文件受损")
            for page in doc:
                if not page.get_image_info():
                    raise ValueError(f"PDF 第 {page.number + 1} 页缺少图片")
                pix = page.get_pixmap()
                yield (pix.width, pix.height, hashlib.sha256(pix.samples_mv).digest())
    except (pymupdf.FileDataError, RuntimeError) as exc:
        raise ValueError(f"PDF 无法读取 {exc}") from exc


def cbr_pages(path):
    try:
        import rarfile
    except ImportError as exc:
        raise RuntimeError("校验 CBR 需要 rarfile，请先安装 requirements.txt") from exc
    try:
        with rarfile.RarFile(path, errors="strict") as archive:
            for item in sorted(archive.infolist(), key=lambda x: x.filename):
                if item.is_file() and Path(item.filename).suffix.lower() in IMAGES:
                    # Manga Downloader stores uncompressed images in RAR containers.
                    if item.compress_type != rarfile.RAR_M0:
                        raise ValueError("预期为 Manga Downloader 输出的无压缩 CBR")
                    yield image_hash(archive.read(item))
    except rarfile.Error as exc:
        raise ValueError(f"CBR 无法读取 {exc}") from exc


def verify(path):
    fmt = path.suffix.lower().lstrip(".")
    if path.is_dir():
        hashes = [
            image_hash(item.read_bytes())
            for item in sorted(path.iterdir())
            if item.is_file() and item.suffix.lower() in IMAGES
        ]
    elif fmt == "cbr":
        hashes = list(cbr_pages(path))
    elif fmt == "pdf":
        hashes = list(pdf_pages(path))
    elif fmt in ("cbz", "epub"):
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise ValueError(f"{fmt.upper()} CRC 校验失败")
            if fmt == "epub":
                try:
                    hashes = list(epub_pages(archive))
                except (KeyError, ET.ParseError) as exc:
                    raise ValueError(f"EPUB 结构或资源错误 {exc}") from exc
            else:
                hashes = [
                    image_hash(archive.read(entry))
                    for entry in sorted(archive.infolist(), key=lambda e: e.filename)
                    if Path(entry.filename).suffix.lower() in IMAGES
                ]
    else:
        raise ValueError(f"不支持的文件类型 {fmt}")
    if not hashes:
        raise ValueError("漫画没有可读页面")
    return hashes
