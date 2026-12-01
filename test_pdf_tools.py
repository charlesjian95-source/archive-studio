"""PDF ordering, validation, and preservation of original documents."""
from pathlib import Path
from threading import Event
import unittest
from uuid import uuid4

from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Text
from pypdf.generic import DictionaryObject, NameObject, RectangleObject, TextStringObject

from archive_engine import ArchiveError, Cancelled
from pdf_tools import pdf_page_count, selected_pages, write_pdf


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

    def test_rotation_preserves_pages_order_bookmarks_annotations_and_form_values(self):
        source = self.folder / "掃描表單.pdf"
        writer = PdfWriter()
        for width in (321, 322, 323, 324):
            writer.add_blank_page(width, 600)
        writer.pages[1].rotate(90)
        writer.add_outline_item(title="表單", page_number=1)
        writer.add_annotation(0, Text(rect=(10, 10, 20, 20), text="閱讀註記"))
        field = DictionaryObject({
            NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/FT"): NameObject("/Tx"),
            NameObject("/Rect"): RectangleObject((10, 30, 140, 60)),
            NameObject("/T"): TextStringObject("Name"),
            NameObject("/V"): TextStringObject("原本的資料"),
        })
        writer.add_annotation(1, field)
        writer.reattach_fields()
        writer.write(source)
        original = source.read_bytes()

        result = write_pdf([source], self.folder, source.stem, rotation=-90, page_spec="4、2-3，2")
        self.assertEqual(result.files, 4)
        self.assertEqual(result.path.name, source.stem + " (1).pdf")
        self.assertEqual(self.widths(result.path), [321, 322, 323, 324])
        with PdfReader(result.path) as reader:
            self.assertEqual([page.rotation for page in reader.pages], [0, 0, 270, 270])
            self.assertEqual(reader.get_destination_page_number(reader.outline[0]), 1)
            self.assertEqual(reader.pages[0]["/Annots"][0].get_object()["/Contents"], "閱讀註記")
            self.assertEqual(reader.get_fields()["Name"]["/V"], "原本的資料")

        all_pages = write_pdf([source], self.folder, "全份", rotation=180)
        with PdfReader(all_pages.path) as reader:
            self.assertEqual([page.rotation for page in reader.pages], [180, 270, 180, 180])
        self.assertEqual(source.read_bytes(), original)

    def test_rotation_rejects_invalid_settings_and_cancel_has_no_output(self):
        source = self.sample("原稿.pdf", (300, 301))
        encrypted = self.sample("需密碼.pdf", (300,), password="test")
        for paths, angle, spec in (([source], 45, None), ([source, source], 90, None),
                                   ([source], 90, "3"), ([encrypted], 90, None)):
            with self.subTest(paths=paths, angle=angle, spec=spec), self.assertRaises(ArchiveError):
                write_pdf(paths, self.folder, "output", rotation=angle, page_spec=spec)
        cancel = Event()
        with self.assertRaises(Cancelled):
            write_pdf([source], self.folder, "output", rotation=90,
                      cancel=cancel, progress=lambda *_: cancel.set())
        self.assertFalse((self.folder / "output.pdf").exists())

    def test_remove_and_reorder_pages_preserve_source(self):
        source = self.sample("講義 中文.pdf", (321, 322, 323, 324, 325))
        original = source.read_bytes()
        self.assertEqual(pdf_page_count(source), 5)
        removed = write_pdf([source], self.folder, "移除", page_action="remove", page_spec="2、4-5，2")
        self.assertEqual(removed.files, 2)
        self.assertEqual(self.widths(removed.path), [321, 323])
        reorder = write_pdf([source], self.folder, "重排", page_action="reorder", page_spec="4-3,1-2,5")
        self.assertEqual(reorder.files, 5)
        self.assertEqual(self.widths(reorder.path), [324, 323, 321, 322, 325])
        reverse = write_pdf([source], self.folder, "倒序", page_action="reorder", page_spec="5-1")
        self.assertEqual(self.widths(reverse.path), [325, 324, 323, 322, 321])
        self.assertEqual(source.read_bytes(), original)

    def test_remove_and_reorder_reject_incomplete_and_invalid_selections(self):
        source = self.sample("原稿.pdf", (300, 301, 302))
        encrypted = self.sample("需密碼.pdf", (300,), password="test")
        with self.assertRaisesRegex(ArchiveError, "已加密"):
            pdf_page_count(encrypted)
        cases = (("remove", "1-3", "至少保留一頁"), ("remove", "4", "介於 1 和 3"),
                 ("reorder", "1-2", "全部 3 頁"), ("reorder", "3-1,1", "只能出現一次"))
        for action, spec, message in cases:
            with self.subTest(action=action, spec=spec), self.assertRaisesRegex(ArchiveError, message):
                write_pdf([source], self.folder, "output", page_action=action, page_spec=spec)
        self.assertFalse((self.folder / "output.pdf").exists())


if __name__ == "__main__":
    unittest.main()
