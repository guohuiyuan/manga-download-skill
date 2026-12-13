---
name: manga-download-skill
description: 按中外文书名查找 Manga Downloader 可解析的漫画主页，或用已有主页下载指定话并校验 CBZ。适合找漫画源、测试下载、为漫剧项目准备漫画原稿。
---

# 查找和下载漫画

从技能目录运行 `scripts/manga.py`，在其他目录工作时用脚本绝对路径。把查询、URL 和路径分别作为字面参数传入。优先用命令行。首次配置见 [README](README.md)。

1. 用户已给作品主页时用 `--url` 跳过检索。按标题找时保留原书名，有可靠外文别名时一起用 `--alias` 传入。用户有明确语言或译组要求时传 `--language`、`--scanlator`，不能静默改版。
2. 只找链接时不传 `--download`。有指定话号就加 `--chapter N`，以检查该话在目录中是否存在。目录可读仅说明能列出章节。
3. 要求下载或试下时加 `--download --chapter N -o 绝对路径`。脚本处理单个整数话号。多话按请求逐话运行，后续复用已成功的主页，失败时再按标题检索。没有指定下载范围时先展示目录。不要将卷号当作话号。
4. 脚本先调本机 comic_downloader 的 JSON 接口，再查 Bing 和 MangaPill。候选必须能通过 Manga Downloader 的目录核对。下载或校验失败会继续试其他候选。若未命中，使用可用的网页搜索工具查原名、罗马字、作者和支持站点上的系列页。核对同名作品和版本，再用 `--url` 验证新主页。跳过已失败的网址。找不到新候选就报告试过的来源和失败原因。
5. 读取 stdout JSON 和退出码。成功时给出可复用的 `url`、语言、话号、实际路径和页数。仅在 `downloaded` 或 `identical` 时报告已验证下载。语言未知就明说。报告失败时区分来源不支持、缺话、版本不明确和文件冲突。

```powershell
python scripts/manga.py '汤神君没有朋友' --alias 'Yugami-kun ni wa Tomodachi ga Inai' --chapter 1 --download -o ./downloads
```
