import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import manga
import sources
import setup_cli

URL = "https://mangapill.com/manga/42/example"
BOOK = {"title": "Example", "chapters": [{"number": 1}, {"number": 10}]}


class Discovery(unittest.TestCase):
    def test_api_first_and_exact_title(self):
        data = {
            "ok": True,
            "results": [
                {"name": "Example 2", "url": "https://other.org/"},
                {"name": "EXAMPLE", "url": URL},
            ],
        }
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(sources, "run_json", return_value=data) as api,
            patch.object(sources, "get") as http,
        ):
            root = Path(temp)
            (root / "main.py").touch()
            self.assertEqual(
                next(sources.candidates(["Example"], root)), ("comic_downloader", URL)
            )
            self.assertEqual(
                api.call_args.args[0][-5:],
                ["main.py", "agent", "search", "--", "Example"],
            )
            http.assert_not_called()

    def test_empty_api_then_search_dedup(self):
        xml = f"<rss><channel><item><link>{URL}</link></item><item><link>https://irrelevant.invalid</link></item></channel></rss>"
        with (
            patch.object(sources, "local", return_value=[]),
            patch.object(
                sources,
                "get",
                side_effect=[xml.encode(), b'<a href="/manga/42/example">'],
            ),
        ):
            self.assertEqual(
                list(sources.candidates(["Example"], Path())), [("Bing", URL)]
            )

    def test_reject_unusable_and_fall_back_after_failed_download(self):
        args = unittest.mock.Mock(
            title="Example",
            alias=[],
            url=None,
            api=Path(),
            chapter=1,
            language=None,
            scanlator=None,
            download=True,
            format="cbz",
            output=Path(),
        )
        with (
            patch.object(manga, "executable", return_value="cli"),
            patch.object(sources, "local", return_value=["https://local.test/"]),
            patch.object(
                sources, "bing", return_value=["https://a.test/", "https://b.test/"]
            ),
            patch.object(sources, "mangapill", return_value=[URL]),
            patch.object(
                manga,
                "run_json",
                side_effect=[
                    ValueError("unsupported"),
                    {"title": "Example", "chapters": [{"number": 10}]},
                    BOOK,
                    BOOK,
                ],
            ),
            patch.object(
                manga, "save", side_effect=[ValueError("broken"), {"pages": 3}]
            ) as save,
        ):
            result = manga.execute(args)
            self.assertEqual(result["url"], URL)
            self.assertEqual(result["pages"], 3)
            self.assertEqual(save.call_count, 2)

    def test_direct_link_skips_search(self):
        with (
            patch.object(sources, "local") as api,
            patch.object(sources, "get") as http,
        ):
            self.assertEqual(list(sources.candidates([], Path(), URL)), [("url", URL)])
            api.assert_not_called()
            http.assert_not_called()

    def test_ambiguous_wrong_locked_missing(self):
        for chapters in [
            [],
            [{"number": 10}],
            [{"number": 1, "locked": True}],
            [{"number": 1, "unnumbered": True}],
            [{"number": 1}] * 2,
        ]:
            with self.subTest(chapters=chapters), self.assertRaises(ValueError):
                manga.inspect(dict(BOOK, chapters=chapters), ["Example"], 1, None, URL)
        with self.assertRaises(ValueError):
            manga.inspect(BOOK, ["Example 2"], 1, None, URL)
        with self.assertRaises(ValueError):
            manga.inspect(BOOK, ["Example"], 1, "zh", URL)

    def test_no_implicit_batch(self):
        with (
            patch.object(sys, "argv", ["manga.py", "Example", "--download"]),
            self.assertRaises(SystemExit) as exc,
        ):
            manga.main()
        self.assertEqual(exc.exception.code, 2)


class Files(unittest.TestCase):
    def test_reject_broken_cli_package(self):
        with self.assertRaises(ValueError):
            setup_cli.install(b"broken")

    def test_download_verify_and_no_overwrite(self):
        def fake_cli(command, **kwargs):
            self.assertEqual(command[-2:], [URL, "1"])
            name = Path(command[command.index("--output-dir") + 1]) / "example.cbz"
            with zipfile.ZipFile(name, "w") as archive:
                archive.writestr("001.png", page)
            return subprocess.CompletedProcess(command, 0)

        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(subprocess, "run", fake_cli),
        ):

            def save():
                return manga.save("cli", URL, 1, [], Path(temp))

            page = b"unreadable"
            with self.assertRaises(OSError):
                save()
            self.assertEqual(list(Path(temp).iterdir()), [])
            for color in ("blue", "red"):
                buf = io.BytesIO()
                Image.new("RGB", (12, 12), color).save(buf, format="PNG")
                page = buf.getvalue()
                if color == "blue":
                    result = save()
                    self.assertEqual(result["pages"], 1)
                    self.assertEqual(save()["status"], "identical")
                    old = Path(result["path"]).read_bytes()
                else:
                    with self.assertRaises(FileExistsError):
                        save()
                    self.assertEqual(Path(result["path"]).read_bytes(), old)
