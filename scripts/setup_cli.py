"""Install the pinned portable Windows x64 CLI into the user's cache."""

import hashlib
import io
import os
from pathlib import Path
import platform
import tempfile
import urllib.request
import zipfile

VERSION = "v28.2.0"
PACKAGE = f"manga-downloader-{VERSION}-windows-amd64.zip"
RELEASE = f"https://github.com/elboletaire/manga-downloader/releases/download/{VERSION}"
SHA256 = "d9f7b8f4148e36c664b69276d7094f345f2604ed56c7033251c101de05d29ff4"
CACHE = (
    Path(os.getenv("LOCALAPPDATA") or Path.home() / ".cache") / "manga-download-skill"
)
EXE = CACHE / VERSION / "manga-downloader.exe"


def install(data):
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("CLI 压缩包 SHA-256 不匹配")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        binary = archive.read(EXE.name)
    EXE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=EXE.parent) as temp:
        path = Path(temp) / EXE.name
        path.write_bytes(binary)
        path.replace(EXE)
    return EXE


if __name__ == "__main__":
    if os.name != "nt" or platform.machine().lower() not in {"amd64", "x86_64"}:
        raise SystemExit("请安装对应平台的官方 CLI 并设置 MANGA_DOWNLOADER。")
    with urllib.request.urlopen(f"{RELEASE}/{PACKAGE}", timeout=90) as response:
        print(install(response.read()))
