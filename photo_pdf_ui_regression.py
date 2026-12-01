"""Exercise PDF controls, queue reordering, and export at Windows display scales."""
from pathlib import Path
import re
import time
import tkinter as tk
from unittest.mock import patch

from PIL import Image

from archive_studio import ArchiveApp, enable_dpi_awareness
from photo_panel import PDF_FORMAT


def wait(root, ready):
    deadline = time.monotonic() + 15
    while not ready() and time.monotonic() < deadline:
        root.update()
        time.sleep(.01)
    assert ready(), "PDF UI operation timed out"
    root.update()


def assert_pdf_layout(root, app):
    root.update()
    panel = app.photo_panel
    widgets = (app.start_button, app.result_button, panel.tree, panel.canvas, panel.format_combo,
               panel.pdf_name_entry, panel.pdf_page_size_combo, panel.pdf_orientation_combo,
               panel.pdf_margin_combo, panel.move_up, panel.move_down, panel.output_entry, panel.note)
    for widget in widgets:
        x = widget.winfo_rootx() - root.winfo_rootx()
        y = widget.winfo_rooty() - root.winfo_rooty()
        assert widget.winfo_ismapped() and min(x, y) >= 0, str(widget)
        assert x + widget.winfo_width() <= root.winfo_width(), str(widget)
        assert y + widget.winfo_height() <= root.winfo_height(), str(widget)
    assert panel.tree.winfo_height() >= app.px(65)
    assert panel.canvas.winfo_height() >= app.px(140)
    assert not panel.quality_slider.winfo_ismapped()
    assert not panel.background_combo.winfo_ismapped()


def main():
    enable_dpi_awareness()
    folder = Path(__file__).parent / ".test-runs" / ("photo-pdf-ui-" + str(time.time_ns()))
    folder.mkdir(parents=True)
    sources = tuple(folder / name for name in ("first 紅.png", "second 綠.png", "third 藍.png"))
    for path, size, color in zip(sources, ((160, 80), (80, 160), (80, 80)), ("red", "green", "blue")):
        with Image.new("RGB", size, color) as image:
            image.save(path)

    for scale in (1.0, 1.5, 2.0):
        root = tk.Tk()
        app = ArchiveApp(root, ui_scale=scale, persist_preferences=False)
        app.switch_mode("photos")
        panel = app.photo_panel
        try:
            panel.format_combo.set(PDF_FORMAT)
            panel.format_combo.event_generate("<<ComboboxSelected>>")
            assert app.start_button.cget("text") == "合併成 PDF"
            assert app.result_button.cget("text") == "開啟 PDF"
            assert str(app.start_button.cget("state")) == "disabled"
            app.add_paths(tuple(map(str, sources)))
            wait(root, lambda: not panel.loading and len(panel.sources) == 3)
            assert panel.note.cget("text").endswith(sources[0].stem + "－照片合併.pdf")
            assert_pdf_layout(root, app)
            root.geometry("%dx%d" % root.minsize())
            assert_pdf_layout(root, app)
            assert tuple(panel.tree.cget("displaycolumns")) == ("page", "name", "bytes", "status")
            panel.tree.selection_set(("0", "1"))
            root.update()
            assert str(panel.move_up.cget("state")) == "disabled"
            assert str(panel.move_down.cget("state")) == "normal"
            panel.move_down.invoke()
            root.update()
            assert [item.path for item in panel.sources] == [sources[2], sources[0], sources[1]]
            assert panel.note.cget("text").endswith(sources[2].stem + "－照片合併.pdf")
            assert panel.tree.selection() == ("1", "2")
            assert [panel.tree.set(row, "page") for row in panel.tree.get_children()] == ["1", "2", "3"]
            panel.pdf_orientation.set("橫向")
            panel.pdf_page_size.set("符合照片")
            panel.refresh_options()
            assert str(panel.pdf_orientation_combo.cget("state")) == "disabled"
            assert panel.pdf_orientation_combo.get() == "依照片"
            panel.pdf_page_size.set("Letter")
            panel.pdf_orientation.set("自動")
            panel.pdf_margin.set("寬")
            panel.refresh_options()
            wait(root, lambda: panel.preview_data is not None and "第 2 頁" in panel.preview_info.cget("text"))
            assert panel.preview_data.after.width > panel.preview_data.after.height
            assert panel.preview_data.after.getpixel((0, 0)) == (255, 255, 255, 255)
            app.switch_mode("compress")
            app.switch_mode("photos")
            assert app.start_button.cget("text") == "合併成 PDF"
            output = folder / str(scale)
            panel.output.set(str(output))
            panel.pdf_name.set("測試 合併.pdf")
            assert panel.note.cget("text").endswith("測試 合併.pdf")
            app.start_button.invoke()
            assert app.busy and str(panel.move_up.cget("state")) == "disabled"
            wait(root, lambda: not app.busy and panel.result is not None)
            pdf = output / "測試 合併.pdf"
            assert panel.result.path == pdf and panel.result.files == 3
            assert re.findall(rb"/MediaBox \[0 0 (\d+)\.\d+ (\d+)\.\d+\]", pdf.read_bytes()) == [
                (b"612", b"792"), (b"792", b"612"), (b"612", b"792"),
            ]
            assert all(panel.tree.set(row, "status") == "已加入 PDF" for row in panel.tree.get_children())
            assert str(app.result_button.cget("state")) == "normal"
            with patch("photo_panel.os.startfile") as launch:
                app.result_button.invoke()
                launch.assert_called_once_with(str(pdf))
        finally:
            app.close()
    print("Photo PDF UI: order, preview, page controls, export and opening PDF passed at 100/150/200%")


if __name__ == "__main__":
    main()
