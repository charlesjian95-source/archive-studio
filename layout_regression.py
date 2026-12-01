"""Regression checks for DPI clipping, useful expansion, and imported selection visibility."""
from pathlib import Path
import json
import time
import tkinter as tk
import tkinter.font as tkfont
from unittest.mock import patch
import uuid

from pypdf import PdfWriter

from archive_studio import ArchiveApp, enable_dpi_awareness
from archive_batch import BatchProgress
from archive_engine import Result

enable_dpi_awareness()
base = Path(__file__).parent / ".test-runs" / ("layout-" + uuid.uuid4().hex[:8])
base.mkdir(parents=True)
source = base / "中文路徑 含空白 & data.txt"
source.write_text("test", encoding="utf-8")
movie = base / "中文影片.mpg"
movie.touch()
first_pdf = base / "第一份 講義.pdf"
second_pdf = base / "第二份 講義.pdf"
writer = PdfWriter()
for _ in range(4):
    writer.add_blank_page(width=300, height=400)
writer.write(first_pdf)
writer.write(second_pdf)
reports = []


def check(root, app, label):
    root.update()
    root.update_idletasks()
    controls = [app.brand, *app.nav.values(), app.start_button, app.cancel_button,
                app.open_button, app.output_entry, app.tree, app.name_label,
                app.format_combo, app.level_combo, app.add_button, app.clear_button,
                app.remove_button, app.integration_button, app.format_note, app.drop_hint]
    if app.mode in ("extract", "convert"):
        controls.append(app.inspect_button)
    elif app.mode == "video":
        controls.append(app.ffmpeg_button)
        if app.video_tools is None:
            controls.append(app.download_ffmpeg)
    for widget in controls:
        if app.compact and widget in (app.format_note, app.drop_hint):
            continue
        assert widget.winfo_ismapped(), (label, widget, "not mapped")
        left = widget.winfo_rootx() - root.winfo_rootx()
        top = widget.winfo_rooty() - root.winfo_rooty()
        right = left + widget.winfo_width()
        bottom = top + widget.winfo_height()
        assert left >= 0 and top >= 0, (label, str(widget), left, top)
        assert right <= root.winfo_width() and bottom <= root.winfo_height(), (
            label, str(widget), right, bottom, root.winfo_width(), root.winfo_height())
        if isinstance(widget, tk.Label) or widget in app.nav.values():
            assert widget.winfo_width() >= widget.winfo_reqwidth(), (
                label, widget.cget("text"), widget.winfo_width(), widget.winfo_reqwidth())
    buttons = [app.add_button, app.folder_button, app.inspect_button, app.ffmpeg_button,
               app.download_ffmpeg, app.remove_button, app.clear_button]
    visible = [w for w in buttons if w.winfo_ismapped()]
    rectangles = [(w.winfo_rootx(), w.winfo_rootx()+w.winfo_width()) for w in visible]
    for i, a in enumerate(rectangles):
        for b in rectangles[i+1:]:
            assert a[1] <= b[0] or b[1] <= a[0], (label, "overlapping toolbar", a, b)
    assert app.tree.winfo_height() >= app.px(65), (label, "file list too short")
    reports.append({"case": label, "window": [root.winfo_width(), root.winfo_height()],
                    "file_list_height": app.tree.winfo_height(), "scale": app.scale})


for scale in (1.0, 1.5, 2.0):
    root = tk.Tk()
    root.withdraw()
    app = ArchiveApp(root, ui_scale=scale, launch=("compress", [str(source)]))
    root.deiconify()
    check(root, app, "%s-default" % scale)
    assert list(app.tree.item("0", "values"))[0] == source.name
    assert app.selections["compress"] == [str(source)]
    minimum = root.minsize()
    root.geometry("%dx%d" % minimum)
    check(root, app, "%s-minimum" % scale)
    assert app.archive_output_hint.winfo_ismapped()
    assert app.archive_output_hint.cget("text").endswith(source.stem + ".zip")
    app.format.set("TAR.GZ")
    assert app.archive_output_hint.cget("text").endswith(source.stem + ".tar.gz")
    app.format.set("ZIP")
    small_tree = app.tree.winfo_height()
    root.state("zoomed")
    root.update()
    check(root, app, "%s-maximized" % scale)
    assert app.tree.winfo_height() > small_tree + app.px(20)
    for mode in ("extract", "convert"):
        app.switch_mode(mode)
        app.add_paths([str(source)])
        check(root, app, "%s-%s" % (scale, mode))
        assert len(app.tree.get_children()) == 1
    app.video_tools = None
    app.switch_mode("video")
    app.add_paths([str(movie)])
    root.state("normal")
    root.geometry("%dx%d" % minimum)
    check(root, app, "%s-video-without-ffmpeg" % scale)
    assert app.start_button.instate(("disabled",))
    assert app.format_combo.get() == "MP4"

    app.home_button.invoke()
    root.update()
    assert app.home.winfo_ismapped() and not app.footer.winfo_ismapped()
    buttons = list(app.home.buttons.values())
    assert len(buttons) == 11
    for button in buttons:
        assert button.winfo_ismapped() and button.winfo_width() >= button.winfo_reqwidth()
        assert button.winfo_rooty() + button.winfo_height() <= root.winfo_rooty() + root.winfo_height()
    app.home.buttons["pdf"].invoke()
    root.update()
    assert app.photo_panel.pdf_active() and not app.home.winfo_ismapped()
    assert app.start_button.cget("text") == "合併成 PDF"
    app.home_button.invoke()
    app.home.buttons["photos"].invoke()
    assert not app.photo_panel.pdf_active()
    app.home_button.invoke()
    root.update()
    app.home.buttons["pdf_extract"].invoke()
    root.update()
    assert app.mode == "pdf_extract", (scale, app.mode)
    assert app.pdf_panel.frame.winfo_ismapped() and app.pdf_panel.page_entry.winfo_ismapped(), scale
    assert not app.pdf_panel.angle.winfo_ismapped()
    assert app.start_button.instate(("disabled",))
    app.home_button.invoke()
    app.home.buttons["pdf_rotate"].invoke()
    root.update()
    assert app.mode == "pdf_rotate" and app.start_button.instate(("disabled",))
    app.add_paths([str(first_pdf)])
    root.update()
    assert app.pdf_panel.output_hint.cget("text").endswith(first_pdf.stem + "－旋轉.pdf")
    for control in (app.pdf_panel.page_entry, app.pdf_panel.page_hint, app.pdf_panel.angle,
                    app.pdf_panel.name, app.pdf_panel.folder, app.pdf_panel.output_hint, app.start_button):
        assert control.winfo_ismapped(), (scale, control)
        assert control.winfo_rooty() + control.winfo_height() <= root.winfo_rooty() + root.winfo_height()
    app.home_button.invoke()
    app.home.buttons["pdf_reorder"].invoke()
    app.add_paths([str(first_pdf)])
    deadline = time.monotonic() + 5
    while app.pdf_panel.reverse.instate(("disabled",)) and time.monotonic() < deadline:
        root.update()
        time.sleep(.01)
    assert app.pdf_panel.reverse.winfo_ismapped() and app.pdf_panel.reverse.instate(("!disabled",)), scale
    assert app.pdf_panel.page_count.cget("text") == "共 4 頁"
    app.pdf_panel.reverse.invoke()
    assert app.pdf_panel.pages["pdf_reorder"].get() == "4-1"
    app.home_button.invoke()
    app.home.buttons["pdf_remove"].invoke()
    app.add_paths([str(first_pdf)])
    root.update()
    assert app.pdf_panel.page_label.cget("text") == "移除頁碼" and not app.pdf_panel.reverse.winfo_ismapped()
    app.home_button.invoke()
    app.add_paths([str(movie)])
    assert app.mode == "video" and app.selections["video"] == [str(movie)]
    app.close()

# Automatic suggestions follow list order and manual text survives changes.
root = tk.Tk()
root.withdraw()
app = ArchiveApp(root, launch=("pdf_merge", []))
mode = "pdf_merge"
panel = app.pdf_panel
custom_output = base / "自訂輸出"
panel.folders[mode].set(str(custom_output))
app.add_paths([str(first_pdf), str(second_pdf)])
assert panel.folders[mode].get() == str(custom_output)
assert panel.output_hint.cget("text").endswith(first_pdf.stem + "－合併.pdf")
panel.tree.selection_set("1")
panel.move(-1)
assert panel.output_hint.cget("text").endswith(second_pdf.stem + "－合併.pdf")
panel.names[mode].set("已改名.PDF")
panel.tree.selection_set("1")
panel.move(-1)
assert panel.names[mode].get() == "已改名.PDF"
assert panel.output_hint.cget("text").endswith("已改名.pdf")
app.last_result = Result(first_pdf, 1, 0, 0, 0)
app.update_result_buttons()
with patch.object(root, "clipboard_clear") as clear, patch.object(root, "clipboard_append") as copy:
    app.copy_button.invoke()
    clear.assert_called_once()
    copy.assert_called_once_with(str(first_pdf))
assert app.copy_button.cget("text") == "已複製"
app.switch_mode("compress")
with_dot = base / "資料.v2"
with_dot.mkdir()
app.add_paths([str(with_dot), str(source)])
assert app.name.get() == with_dot.name
app.name.set("壓縮自訂")
app.tree.selection_set("0")
app.remove_selected()
assert app.name.get() == "壓縮自訂"
app.close()

# Missing paths must never disappear silently.
root = tk.Tk()
root.withdraw()
app = ArchiveApp(root)
with patch("archive_studio.messagebox.showerror") as error:
    app.add_paths([str(base / "missing.txt")])
    error.assert_called_once()
app.close()

# The output folder becomes usable while a video job continues.
root = tk.Tk()
root.withdraw()
app = ArchiveApp(root, launch=("video", [str(movie)]))
app.active_video_output = base / "live-video-output"
app.set_busy(True)
assert app.home_button.instate(("disabled",)) and app.start_button.cget("text") == "轉檔中…"
app.update_result_buttons()
assert app.open_button.instate(("disabled",))
app.active_video_output.mkdir()
app.events.put(("batch_progress", BatchProgress(.35, 2, 4, movie)))
root.after_cancel(app.poll_job)
app.poll()
assert app.open_button.instate(("!disabled",))
assert "第 2 / 4 部" in app.status.cget("text")
with patch("archive_studio.os.startfile") as open_folder:
    app.open_button.invoke()
    open_folder.assert_called_once_with(str(app.active_video_output))
app.active_video_output = None
app.set_busy(False)
app.close()

(base / "layout-report.json").write_text(json.dumps(reports, indent=2), encoding="utf-8")
print(json.dumps(reports, indent=2))
print("DPI layouts, toolbar overlap, maximized expansion, and path import: OK")
