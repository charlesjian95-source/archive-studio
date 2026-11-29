"""Regression tests for multi-page photo PDF output."""

from pathlib import Path
from shutil import which
import subprocess
from threading import Event
import unittest
from uuid import uuid4

from PIL import Image, ImageDraw

from archive_engine import ArchiveError, Cancelled
from photo_engine import Source
from photo_pdf import export_pdf, preview_pdf_page


class PhotoPdfTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(__file__).parent / ".test-runs" / ("photo-pdf-" + uuid4().hex)
        self.folder.mkdir(parents=True)

    def make_photo(self, name, size, color, exif=None):
        path = self.folder / name
        with Image.new("RGB", size, color) as photo:
            photo.save(path, **({"exif": exif} if exif is not None else {}))
        return Source(path, path.relative_to(self.folder))

    @unittest.skipUnless(which("pdfinfo") and which("pdftoppm"), "Poppler is required for independent rendering")
    def test_pdf_opens_and_renders_pages_in_order(self):
        first = self.make_photo("landscape.png", (120, 60), "red")
        transparent = self.folder / "alpha.png"
        with Image.new("RGBA", (60, 120)) as photo:
            ImageDraw.Draw(photo).rectangle((0, 0, 59, 55), fill=(0, 255, 0, 255))
            photo.save(transparent)
        second = Source(transparent, Path("alpha.png"))
        exif = Image.Exif()
        exif[274] = 6  # Turn the portrait JPEG clockwise to landscape.
        third = self.make_photo("exif.jpg", (60, 120), "blue", exif)
        sources = [first, second, third]
        originals = [item.path.read_bytes() for item in sources]

        result = export_pdf(sources, self.folder, "photos")
        self.assertEqual(result.files, 3)
        self.assertEqual(result.original_bytes, sum(map(len, originals)))
        self.assertEqual([item.path.read_bytes() for item in sources], originals)
        summary = subprocess.check_output(["pdfinfo", "-f", "1", "-l", "3", str(result.path)], text=True)
        self.assertRegex(summary, r"Pages:\s+3")
        self.assertRegex(summary, r"Page\s+1 size:\s+841\.89 x 595\.276")
        self.assertRegex(summary, r"Page\s+2 size:\s+595\.276 x 841\.89")
        self.assertRegex(summary, r"Page\s+3 size:\s+841\.89 x 595\.276")
        prefix = self.folder / "render"
        subprocess.run(["pdftoppm", "-scale-to", "240", "-png", str(result.path), str(prefix)], check=True)
        pages = sorted(self.folder.glob("render-*.png"))
        self.assertEqual(len(pages), 3)
        for path, channel in zip(pages, (0, 1, 2)):
            with Image.open(path) as page:
                sample = page.getpixel((page.width // 2, page.height // 3))
                self.assertGreater(sample[channel], 220)
                self.assertLess(max(sample[index] for index in range(3) if index != channel), 40)
                self.assertTrue(all(value > 250 for value in page.getpixel((3, 3))))
                if channel == 1:
                    self.assertTrue(all(value > 250 for value in page.getpixel((page.width // 2, page.height * 2 // 3))))

    @unittest.skipUnless(which("pdfinfo"), "Poppler is required for independent page geometry checks")
    def test_letter_and_fit_paper_options(self):
        source = self.make_photo("portrait.png", (60, 120), "red")
        letter = export_pdf([source], self.folder, "letter", page_size="letter", orientation="landscape")
        summary = subprocess.check_output(["pdfinfo", str(letter.path)], text=True)
        self.assertRegex(summary, r"Page size:\s+792 x 612")
        fit = export_pdf([source], self.folder, "fit", page_size="fit", orientation="landscape", margin="none")
        summary = subprocess.check_output(["pdfinfo", str(fit.path)], text=True)
        self.assertRegex(summary, r"Page size:\s+420\.945 x 841\.89")
        strip = self.make_photo("strip.png", (500, 1), "red")
        fit = export_pdf([strip], self.folder, "fit-strip", page_size="fit", margin="none")
        summary = subprocess.check_output(["pdfinfo", str(fit.path)], text=True)
        self.assertRegex(summary, r"Page size:\s+841\.89 x 3")
        preview = preview_pdf_page(source.path, page_size="letter", orientation="landscape", margin="large")
        with preview.before, preview.after:
            self.assertGreater(preview.after.width, preview.after.height)
            self.assertEqual(preview.original_size, (60, 120))
            self.assertEqual(preview.after.getpixel((3, 3)), (255, 255, 255, 255))

    def test_cancel_and_corrupt_page_keep_incomplete_file(self):
        first = self.make_photo("ok.png", (25, 40), "red")
        bad_path = self.folder / "broken.png"
        bad_path.write_bytes(b"not an image")
        bad = Source(bad_path, Path("broken.png"))

        with self.assertRaisesRegex(ArchiveError, "第 2 頁.*broken.png"):
            export_pdf([first, bad], self.folder, "corrupt")
        self.assertFalse((self.folder / "corrupt.pdf").exists())
        self.assertTrue((self.folder / "corrupt.pdf.partial").exists())

        cancel = Event()
        reports = []

        def progress(fraction, *_):
            reports.append(fraction)
            if fraction >= .5:
                cancel.set()

        with self.assertRaises(Cancelled):
            export_pdf([first, first], self.folder, "cancel", progress=progress, cancel=cancel)
        self.assertEqual(reports, [0, .5])
        self.assertFalse((self.folder / "cancel.pdf").exists())
        self.assertTrue((self.folder / "cancel.pdf.partial").exists())

    def test_names_are_valid_and_existing_output_is_unchanged(self):
        source = self.make_photo("image.png", (25, 40), "red")
        existing = self.folder / "文件.pdf"
        existing.write_bytes(b"existing file")
        output = export_pdf([source], self.folder, "文件.PDF")
        self.assertEqual(output.path.name, "文件 (1).pdf")
        self.assertEqual(existing.read_bytes(), b"existing file")
        self.assertGreater(output.output_bytes, 0)
        for name in ("CON", ".", "..", "../escape", "another/subfolder", ""):
            with self.subTest(name=name):
                with self.assertRaises(ArchiveError):
                    export_pdf([source], self.folder, name)


if __name__ == "__main__":
    unittest.main()
