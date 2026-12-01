"""Photo workspace: batch queue, selected-image preview, presets, and per-file outcomes."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

import photo_engine as photos
from archive_engine import ArchiveError, Cancelled, Result
from output_naming import filename_hint, suggest_value, suggested_stem
from photo_pdf import pdf_filename
from visual_theme import BG, CHECKER, DANGER, EMPTY_INK, INK, MUTED, STAGE, SUCCESS, WARNING

PRESETS = {
    "自訂": None,
    "通用 JPG · 高畫質": ("JPG", 90, "保留原尺寸"),
    "網頁 WebP · 較小檔案": ("WebP", 80, "1920 px"),
    "PNG · 保留透明": ("PNG", 90, "保留原尺寸"),
    "分享 JPG · 長邊 1600": ("JPG", 82, "1600 px"),
}
SIZES = ("保留原尺寸", "3840 px", "2560 px", "1920 px", "1600 px", "1280 px", "自訂長邊")
QUALITY_MODE = "固定品質"
TARGET_MODE = "目標檔案大小"
PDF_FORMAT = "PDF（合併）"
DEFAULT_PDF_NAME = "照片合併"
PDF_PAGE_SIZES = {"A4": "a4", "Letter": "letter", "符合照片": "fit"}
PDF_ORIENTATIONS = {"自動": "auto", "直向": "portrait", "橫向": "landscape"}
PDF_MARGINS = {"無": "none", "窄": "small", "寬": "large"}


def size_text(value):
    value = float(value)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return (str(int(value)) if unit == "B" else "%.1f" % value) + " " + unit
        value /= 1024


def output_size_text(record, approximate=False):
    text = ("約 " if approximate else "") + size_text(record.output_bytes)
    if record.target_bytes:
        outcome = "超過目標" if record.exceeded_target else "符合目標"
        text += " · %s %s" % (outcome, size_text(record.target_bytes))
    return text


class PhotoPanel:
    def __init__(self, app, parent, persist=False):
        self.app, self.root = app, app.root
        self.sources = []
        self.loading = False
        self.alive = True
        self.result = None
        self.preview_data = None
        self.preview_version = 0
        self.preview_job = None
        self.preview_future = None
        self.preview_cancel = threading.Event()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="photo-preview")
        self.persist = persist
        self.preferences = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ArchiveStudio" / "photo-preferences.json"
        self.last_folder = str(Path.home() / "Pictures")
        self.output_chosen = False
        self.compact = False
        self.preview_is_pdf = None
        self.preset = tk.StringVar(value="通用 JPG · 高畫質")
        self.format = tk.StringVar(value="JPG")
        self.suggested_pdf_name = DEFAULT_PDF_NAME
        self.pdf_name = tk.StringVar(value=self.suggested_pdf_name)
        self.pdf_page_size = tk.StringVar(value="A4")
        self.pdf_orientation = tk.StringVar(value="自動")
        self.pdf_fit_orientation = tk.StringVar(value="依照片")
        self.pdf_margin = tk.StringVar(value="窄")
        self.quality = tk.DoubleVar(value=90)
        self.compression_mode = tk.StringVar(value=QUALITY_MODE)
        self.target_kb = tk.StringVar(value="500")
        self.resize = tk.StringVar(value="保留原尺寸")
        self.custom_edge = tk.StringVar(value="1920")
        self.metadata = tk.BooleanVar(value=False)
        self.background = tk.StringVar(value="白色背景")
        self.output = tk.StringVar(value=str(Path.home() / "Pictures" / "轉檔結果"))
        self.preview_choice = tk.StringVar(value="after")
        self._load_preferences()
        self.suggested_output = self.output.get()
        self.last_image_format = self.format.get() if self.format.get() != PDF_FORMAT else "JPG"
        self.frame = tk.Frame(parent, bg=parent.cget("bg"))
        self.build()
        self.target_kb.trace_add("write", lambda *_: self.schedule_preview())
        self.pdf_name.trace_add("write", self.update_output_hint)
        self.refresh_options(mark_custom=False)

    def _load_preferences(self):
        if not self.persist:
            return
        try:
            data = json.loads(self.preferences.read_text(encoding="utf-8"))
            if data.get("format") in (*photos.available_formats(), PDF_FORMAT):
                self.format.set(data["format"])
            for key, variable, choices in (
                    ("pdf_page_size", self.pdf_page_size, PDF_PAGE_SIZES),
                    ("pdf_orientation", self.pdf_orientation, PDF_ORIENTATIONS),
                    ("pdf_margin", self.pdf_margin, PDF_MARGINS)):
                if data.get(key) in choices:
                    variable.set(data[key])
            quality = data.get("quality", 90)
            if type(quality) is int and 1 <= quality <= 100:
                self.quality.set(quality)
            target = data.get("target_kb")
            if type(target) is int and 1 <= target <= photos.MAX_TARGET_KB:
                self.target_kb.set(str(target))
            if data.get("compression_mode") == TARGET_MODE:
                self.compression_mode.set(TARGET_MODE)
            if data.get("resize") in SIZES:
                self.resize.set(data["resize"])
            edge = str(data.get("custom_edge", "1920"))
            if edge.isdigit() and 1 <= int(edge) <= 20000:
                self.custom_edge.set(edge)
            self.metadata.set(data.get("metadata") is True)
            if data.get("background") in ("白色背景", "黑色背景"):
                self.background.set(data["background"])
            if data.get("last_folder") and Path(data["last_folder"]).is_dir():
                self.last_folder = data["last_folder"]
            if data.get("output") and Path(data["output"]).is_dir():
                self.output.set(data["output"])
                self.output_chosen = True
            self.preset.set("自訂")
        except (OSError, ValueError, TypeError):
            pass

    def save_preferences(self):
        if not self.persist:
            return
        try:
            target = self.parse_target_kb()
        except ArchiveError:
            target = 500
        data = {"format": self.format.get(), "quality": round(self.quality.get()),
                "compression_mode": self.compression_mode.get(), "target_kb": target,
                "resize": self.resize.get(), "custom_edge": self.custom_edge.get(),
                "metadata": self.metadata.get(), "background": self.background.get(),
                "last_folder": self.last_folder, "output": self.output.get(),
                "pdf_page_size": self.pdf_page_size.get(), "pdf_orientation": self.pdf_orientation.get(),
                "pdf_margin": self.pdf_margin.get()}
        try:
            self.preferences.parent.mkdir(parents=True, exist_ok=True)
            self.preferences.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    def label(self, parent, text, size=13, **kwargs):
        return self.app.label(parent, text, size=size, **kwargs)

    def build(self):
        from photo_workspace import build_workspace
        build_workspace(self)

    def adapt_layout(self, compact):
        self.compact = compact
        (self.queue_titlebar.grid_remove if compact else self.queue_titlebar.grid)()
        (self.note.grid if not compact or self.sources else self.note.grid_remove)()
        self.refresh_queue_footer()
        self.preview_info.grid()

    def pdf_active(self):
        return self.format.get() == PDF_FORMAT

    def update_output_hint(self, *_):
        if self.pdf_active():
            text = (filename_hint(pdf_filename, self.pdf_name.get(), limit=26) if self.sources else
                    "依清單順序合併，每張照片一頁。")
        elif len(self.sources) == 1:
            text = filename_hint(photos.output_filename, self.sources[0].path, self.format.get(), limit=26)
        elif self.sources:
            text = f"預計輸出  {len(self.sources)} 張 {self.format.get()} 照片"
        elif self.target_active():
            text = "自動調整品質，超過目標會標記。"
        elif self.format.get() in ("JPG", "BMP"):
            text = "JPG／BMP 會套用背景色，原圖保留。"
        else:
            text = "保留透明背景與來源資料夾結構。"
        self.note.configure(text=text)
        (self.note.grid if self.sources or not self.compact else self.note.grid_remove)()

    def pdf_options(self):
        page_size = PDF_PAGE_SIZES[self.pdf_page_size.get()]
        return {
            "page_size": page_size,
            "orientation": "auto" if page_size == "fit" else PDF_ORIENTATIONS[self.pdf_orientation.get()],
            "margin": PDF_MARGINS[self.pdf_margin.get()],
        }

    def update_action(self):
        if self.app.mode == "photos":
            self.app.start_button.configure(text="合併成 PDF" if self.pdf_active() else "開始照片轉檔")
            self.app.result_button.configure(text=self.result_action_label())

    def result_action_label(self):
        if isinstance(self.result, Result) or (self.result is None and self.pdf_active()):
            return "開啟 PDF"
        return "查看逐張結果"

    def refresh_queue_footer(self):
        if self.pdf_active():
            self.order_controls.pack(side="right")
            self.queue_footer.grid()
        else:
            self.order_controls.pack_forget()
            if self.compact:
                self.queue_footer.grid_remove()
            else:
                self.queue_footer.grid()

    def options(self):
        value = self.resize.get()
        if value == "保留原尺寸":
            edge = 0
        elif value == "自訂長邊":
            try:
                edge = int(self.custom_edge.get())
            except ValueError as exc:
                raise ArchiveError("請輸入有效的最長邊像素。") from exc
            if not 1 <= edge <= 20000:
                raise ArchiveError("最長邊請輸入 1 到 20,000。")
        else:
            edge = int(value.split()[0])
        target = self.parse_target_kb() if self.target_active() else 0
        return photos.Options(self.format.get(), round(float(self.quality.get())), edge,
                              self.metadata.get(), "white" if self.background.get()=="白色背景" else "black",
                              target_kb=target)

    def target_active(self):
        return self.format.get() in photos.LOSSY_FORMATS and self.compression_mode.get() == TARGET_MODE

    def parse_target_kb(self):
        text = self.target_kb.get().strip()
        if text.isdecimal() and len(text) <= 6:
            target = int(text)
            if 1 <= target <= photos.MAX_TARGET_KB:
                return target
        raise ArchiveError("每張目標大小請輸入 1 到 102,400 KB 的整數。")

    def quality_changed(self, value):
        self.quality_label.configure(text=str(round(float(value))))
        self.preset.set("自訂")
        self.schedule_preview()

    def apply_preset(self):
        values = PRESETS[self.preset.get()]
        if values:
            self.format.set(values[0])
            self.quality.set(values[1])
            self.compression_mode.set(QUALITY_MODE)
            self.resize.set(values[2])
            self.refresh_options(mark_custom=False)

    def refresh_options(self, mark_custom=True):
        if mark_custom:
            self.preset.set("自訂")
        pdf = self.pdf_active()
        if not pdf:
            self.last_image_format = self.format.get()
        if getattr(self.app, "photo_panel", None) is self:
            self.app.update_navigation()
        if self.preview_is_pdf != pdf:
            self.preview_is_pdf = pdf
            self.clear_preview()
            self.preview_info.configure(
                text="選取一張照片，查看 PDF 頁面。" if pdf else "選取一張照片，查看轉檔效果。",
                fg=MUTED)
            self.render_preview()
        self.tree.configure(displaycolumns=("page", "name", "bytes", "status") if pdf else
                            ("name", "bytes", "status"))
        self.after_button.configure(text="PDF 頁面" if pdf else "轉檔結果")
        self.refresh_queue_footer()
        self.update_order_controls()
        self.update_action()

        photo_controls = (self.resize_label, self.resize_combo, self.background_label,
                          self.background_combo, self.extras)
        pdf_controls = (self.pdf_name_label, self.pdf_name_entry, self.pdf_page_controls)
        if pdf:
            for widget in (*photo_controls, self.lossless_label, self.compression_combo,
                           self.quality_frame, self.target_frame):
                widget.grid_remove()
            for widget in pdf_controls:
                widget.grid()
            self.pdf_name_entry.configure(state="disabled" if self.app.busy else "normal")
            for widget in (self.pdf_page_size_combo, self.pdf_margin_combo):
                widget.configure(state="disabled" if self.app.busy else "readonly")
            fitted = self.pdf_options()["page_size"] == "fit"
            self.pdf_orientation_combo.configure(
                textvariable=self.pdf_fit_orientation if fitted else self.pdf_orientation,
                state="disabled" if fitted or self.app.busy else "readonly")
            self.update_output_hint()
            self.schedule_preview()
            return
        for widget in pdf_controls:
            widget.grid_remove()
        for widget in photo_controls:
            widget.grid()
        lossy = self.format.get() in photos.LOSSY_FORMATS
        target_active = self.target_active()
        self.compression_combo.configure(state="readonly" if lossy and not self.app.busy else "disabled")
        if lossy:
            self.lossless_label.grid_remove()
            self.compression_combo.grid()
        else:
            self.compression_combo.grid_remove()
            self.lossless_label.grid()
        self.target_entry.configure(state="disabled" if self.app.busy else "normal")
        if target_active:
            self.quality_frame.grid_remove()
            self.target_frame.grid()
        else:
            self.target_frame.grid_remove()
            self.quality_frame.grid()
        self.quality_slider.configure(state="normal" if lossy and not self.app.busy else "disabled")
        self.quality_label.configure(text=str(round(self.quality.get())) if lossy else "無損")
        self.background_combo.configure(state="readonly" if self.format.get() in ("JPG","BMP") and not self.app.busy else "disabled")
        self.metadata_button.configure(state="normal" if self.format.get()!="BMP" and not self.app.busy else "disabled")
        if self.resize.get()=="自訂長邊":
            self.custom_frame.pack(side="right")
        else:
            self.custom_frame.pack_forget()
        self.update_output_hint()
        self.schedule_preview()

    def choose_files(self):
        paths = filedialog.askopenfilenames(parent=self.root, title="加入要轉換的照片", initialdir=self.last_folder,
            filetypes=[("照片", "*.jpg *.jpeg *.jfif *.png *.webp *.heic *.heif *.avif *.bmp *.tif *.tiff *.gif"), ("所有檔案", "*")])
        if paths:
            self.add_paths(paths)

    def choose_folder(self):
        path = filedialog.askdirectory(parent=self.root, title="加入照片資料夾（含子資料夾）", initialdir=self.last_folder)
        if path:
            self.add_paths([path])

    def choose_output(self):
        path = filedialog.askdirectory(parent=self.root, title="選擇照片輸出位置")
        if path:
            self.output.set(path)
            self.output_chosen=True

    def add_paths(self, paths):
        if self.app.busy or self.loading or not paths:
            return
        self.loading=True
        self.app.start_button.configure(state="disabled")
        self.add_button.configure(state="disabled")
        self.folder_button.configure(state="disabled")
        self.count.configure(text="正在尋找照片…")
        self.update_order_controls()
        inputs=list(paths)
        def worker():
            try:
                discovery=photos.discover(inputs)
                self.app.events.put(("photo_added", (discovery,inputs)))
            except Exception as exc:
                self.app.events.put(("photo_add_error",str(exc)))
        threading.Thread(target=worker,daemon=True).start()

    def handle_event(self, event, data):
        if not self.alive:
            return
        if event in ("photo_added","photo_add_error"):
            self.loading=False
            self.add_button.configure(state="normal")
            self.folder_button.configure(state="normal")
            self.app.update_start_state()
            self.update_order_controls()
        if event=="photo_added":
            discovery,inputs=data
            was_empty = not self.sources
            known={os.path.normcase(str(s.path)) for s in self.sources}
            incoming = [source for source in discovery.sources if os.path.normcase(str(source.path)) not in known]
            if len(self.sources) + len(incoming) > photos.MAX_FILES:
                self.count.configure(text="照片數量超過上限，這次加入已取消。")
                messagebox.showerror("照片太多", "單批最多加入 10,000 張照片，請分批處理。", parent=self.root)
                return
            for source in discovery.sources:
                if os.path.normcase(str(source.path)) not in known:
                    self.sources.append(source)
                    known.add(os.path.normcase(str(source.path)))
            first=Path(inputs[0])
            self.last_folder=str(first if first.is_dir() else first.parent)
            if was_empty and self.sources and not self.output_chosen:
                self.suggested_output = suggest_value(self.output, self.suggested_output,
                                                      str(first.parent / "照片轉檔結果"))
            self.rebuild()
            if discovery.skipped:
                self.count.configure(text=self.count.cget("text")+" · 略過 %d 個非照片／連結"%discovery.skipped)
            if not discovery.sources:
                self.app.status.configure(text="這些項目裡沒有可加入的照片。",fg=MUTED)
            self.app.update_start_state()
        elif event=="photo_add_error":
            self.count.configure(text="加入失敗")
            messagebox.showerror("無法加入照片",data,parent=self.root)
        elif event=="photo_preview":
            generation,result,error=data
            if generation!=self.preview_version:
                if result:
                    result.before.close(); result.after.close()
                return
            self.clear_preview()
            self.preview_data=result
            if error:
                self.preview_info.configure(text=error, fg=DANGER)
                self.render_preview()
            else:
                ow, oh = result.original_size
                if self.pdf_active():
                    selected = self.tree.selection()
                    page = int(selected[0]) + 1 if selected else 1
                    text = "第 %d 頁 · %s · 原圖 %d × %d" % (page, self.pdf_page_size.get(), ow, oh)
                else:
                    nw, nh = result.output_size
                    text = "原圖 %d × %d · %s\n輸出 %d × %d · %s" % (
                        ow, oh, size_text(result.input_bytes), nw, nh, output_size_text(result, approximate=True))
                self.preview_info.configure(text=text, fg=WARNING if result.exceeded_target else MUTED)
                self.render_preview()
        elif event=="photo_item":
            index,item=data
            iid=str(index)
            if self.tree.exists(iid):
                status={"done":"超過目標 · "+size_text(item.output_bytes) if item.exceeded_target else
                        "完成 · "+size_text(item.output_bytes),"error":"失敗","cancelled":"已取消","pending":"尚未處理"}[item.status]
                values=list(self.tree.item(iid,"values")); values[2]=status
                self.tree.item(iid,values=values,tags=("above_target" if item.exceeded_target else item.status,))
                self.tree.see(iid)

    def rebuild(self, selected=None):
        name = suggested_stem(self.sources[0].path.stem, "照片合併") if self.sources else DEFAULT_PDF_NAME
        self.suggested_pdf_name = suggest_value(self.pdf_name, self.suggested_pdf_name, name)
        self.update_output_hint()
        self.tree.delete(*self.tree.get_children())
        for index,source in enumerate(self.sources):
            try: size=size_text(source.path.stat().st_size)
            except OSError: size="無法讀取"
            self.tree.insert("","end",iid=str(index),values=(source.path.name,size,"待處理",index+1),
                             tags=("alternate",) if index%2 else ())
        self.app.selections["photos"]=[str(source.path) for source in self.sources]
        self.count.configure(text="%d 張照片"%len(self.sources))
        if self.sources:
            self.empty.place_forget()
            items = tuple(str(i) for i in sorted(selected)) if selected else ("0",)
            self.tree.selection_set(items)
            if selected:
                self.tree.focus(items[0])
                self.tree.see(items[0])
            self.schedule_preview()
        else:
            self.empty.place(relx=.5,rely=.6,anchor="center")
            self.preview_version+=1
            self.clear_preview()
            self.canvas.delete("all")
            self.preview_info.configure(text="選取一張照片即可預覽。", fg=MUTED)
            self.render_preview()
        self.app.update_start_state()
        self.update_order_controls()

    def selection_changed(self, _event=None):
        self.update_order_controls()
        self.schedule_preview()

    def update_order_controls(self):
        selection = {int(i) for i in self.tree.selection()}
        enabled = self.pdf_active() and not self.loading and not self.app.busy
        for step, button in ((-1, self.move_up), (1, self.move_down)):
            can_move = enabled and any(
                0 <= index + step < len(self.sources) and index + step not in selection
                for index in selection
            )
            button.configure(state="normal" if can_move else "disabled")

    def move_selected(self, step):
        if not self.pdf_active() or self.app.busy or self.loading:
            return
        selection = {int(i) for i in self.tree.selection()}
        moved = False
        for index in sorted(selection, reverse=step > 0):
            neighbor = index + step
            if 0 <= neighbor < len(self.sources) and neighbor not in selection:
                self.sources[index], self.sources[neighbor] = self.sources[neighbor], self.sources[index]
                selection.remove(index)
                selection.add(neighbor)
                moved = True
        if moved:
            self.rebuild(selection)
        return "break"

    def remove_selected(self):
        if self.app.busy or self.loading: return
        selected={int(i) for i in self.tree.selection()}
        self.sources=[s for i,s in enumerate(self.sources) if i not in selected]
        self.rebuild()

    def clear(self):
        if not self.app.busy and not self.loading:
            self.sources=[]
            self.rebuild()

    def select_all(self,event=None):
        self.tree.selection_set(self.tree.get_children())
        return "break"

    def schedule_preview(self):
        if not self.alive: return
        self.preview_cancel.set()
        self.preview_cancel = threading.Event()
        if self.preview_job:
            self.root.after_cancel(self.preview_job)
        self.preview_version+=1
        self.preview_job=self.root.after(300,self.start_preview)

    def start_preview(self):
        self.preview_job=None
        selected=self.tree.selection()
        if not selected or self.app.busy: return
        source=self.sources[int(selected[0])].path
        generation=self.preview_version
        cancel=self.preview_cancel
        pdf = self.pdf_active()
        try:
            options = self.pdf_options() if pdf else self.options()
        except ArchiveError as exc:
            self.clear_preview()
            self.preview_info.configure(text=str(exc), fg=DANGER)
            self.render_preview()
            return
        if pdf:
            text = "正在產生 PDF 頁面預覽…"
        else:
            text = "正在計算目標大小的預覽…" if options.target_bytes else "正在產生轉檔預覽…"
        self.preview_info.configure(text=text, fg=MUTED)
        if self.preview_future:
            self.preview_future.cancel()
        def worker():
            try:
                if pdf:
                    from photo_pdf import preview_pdf_page
                    result = preview_pdf_page(source, **options, cancel=cancel)
                else:
                    result = photos.preview(source, options, cancel)
                self.app.events.put(("photo_preview",(generation,result,None)))
            except Exception as exc:
                self.app.events.put(("photo_preview",(generation,None,str(exc))))
        self.preview_future=self.executor.submit(worker)

    def clear_preview(self):
        if self.preview_data:
            self.preview_data.before.close()
            self.preview_data.after.close()
            self.preview_data = None

    def render_preview(self):
        if not self.alive: return
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        self.preview_info.configure(wraplength=max(self.app.px(160),self.preview_frame.winfo_width()-self.app.px(28)))
        if not self.preview_data:
            self.canvas.delete("all")
            self.canvas.create_image(width/2,height/2-self.app.px(18),image=self.app.visuals.icon("photos",50,EMPTY_INK))
            text = "選取照片，查看 PDF 頁面" if self.pdf_active() else "選取照片，查看轉檔效果"
            self.canvas.create_text(width/2,height/2+self.app.px(27),text=text,fill=MUTED,font=self.app.font(12))
            return
        image=self.preview_data.before if self.preview_choice.get()=="before" else self.preview_data.after
        thumb=image.copy()
        width=max(1,self.canvas.winfo_width()-self.app.px(12))
        height=max(1,self.canvas.winfo_height()-self.app.px(12))
        thumb.thumbnail((width,height),Image.Resampling.LANCZOS)
        self.tk_preview=ImageTk.PhotoImage(thumb,master=self.root)
        self.canvas.delete("all")
        if thumb.mode == "RGBA" and thumb.getextrema()[3][0] < 255:
            x0=(self.canvas.winfo_width()-thumb.width)/2
            y0=(self.canvas.winfo_height()-thumb.height)/2
            step=self.app.px(12)
            for y in range(0,thumb.height,step):
                for x in range(0,thumb.width,step):
                    self.canvas.create_rectangle(x0+x,y0+y,x0+min(x+step,thumb.width),y0+min(y+step,thumb.height),
                        fill="white" if ((x//step+y//step)%2==0) else CHECKER,outline="")
        self.canvas.create_image(self.canvas.winfo_width()/2,self.canvas.winfo_height()/2,image=self.tk_preview)
        thumb.close()

    def set_busy(self,value):
        for widget in (self.add_button,self.folder_button,self.remove_button,self.clear_button,self.browse_button):
            widget.configure(state="disabled" if value else "normal")
        for widget in (self.preset_combo,self.format_combo,self.resize_combo):
            widget.configure(state="disabled" if value else "readonly")
        self.output_entry.configure(state="disabled" if value else "normal")
        self.custom_entry.configure(state="disabled" if value else "normal")
        self.refresh_options(mark_custom=False)

    def show_preview(self):
        if not self.preview_data:
            return
        win = tk.Toplevel(self.root)
        pdf = self.pdf_active()
        win.title("照片預覽 · 原圖與 PDF 頁面" if pdf else "照片預覽 · 原圖與轉檔結果")
        p = self.app.px
        width = min(p(1060), self.root.winfo_screenwidth() - p(80))
        height = min(p(700), self.root.winfo_screenheight() - p(100))
        win.geometry("%dx%d" % (width, height))
        win.configure(bg=BG)
        win.grid_rowconfigure(1, weight=1)
        for col in range(2):
            win.grid_columnconfigure(col, weight=1, uniform="preview")
        data = self.preview_data
        images = [data.before.copy(), data.after.copy()]
        original = "原圖 · %d × %d · %s" % (*data.original_size, size_text(data.input_bytes))
        if pdf:
            converted = "PDF 頁面 · " + self.pdf_page_size.get()
        else:
            converted = "轉檔預覽 · %d × %d · %s" % (*data.output_size, output_size_text(data, approximate=True))
        canvases = []
        for index, title in enumerate((original, converted)):
            self.label(win, title, 13, bold=True).grid(row=0, column=index, sticky="ew", padx=p(14), pady=p(14))
            canvas = tk.Canvas(win, background=STAGE, highlightthickness=0)
            canvas.grid(row=1, column=index, sticky="nsew", padx=p(10), pady=(0, p(14)))
            canvases.append(canvas)
        references = {}
        def render(event=None):
            for index, canvas in enumerate(canvases):
                thumb = images[index].copy()
                thumb.thumbnail((max(1,canvas.winfo_width()-p(15)),max(1,canvas.winfo_height()-p(15))), Image.Resampling.LANCZOS)
                references[index] = ImageTk.PhotoImage(thumb, master=win)
                canvas.delete("all")
                canvas.create_image(canvas.winfo_width()/2,canvas.winfo_height()/2,image=references[index])
                thumb.close()
        for canvas in canvases:
            canvas.bind("<Configure>", render)
        def close():
            for image in images:
                image.close()
            win.destroy()
        win.protocol("WM_DELETE_WINDOW", close)

    def start(self):
        if self.loading or not self.sources:
            return
        pdf = self.pdf_active()
        output = self.output.get()
        name = self.pdf_name.get()
        try:
            if not output.strip():
                raise ArchiveError("請選擇照片儲存位置。")
            if pdf:
                from photo_pdf import export_pdf
                name = pdf_filename(name)
                options = self.pdf_options()
            else:
                options = self.options()
                options.validate()
        except ArchiveError as exc:
            messagebox.showerror("請檢查照片設定",str(exc),parent=self.root); return
        sources = tuple(self.sources)
        self.preview_version += 1
        self.preview_cancel.set()
        if self.preview_future:
            self.preview_future.cancel()
        self.result=None
        self.app.last_result=None
        self.app.mode_results["photos"] = None
        self.app.open_button.configure(state="disabled")
        self.app.result_button.configure(state="disabled")
        for iid in self.tree.get_children():
            values=list(self.tree.item(iid,"values")); values[2]="待處理"
            self.tree.item(iid,values=values,tags=())
        self.app.cancel.clear()
        self.app.progress["value"]=0
        self.app.percent.configure(text="0%")
        self.app.status.configure(text="正在合併 PDF…" if pdf else "正在轉換照片…",fg=INK)
        self.app.detail.configure(text="依目前的清單順序輸出頁面。" if pdf else
                                  "完成的照片會保留；取消後可查看逐張結果。")
        self.save_preferences()
        self.app.set_busy(True)
        def worker():
            try:
                def progress(*data):
                    self.app.events.put(("progress", data))

                if pdf:
                    result = export_pdf(sources, output, name, **options, progress=progress,
                                        cancel=self.app.cancel)
                else:
                    result = photos.convert_batch(
                        sources, output, options, progress=progress,
                        item_callback=lambda *data: self.app.events.put(("photo_item", data)),
                        cancel=self.app.cancel)
                self.app.events.put(("done",result))
            except Cancelled as exc:
                self.app.events.put(("cancelled",str(exc)))
            except Exception as exc:
                self.app.events.put(("error",str(exc)))
        threading.Thread(target=worker,daemon=True).start()

    def finish(self,result):
        self.result=result
        if isinstance(result, Result):
            for row in self.tree.get_children():
                self.tree.set(row, "status", "已加入 PDF")
                self.tree.item(row, tags=("done",))
            self.app.status.configure(text="PDF 已完成 · %d 頁" % result.files, fg=SUCCESS)
            self.app.detail.configure(text="%s · %s" % (result.path.name, size_text(result.output_bytes)))
            self.app.percent.configure(text="100%")
            self.app.progress["value"] = 100
            self.app.result_button.configure(text=self.result_action_label(), state="normal")
            return
        if result.cancelled:
            text="已取消 · 完成 %d 張，失敗 %d 張"%(result.files,result.failures)
            color=MUTED
        else:
            text="完成 %d 張照片"%result.files
            if result.failures: text+=" · %d 張失敗（查看結果）"%result.failures
            color=SUCCESS if not result.failures else DANGER
        if result.above_target:
            text += " · %d 張超過目標" % result.above_target
            if not result.failures:
                color = WARNING
        self.app.status.configure(text=text,fg=color)
        self.app.detail.configure(text="%s → %s · %.1f 秒 · 原始照片保留"%(size_text(result.original_bytes),size_text(result.output_bytes),result.seconds))
        self.app.percent.configure(text="已取消" if result.cancelled else "100%")
        self.app.progress["value"]=100 if not result.cancelled else self.app.progress["value"]
        self.app.result_button.configure(state="normal")

    def open_pdf(self):
        if isinstance(self.result, Result):
            try:
                os.startfile(str(self.result.path))
            except OSError as exc:
                messagebox.showerror("無法開啟 PDF", str(exc), parent=self.root)

    def show_results(self):
        if not self.result:
            return
        if isinstance(self.result, Result):
            self.open_pdf()
            return
        win=tk.Toplevel(self.root)
        win.title("照片轉檔結果")
        win.geometry("%dx%d"%(self.app.px(800),self.app.px(440)))
        win.configure(bg=BG)
        rows=tk.Frame(win,bg=BG)
        rows.pack(fill="both",expand=True,padx=self.app.px(14),pady=self.app.px(14))
        tree=ttk.Treeview(rows,columns=("source","status","detail"),show="headings")
        for key,title,width in (("source","照片",230),("status","結果",80),("detail","輸出檔案／原因",440)):
            tree.heading(key,text=title); tree.column(key,width=self.app.px(width),minwidth=self.app.px(60))
        scroll=ttk.Scrollbar(rows,orient="vertical",command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left",fill="both",expand=True)
        scroll.pack(side="right",fill="y")
        for index,item in enumerate(self.result.items):
            status={"done":"完成","error":"失敗","cancelled":"已取消","pending":"尚未處理"}[item.status]
            if item.exceeded_target:
                status = "超過目標"
            detail=str(item.output) if item.status=="done" else item.message
            tree.insert("","end",iid=str(index),values=(item.source.name,status,detail))
        detail=tk.Text(win,height=3,wrap="word",font=self.app.font(12),relief="flat")
        detail.pack(fill="x",padx=self.app.px(14),pady=(0,self.app.px(12)))
        def select(event=None):
            selected=tree.selection()
            if selected:
                item=self.result.items[int(selected[0])]
                summary = str(item.output) if item.output else item.message
                if item.status == "done":
                    summary += "\n輸出大小 " + output_size_text(item)
                detail.delete("1.0","end")
                detail.insert("1.0", str(item.source) + "\n" + summary)
        tree.bind("<<TreeviewSelect>>",select)
        def open_selected(event=None):
            selected=tree.selection()
            if selected:
                item=self.result.items[int(selected[0])]
                if item.status=="done" and item.output:
                    try: os.startfile(str(item.output))
                    except OSError as exc: messagebox.showerror("無法開啟照片",str(exc),parent=win)
        tree.bind("<Double-1>",open_selected)

    def close(self):
        self.alive=False
        self.preview_cancel.set()
        if self.preview_job:
            self.root.after_cancel(self.preview_job)
            self.preview_job=None
        if self.preview_future: self.preview_future.cancel()
        self.executor.shutdown(wait=False,cancel_futures=True)
        self.save_preferences()
        self.clear_preview()
