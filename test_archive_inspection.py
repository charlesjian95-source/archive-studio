"""Verify read-only inspection and integrity checks across archive formats."""
import gzip
import io
from pathlib import Path
import tarfile
from threading import Event
import unittest
from uuid import uuid4
import zipfile

import archive_engine as engine


class ArchiveInspectionTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(__file__).parent / ".test-runs" / ("inspect-" + uuid4().hex)
        self.folder.mkdir(parents=True)

    def test_inspecting_corrupt_zip_only_reads_metadata(self):
        path = self.folder / "damaged.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("資料夾/", b"")
            archive.writestr("資料夾/說明.txt", b"unique_test_payload")
        damaged = path.read_bytes().replace(b"unique_test_payload", b"corrupt-test-value!")
        path.write_bytes(damaged)
        self.assertEqual(engine.inspect_archive(path), (
            engine.ArchiveMember("資料夾", True, 0),
            engine.ArchiveMember("資料夾/說明.txt", False, 19),
        ))
        with self.assertRaises(zipfile.BadZipFile):
            engine.verify_archive(path)
        self.assertEqual(list(self.folder.iterdir()), [path])
        self.assertEqual(path.read_bytes(), damaged)

    def test_reads_solid_rar_without_creating_output(self):
        fixture = Path(__file__).parent / "testdata" / "rar" / "rar5-solid.rar"
        path = self.folder / "示範 壓縮包.rar"
        path.write_bytes(fixture.read_bytes())
        self.assertEqual([item.name for item in engine.inspect_archive(path)], [
            "stest1.txt", "stest2.txt",
        ])
        reports = []
        self.assertEqual(engine.verify_archive(path, lambda *args: reports.append(args)), (2, 4096))
        self.assertEqual(reports[-1][0], 1.0)
        self.assertEqual(list(self.folder.iterdir()), [path])

    def test_verifies_valid_tar_and_rejects_broken_header_or_footer(self):
        raw = io.BytesIO()
        with tarfile.open(fileobj=raw, mode="w") as tar:
            for name in ("first.txt", "second.txt"):
                info = tarfile.TarInfo(name)
                info.size = 5
                tar.addfile(info, io.BytesIO(b"hello"))
        original = raw.getvalue()
        plain = self.folder / "valid.tar"
        plain.write_bytes(original)
        self.assertEqual(engine.verify_archive(plain), (2, 10))
        compressed = self.folder / "valid.tar.gz"
        compressed.write_bytes(gzip.compress(original))
        self.assertEqual(engine.verify_archive(compressed), (2, 10))

        damaged = bytearray(original)
        damaged[1024] ^= 1  # Second TAR header, beyond the first valid file.
        bad_header = self.folder / "broken-header.tar"
        bad_header.write_bytes(damaged)
        with self.assertRaisesRegex(engine.ArchiveError, "TAR"):
            engine.verify_archive(bad_header)
        damaged = bytearray(compressed.read_bytes())
        damaged[-8] ^= 1  # Wrapper CRC, beyond the TAR end blocks.
        bad_footer = self.folder / "broken-footer.tar.gz"
        bad_footer.write_bytes(damaged)
        with self.assertRaises(gzip.BadGzipFile):
            engine.verify_archive(bad_footer)

    def test_cancelled_check_does_not_report_success(self):
        path = self.folder / "source.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("example.txt", b"example")
        cancel = Event()
        reports = []

        def on_progress(fraction, *_):
            reports.append(fraction)
            cancel.set()

        with self.assertRaises(engine.Cancelled):
            engine.verify_archive(path, on_progress, cancel)
        self.assertTrue(reports)
        self.assertNotIn(1.0, reports)


if __name__ == "__main__":
    unittest.main()
