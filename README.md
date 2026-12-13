<p align="center">
  <img src="assets/logo.png" width="144" alt="黑猫捧着漫画书，书脊是一枚红色下载箭头">
</p>

<h1 align="center">manga-download-skill</h1>

用书名或漫画主页查目录，调用 [Manga Downloader](https://github.com/elboletaire/manga-downloader) 下载指定章节，保存为 CBZ、CBR、PDF、EPUB 或逐页图片文件夹。可作为 Codex 技能或独立命令行工具使用。

## 本机配置

使用 Python 3.10+。进入项目目录后运行以下命令。第二条仅供没有 CLI 的 Windows x64 用户使用，会从官方 GitHub Release 获取 v28.2.0，核验压缩包 SHA-256 并写入用户缓存。

```powershell
python -m pip install -r requirements.txt
python scripts/setup_cli.py
```

已有命令行版时可将 `manga-downloader` 放入 PATH，或将 `MANGA_DOWNLOADER` 指向可执行文件。其他平台请从上游获取对应版本。桌面版和命令行版单独发布。

可选的本地多源搜索使用 [comic_downloader](https://github.com/guohuiyuan/comic_downloader) 的 `main.py agent search` JSON 接口。默认位置为 `~/code/aiwork/comic_downloader`。可用 `--api` 或 `COMIC_DOWNLOADER_ROOT` 指向自己的源码目录。优先使用该仓库的虚拟环境，其次尝试 uv 和当前 Python。无需启动 HTTP 服务。

在 Windows 用以下命令将仓库链接到 Codex。目录已存在时无需重复创建。

```powershell
New-Item -ItemType Junction -Path "$HOME\.codex\skills\manga-download-skill" -Target (Get-Location).Path
```

新会话里可以直接说「用 $manga-download-skill 下载《汤神君没有朋友》第 1 话，保存为 EPUB」。

## 从书名到文件

```powershell
# 只查目录。已核实的外文标题可帮助检索外语站点。
python scripts/manga.py '汤神君没有朋友' --alias 'Yugami-kun ni wa Tomodachi ga Inai' --chapter 1

# 增加 --download 后会逐个尝试可用来源，直到得到通过校验的文件。
python scripts/manga.py '汤神君没有朋友' --alias 'Yugami-kun ni wa Tomodachi ga Inai' --chapter 1 --download -o ./downloads

# 已知作品主页时可以跳过搜索。
python scripts/manga.py --url 'https://mangapill.com/manga/4933/yugami-kun-ni-wa-tomodachi-ga-inai' --language en --chapter 1 --download -o ./downloads
```

- 先查询本地接口，遇到空结果、无法解析、缺话或下载失败时再用 Bing RSS 和 MangaPill 站内搜索。Bing 自动筛选部分常见站点的作品主页。搜索引擎可能返回无关链接或不可用，其他站点可通过 `--url` 指定。脚本不会自动翻译书名。
- 下载器先运行 `list --json`。指定话必须唯一、可用且未锁定。可用 `--language` 和 `--scanlator` 限定版本。当前每次下载一话，话号为整数。
- 默认保存到 `~/Downloads`。先在目标目录内临时下载，通过校验后创建文件硬链接或移动图片目录。已有同名文件或目录会逐页比较，内容不同则停止并保留原件。
- stdout 为 JSON，诊断写入 stderr。退出码为 0 表示成功。目录清单无法保证每页可下载。下载结果含来源链接、格式、文件或目录路径、页数和字节数。

## 指定输出格式

下载时用 `--format` 或 `-f` 任选一种，大小写均可。每种格式由下载器直接生成，可保存在同一输出目录。

| 参数 | 产物 | 校验方式 |
| --- | --- | --- |
| `-f cbz`（默认） | ZIP 漫画包 | ZIP CRC 和逐页图片解码 |
| `-f cbr` | RAR 漫画包 | 用 rarfile 读取下载器写入的无压缩条目并解码 |
| `-f pdf` | PDF 文档 | 用 PyMuPDF 逐页检查图片并渲染 |
| `-f epub` | 固定版式电子书 | 按书脊顺序检查页面及图片引用，逐页解码 |
| `-f folder` | 每话一个图片文件夹 | 调用上游 `raw`，按文件名顺序解码 |

```powershell
$url = 'https://mangapill.com/manga/4933/yugami-kun-ni-wa-tomodachi-ga-inai'
python scripts/manga.py --url $url --chapter 1 --download --format pdf -o ./downloads
python scripts/manga.py --url $url --chapter 1 --download --format epub -o ./downloads
python scripts/manga.py --url $url --chapter 1 --download --format cbr -o ./downloads
python scripts/manga.py --url $url --chapter 1 --download --format folder -o ./downloads
```

## 验证

运行 `python -m unittest discover -s tests -v` 执行离线测试。用上面的第二条示例做联网测试，检查返回的作品 URL、话号和页数。示例英文版第 1 话测试时为 44 页。下载文件与第三方程序不纳入 Git。

## 许可证

本项目采用 [GNU Affero General Public License v3.0](LICENSE)（`AGPL-3.0-only`）。外部下载工具及漫画素材的权利归各自权利人所有。
