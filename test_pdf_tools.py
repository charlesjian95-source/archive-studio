"""PDF ordering, validation, and preservation of original documents."""
from pathlib import Path
from threading import Event
import unittest
from uuid import uuid4

from pypdf import PdfReader, PdfWriter

from archive_engine import ArchiveError, Cancelled
from pdf_tools import selected_pages, write_pdf


class PdfToolTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(__file__).parent / ".test-runs" / ("pdf-tools-" + uuid4().hex)
        self.folder.mkdir(parents=True)

    def sample(self, name, widths, password=None):
        path = self.folder / name
        writer = PdfWriter()
        for width in widths:
            writer.add_blank_page(width, 600)
        if password:
            writer.encrypt(password)
        writer.write(path)
        return path

    def widths(self, path):
        with PdfReader(path) as reader:
            return [int(page.mediabox.width) for page in reader.pages]

    def test_merge_and_extract_respect_order_and_never_overwrite(self):
        first = self.sample("第一份.pdf", (321, 322))
        second = self.sample("第二份.PDF", (421, 422))
        originals = (first.read_bytes(), second.read_bytes())
        result = write_pdf([second, first], self.folder, first.stem)
        self.assertEqual(result.path.name, "第一份 (1).pdf")
        self.assertEqual(self.widths(result.path), [421, 422, 321, 322])
        extracted = write_pdf([result.path], self.folder, "擷取結果", page_spec="4、2-3，2")
        self.assertEqual(extracted.files, 3)
        self.assertEqual(self.widths(extracted.path), [322, 422, 321])
        self.assertEqual((first.read_bytes(), second.read_bytes()), originals)

    def test_invalid_range_encryption_and_cancel_leave_no_completed_output(self):
        source = self.sample("正常.pdf", (300, 301))
        encrypted = self.sample("已加密.pdf", (300,), password="test")
        self.assertEqual(list(selected_pages("2,1,2", 2)), [1, 0])
        for spec in ("0", "2-1", "3", "1,", "a"):
            with self.subTest(spec=spec), self.assertRaises(ArchiveError):
                write_pdf([source], self.folder, "output", page_spec=spec)
        with self.assertRaises(ArchiveError):
            write_pdf([source, encrypted], self.folder, "output")
        cancel = Event()
        with self.assertRaises(Cancelled):
            write_pdf([source], self.folder, "output", page_spec="1",
                      cancel=cancel, progress=lambda *_: cancel.set())
        self.assertFalse((self.folder / "output.pdf").exists())


if __name__ == "__main__":
    unittest.main()
