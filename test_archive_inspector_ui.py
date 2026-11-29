"""Exercise the archive preview, search paging and integrity button in Tk."""
from pathlib import Path
from time import monotonic, sleep
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile
import tkinter as tk

from archive_inspector import PAGE_SIZE, show_archive_inspector
from archive_studio import ArchiveApp, enable_dpi_awareness


def wait(root, done):
    deadline = monotonic() + 15
    while monotonic() < deadline:
        root.update()
        if done():
            return
        sleep(.01)
    raise AssertionError("Archive inspector did not finish")


def main():
    base = Path(__file__).parent
    folder = base / ".test-runs" / ("archive-inspector-ui-" + uuid4().hex)
    folder.mkdir(parents=True)
    source = folder / "中文 預覽.zip"
    with ZipFile(source, "w") as writer:
        for index in range(PAGE_SIZE + 4):
            writer.writestr(f"說明/FILE-{index:03d}.txt", f"data {index}")
    enable_dpi_awareness()
    root = tk.Tk()
    app = ArchiveApp(root, persist_preferences=False)
    root.update()
    try:
        dialog = show_archive_inspector(root, source)
        wait(root, lambda: dialog.loaded)
        assert len(dialog.tree.get_children()) == PAGE_SIZE
        dialog.next.invoke()
        assert len(dialog.tree.get_children()) == 4
        dialog.query.set("說明/file-042")
        rows = dialog.tree.get_children()
        assert len(rows) == 1
        dialog.tree.selection_set(rows[0])
        root.update()
        assert dialog.selected_path.get() == "說明/FILE-042.txt"
        dialog.verify.invoke()
        wait(root, lambda: dialog.job is None)
        assert dialog.progress["value"] == 100
        assert "204" in dialog.status.cget("text")
        dialog.close()

        source = base / "testdata/rar/rar5-hpsw.rar"
        with patch("archive_inspector.simpledialog.askstring", return_value="password") as prompt:
            dialog = show_archive_inspector(root, source)
            wait(root, lambda: dialog.loaded)
            dialog.verify.invoke()
            wait(root, lambda: dialog.job is None)
            assert dialog.progress["value"] == 100
            assert prompt.call_count == 1
        dialog.close()
        print("Archive inspector: paging, Unicode search, full path and ZIP/RAR integrity OK")
    finally:
        app.close()


if __name__ == "__main__":
    main()
