"""Exercise batch operations with native archives and RAR fixtures."""

from pathlib import Path
import threading
import unittest
import uuid
import zipfile

from archive_batch import run_batch
import archive_engine as engine


class ArchiveBatchTests(unittest.TestCase):
    def setUp(self):
        base = Path(__file__).parent
        self.folder = base / ".test-runs" / ("archive-batch-" + uuid.uuid4().hex)
        self.folder.mkdir(parents=True)
        self.rar_fixtures = base / "testdata" / "rar"

    def create_zip(self, folder, name, contents):
        source = self.folder / folder / name
        source.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(source, "w") as archive:
            archive.writestr("檔案.txt", contents)
        return source

    def test_mixed_success_and_failure_preserve_same_name_sources(self):
        first = self.create_zip("one", "同名.zip", b"first")
        second = self.create_zip("two", "同名.zip", b"second")
        invalid = self.folder / "damaged.zip"
        invalid.write_bytes(b"not an archive")
        originals = [source.read_bytes() for source in (first, invalid, second)]
        progress = []
        result = run_batch([first, invalid, second], self.folder / "extract", "extract",
                           progress=progress.append)

        self.assertEqual([item.status for item in result.items], ["done", "error", "done"])
        self.assertEqual(result.files, 2)
        self.assertEqual(result.failures, 1)
        self.assertEqual((result.items[0].output / "檔案.txt").read_bytes(), b"first")
        self.assertEqual((result.items[2].output / "檔案.txt").read_bytes(), b"second")
        self.assertNotEqual(result.items[0].output, result.items[2].output)
        self.assertEqual([source.read_bytes() for source in (first, invalid, second)], originals)
        fractions = [event.fraction for event in progress]
        self.assertEqual(fractions, sorted(fractions))
        self.assertEqual(fractions[-1], 1.0)

    def test_convert_in_place_keeps_source_and_compound_name(self):
        source = self.create_zip("archives", "example.zip.zip", b"contents")
        original = source.read_bytes()
        result = run_batch([source], source.parent, "convert", "ZIP")
        output = result.items[0].output
        self.assertEqual(output.name, "example.zip (1).zip")
        self.assertEqual(source.read_bytes(), original)
        with zipfile.ZipFile(output) as archive:
            self.assertEqual(archive.read("檔案.txt"), b"contents")

    def test_cancel_keeps_completed_and_marks_pending(self):
        paths = [self.create_zip("input", f"{i}.zip", bytes([i])) for i in range(3)]
        cancel = threading.Event()

        def on_progress(event):
            if event.index == 2 and event.done > 0:
                cancel.set()

        result = run_batch(paths, self.folder / "cancelled", "extract",
                           progress=on_progress, cancel=cancel)
        self.assertTrue(result.cancelled)
        self.assertEqual([item.status for item in result.items], ["done", "cancelled", "pending"])
        self.assertEqual((result.items[0].output / "檔案.txt").read_bytes(), b"\x00")
        self.assertTrue(list(result.path.glob("*.partial")))

    def test_rar_retries_per_archive_and_can_skip(self):
        first = self.rar_fixtures / "rar5-hpsw.rar"
        second = self.rar_fixtures / "rar5-psw.rar"
        third = self.create_zip("input", "later.zip", b"later")
        prompts = []
        replies = iter(("wrong", "password", None))

        def request_password(source, message):
            prompts.append((source, message))
            return next(replies)

        result = run_batch([first, second, third], self.folder / "convert", "convert", "TAR.GZ",
                           request_password=request_password)
        self.assertEqual([source for source, _ in prompts], [first, first, second])
        self.assertEqual([item.status for item in result.items], ["done", "skipped", "done"])
        self.assertEqual(result.skipped, 1)
        unpacked = engine.extract(result.items[2].output, self.folder / "verify")
        self.assertEqual((unpacked.path / "檔案.txt").read_bytes(), b"later")


if __name__ == "__main__":
    unittest.main(verbosity=2)
