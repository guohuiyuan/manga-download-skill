import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from PIL import Image
import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import formats
import manga


def png(color):
    stream = io.BytesIO()
    Image.new("RGB", (20, 20), color).save(stream, "PNG")
    return stream.getvalue()


class Formats(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_cli_format_and_default(self):
        for fmt in formats.FORMATS:
            with (
                self.subTest(fmt=fmt),
                patch.object(manga, "execute", return_value={}) as execute,
            ):
                argv = ["manga.py", "Example", "--download", "--chapter", "1"]
                if fmt != "cbz":
                    argv.extend(["-f", fmt.upper()])
                with patch.object(sys, "argv", argv), patch("builtins.print"):
                    self.assertEqual(manga.main(), 0)
                self.assertEqual(execute.call_args.args[0].format, fmt)

    def test_pdf_pages(self):
        path = self.root / "example.pdf"
        with pymupdf.open() as doc:
            for color in ("blue", "red"):
                page = doc.new_page(width=20, height=20)
                page.insert_image(page.rect, stream=png(color))
            doc.save(path)
        first, second = formats.verify(path)
        self.assertNotEqual(first, second)
        path.write_bytes(b"%PDF-1.4\nbroken")
        with self.assertRaises(ValueError):
            formats.verify(path)

    def test_epub_order_and_missing_reference(self):
        path = self.root / "example.epub"

        def book(skip):
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("mimetype", "application/epub+zip")
                z.writestr(
                    "META-INF/container.xml",
                    '<container><rootfile full-path="book/main.opf"/></container>',
                )
                z.writestr(
                    "book/main.opf",
                    """<package xmlns="http://www.idpf.org/2007/opf">
                  <manifest>
                    <item id="a" href="pages/a.xhtml"/><item id="b" href="pages/b.xhtml"/>
                    <item id="red" href="red.png"/><item id="blue" href="blue.png"/>
                  </manifest>
                  <spine><itemref idref="b"/><itemref idref="a"/></spine></package>""",
                )
                for name, color in [("a", "red"), ("b", "blue")]:
                    z.writestr(
                        f"book/pages/{name}.xhtml",
                        f'<html><img src="../{color}.png"/></html>',
                    )
                    if color != skip:
                        z.writestr(f"book/{color}.png", png(color))

        book(None)
        self.assertEqual(
            formats.verify(path), [formats.image_hash(png(c)) for c in ("blue", "red")]
        )
        book("blue")
        with self.assertRaises(ValueError):
            formats.verify(path)

    def test_invalid_cbr_is_not_a_cbz(self):
        path = self.root / "chapter.cbr"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("000.png", png("red"))
        with self.assertRaises(ValueError):
            formats.verify(path)

    def test_folder_no_overwrite(self):
        def fake_cli(command, **kwargs):
            self.assertEqual(command[command.index("--format") + 1], "raw")
            folder = Path(command[command.index("--output-dir") + 1]) / "Chapter 1"
            folder.mkdir()
            (folder / "001.png").write_bytes(png("blue"))
            (folder / "000.png").write_bytes(png("red"))
            return subprocess.CompletedProcess(command, 0)

        with patch.object(subprocess, "run", fake_cli):

            def save():
                return manga.save(
                    "cli", "https://example.org/", 1, [], self.root, "folder"
                )

            result = save()
            self.assertEqual((result["pages"], result["format"]), (2, "folder"))
            self.assertEqual(result["bytes"], len(png("red")) + len(png("blue")))
            self.assertEqual(save()["status"], "identical")
            target = Path(result["path"]) / "000.png"
            target.write_bytes(png("yellow"))
            with self.assertRaises(FileExistsError):
                save()
            self.assertEqual(target.read_bytes(), png("yellow"))

    def test_wrong_format_never_published(self):
        def fake_cli(command, **kwargs):
            name = Path(command[command.index("--output-dir") + 1]) / "example.cbz"
            name.touch()
            return subprocess.CompletedProcess(command, 0)

        with patch.object(subprocess, "run", fake_cli):
            for fmt in ("pdf", "cbr", "epub", "folder"):
                with self.subTest(fmt=fmt), self.assertRaises(ValueError):
                    manga.save("cli", "https://example.org/", 1, [], self.root, fmt)
                self.assertEqual(list(self.root.iterdir()), [])
