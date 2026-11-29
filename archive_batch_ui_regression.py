"""Exercise native multi-select, batch passwords, results, and inspector routing."""

from pathlib import Path
import time
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch
import uuid
import zipfile

from archive_studio import ArchiveApp, enable_dpi_awareness, parse_launch


def wait(root, app):
    deadline = time.monotonic() + 15
    while app.busy and time.monotonic() < deadline:
        root.update()
        time.sleep(.01)
    assert not app.busy, "batch UI worker timeout"


def main():
    base = Path(__file__).parent
    folder = base / ".test-runs" / ("archive-batch-ui-" + uuid.uuid4().hex)
    folder.mkdir(parents=True)
    source = folder / "中文 檔.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("測試.txt", b"source")
    encrypted = base / "testdata" / "rar" / "rar5-hpsw.rar"
    invalid = folder / "bad.zip"
    invalid.write_bytes(b"bad")
    paths = [str(source), str(invalid), str(encrypted)]
    assert parse_launch(paths)[1] == ("extract", paths)
    enable_dpi_awareness()
    root = tk.Tk()
    root.withdraw()
    app = ArchiveApp(root, persist_preferences=False)
    app.output_chosen = True
    app.output.set(str(folder / "output"))

    try:
        app.switch_mode("convert")
        with patch("archive_studio.filedialog.askopenfilenames", return_value=tuple(paths[:2])) as dialog:
            app.choose_files()
            dialog.assert_called_once()
        app.add_paths([paths[0], paths[2]])
        assert app.selections["convert"] == paths
        assert str(app.name_entry.cget("state")) == "disabled"
        assert str(app.inspect_button.cget("state")) == "disabled"
        app.tree.selection_set("0")
        root.update()
        assert str(app.inspect_button.cget("state")) == "normal"
        with patch("archive_inspector.show_archive_inspector") as inspect:
            app.inspect_button.invoke()
            inspect.assert_called_once_with(root, paths[0])

        with patch("archive_studio.simpledialog.askstring", side_effect=["wrong", "password"]) as password:
            app.start()
            wait(root, app)
            assert password.call_count == 2
        result = app.last_result
        assert result.completed == 2 and result.failures == 1
        assert app.progress["value"] == 100
        assert str(app.result_button.cget("state")) == "normal"
        app.result_button.invoke()
        root.update()
        window = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
        table = next(w for child in window.winfo_children() for w in child.winfo_children()
                     if isinstance(w, ttk.Treeview))
        assert [table.set(i, "status") for i in table.get_children()] == ["完成", "失敗", "完成"]
        window.destroy()

        app.switch_mode("extract")
        app.add_paths([paths[0], paths[2]])
        with patch("archive_studio.simpledialog.askstring", return_value=None) as password:
            app.start()
            wait(root, app)
            password.assert_called_once()
        assert app.last_result.completed == app.last_result.skipped == 1
        app.switch_mode("convert")
        assert app.last_result is result
        assert str(app.result_button.cget("state")) == "normal"
        app.tree.selection_set("1", "2")
        app.remove_selected()
        assert app.selections["convert"] == paths[:1]
        assert str(app.name_entry.cget("state")) == "normal"
        print("Archive batch UI: multi-select, inspector routing, conversion, password retry, skip and results OK")
    finally:
        app.close()


if __name__ == "__main__":
    main()
