"""Traditional Chinese Windows desktop UI for Archive Studio."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
import webbrowser

from app_version import VERSION
from archive_batch import BatchResult, run_batch
import archive_engine as engine
from output_naming import display_filename, filename_hint, suggest_value, suggested_stem
from photo_panel import PDF_FORMAT, PhotoPanel
from pdf_workspace import PDF_MODES, PDF_PAGE_SETTINGS, ROTATION_ANGLES, PdfWorkspace
import photo_engine as photos
from tool_home import TOOLS, ToolHome
import video_engine as video
from visual_theme import BG, DANGER, INK, MUTED, NAV, ROW_ALT, SUCCESS, Card, Visuals

APP_NAME = "Archive Studio 檔案工具"
MODES = {
    "compress": ("壓縮檔案", "將檔案與資料夾打包，選擇適合的壓縮格式。", "開始壓縮"),
    "extract": ("解壓縮", "選擇壓縮包，將內容完整展開到新的資料夾。", "開始解壓縮"),
    "convert": ("轉換格式", "保留壓縮包內的檔案結構，轉成另一種壓縮格式。", "開始轉換"),
    "photos": ("照片轉檔", "批次轉換、縮小照片，先預覽再輸出。", "開始照片轉檔"),
    "video": ("影片轉檔", "將 MPG 或 MPEG 影片轉成 MP4。", "轉成 MP4"),
    "pdf_merge": ("合併 PDF", "", "合併 PDF"),
    "pdf_extract": ("擷取 PDF 頁面", "", "擷取頁面"),
    "pdf_rotate": ("旋轉 PDF 頁面", "", "旋轉 PDF"),
    "pdf_remove": ("移除 PDF 頁面", "", "移除頁面"),
    "pdf_reorder": ("重排 PDF 頁面", "", "重排頁面"),
}
HOME = "home"
ARCHIVE_FOLDERS = {"compress": "壓縮結果", "extract": "解壓縮結果",
                   "convert": "壓縮包轉檔結果", "video": "影片轉檔結果"}
DEFAULT_ARCHIVE_NAME = "我的壓縮包"
DEFAULT_ARCHIVE_FOLDER = str(Path.home() / "Downloads" / "Archive Studio")
NAV_LABELS = ("壓縮", "解壓縮", "格式互轉", "照片轉檔", "照片轉 PDF", "影片轉 MP4")


def infer_tool(values):
    if not values:
        return HOME
    paths = [Path(value) for value in values]
    if all(path.is_file() and path.suffix.casefold() == ".pdf" for path in paths):
        return "pdf_merge" if len(paths) > 1 else "pdf_extract"
    if all(path.is_file() and path.suffix.lower() in photos.EXTENSIONS for path in paths):
        return "photos"
    if all(path.is_file() and path.name.lower().endswith(engine.READ_SUFFIXES) for path in paths):
        return "extract"
    if all(path.is_file() and path.suffix.lower() in video.EXTENSIONS for path in paths):
        return "video"
    return "compress"


def readable_size(size):
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return (str(int(value)) if unit == "B" else "%.1f" % value) + " " + unit
        value /= 1024


class WindowsDrop:
    """Use Windows shell file drops; no additional runtime dependency."""
    def __init__(self, widget, events):
        self.hwnd = None
        if sys.platform != "win32":
            return
        user = ctypes.WinDLL("user32", use_last_error=True)
        shell = ctypes.WinDLL("shell32", use_last_error=True)
        pointer = ctypes.c_ssize_t
        self.proc_type = ctypes.WINFUNCTYPE(pointer, wintypes.HWND, wintypes.UINT,
                                           wintypes.WPARAM, wintypes.LPARAM)
        user.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        user.GetAncestor.restype = wintypes.HWND
        user.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, pointer]
        user.SetWindowLongPtrW.restype = pointer
        user.CallWindowProcW.argtypes = [pointer, wintypes.HWND, wintypes.UINT,
                                         wintypes.WPARAM, wintypes.LPARAM]
        user.CallWindowProcW.restype = pointer
        shell.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
        shell.DragAcceptFiles.restype = None
        shell.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT,
                                        wintypes.LPWSTR, wintypes.UINT]
        shell.DragQueryFileW.restype = wintypes.UINT
        shell.DragFinish.argtypes = [wintypes.HANDLE]
        shell.DragFinish.restype = None
        widget.update_idletasks()
        self.hwnd = user.GetAncestor(widget.winfo_id(), 2)

        def window_proc(hwnd, message, wparam, lparam):
            if message == 0x233:  # WM_DROPFILES
                paths = []
                try:
                    count = shell.DragQueryFileW(wparam, 0xFFFFFFFF, None, 0)
                    for index in range(count):
                        length = shell.DragQueryFileW(wparam, index, None, 0)
                        buffer = ctypes.create_unicode_buffer(length + 1)
                        if shell.DragQueryFileW(wparam, index, buffer, length + 1):
                            paths.append(buffer.value)
                finally:
                    shell.DragFinish(wparam)
                # Tk can be dispatching the native message. Even scheduling work
                # with after_idle here re-enters Tcl and can abort the process.
                if paths:
                    events.put(("drop_paths", paths))
                return 0
            return user.CallWindowProcW(self.original, hwnd, message, wparam, lparam)

        self.callback = self.proc_type(window_proc)
        self.original = user.SetWindowLongPtrW(
            self.hwnd, -4, ctypes.cast(self.callback, ctypes.c_void_p).value)
        if not self.original:
            raise ctypes.WinError(ctypes.get_last_error())
        shell.DragAcceptFiles(self.hwnd, True)
        self.user, self.shell = user, shell

    def close(self):
        if self.hwnd:
            self.shell.DragAcceptFiles(self.hwnd, False)
            self.user.SetWindowLongPtrW(self.hwnd, -4, self.original)
            self.hwnd = None


class ArchiveApp:
    def __init__(self, root, launch=None, ui_scale=None, persist_preferences=None):
        self.root = root
        self.scale = ui_scale or max(1.0, float(root.winfo_fpixels("1i")) / 96)
        self.mode = "compress"
        self.selections = {key: [] for key in MODES}
        self.busy = False
        self.cancel = threading.Event()
        self.events = queue.Queue()
        self.last_result = None
        self.mode_results = {key: None for key in MODES}
        self.persist_preferences = bool(getattr(sys, "frozen", False)) if persist_preferences is None else persist_preferences
        self.last_input_dir = str(Path.home())
        self.output_chosen = False
        self.archive_options = {}
        self.archive_defaults = {}
        self.active_video_output = None
        self.name = tk.StringVar(value=DEFAULT_ARCHIVE_NAME)
        self.batch_name = tk.StringVar(value="各自使用來源檔名")
        self.output = tk.StringVar(value=DEFAULT_ARCHIVE_FOLDER)
        self.format = tk.StringVar(value="ZIP")
        self.video_format = tk.StringVar(value="MP4")
        self.video_tools = video.find_tools()
        self.level = tk.StringVar(value="標準 · 速度與大小平衡")
        root.title(APP_NAME + "  " + VERSION)
        root.configure(bg=BG)
        width, height = root.winfo_screenwidth(), root.winfo_screenheight()
        if sys.platform == "win32":
            work = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(work), 0):
                width, height = work.right - work.left, work.bottom - work.top
        w, h = min(self.px(1120), width - self.px(48)), min(self.px(800), height - self.px(42))
        root.geometry("%dx%d" % (w, h))
        root.minsize(min(self.px(820), w), min(self.px(680), h))
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.option_add("*Font", self.font())
        self.compact = None
        self.setup_styles()
        self.build()
        self.switch_mode("compress")
        root.bind("<Configure>", self.adapt_layout, add="+")
        root.bind("<Control-o>", lambda event: self.choose_files() if not self.busy else None)
        root.bind("<Control-Shift-O>", lambda event: self.choose_folder() if not self.busy else None)
        root.bind("<Control-Return>", lambda event: self.start())
        root.bind("<Escape>", lambda event: self.cancel_work() if self.busy else None)
        self.poll_job = self.root.after(80, self.poll)
        self.drop = None
        try:
            self.drop = WindowsDrop(root, self.events)
        except (OSError, AttributeError):
            self.drop_hint.configure(text="點選「加入檔案」或「加入資料夾」開始")
        if launch:
            mode, paths = launch
            self.switch_mode(mode)
            if paths:
                self.add_paths(paths)

    def px(self, value):
        return max(1, round(value * self.scale))

    def font(self, size=14, bold=False):
        return ("Microsoft JhengHei UI", -self.px(size), "bold" if bold else "normal")

    def setup_styles(self):
        self.visuals = Visuals(self)
        self.visuals.apply()

    def label(self, parent, text, size=14, color=INK, bold=False, **kwargs):
        return tk.Label(parent, text=text, font=self.font(size, bold), fg=color,
                        bg=parent.cget("bg"), anchor="w", bd=0, highlightthickness=0,padx=0,pady=0,**kwargs)

    def build(self):
        p = self.px
        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=p(24), pady=p(20))
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(2, weight=1)
        header = tk.Frame(body, bg=BG)
        header.grid(row=0, column=0, sticky="ew", pady=(0, p(16)))
        header.grid_columnconfigure(1, weight=1)
        brand_icon = tk.Label(header, image=self.visuals.icon("brand",42), bg=BG, bd=0)
        brand_icon.grid(row=0,column=0,rowspan=2,padx=(0,p(12)))
        self.brand = self.label(header, "Archive Studio", 23, INK, True)
        self.brand.configure(font=("Segoe UI",-p(24),"bold"))
        self.brand.grid(row=0, column=1, sticky="w")
        self.integration_button = ttk.Button(header, text="Windows 整合", style="Ghost.TButton",
            image=self.visuals.icon("settings",17,MUTED),compound="left",command=self.install_integration)
        self.integration_button.grid(row=0, column=3, rowspan=2, sticky="e",padx=(p(8),0))
        self.home_button = ttk.Button(header, text="工具首頁", style="Footer.TButton",
            image=self.visuals.icon("home",17), compound="left", command=lambda: self.open_tool(HOME))
        self.home_button.grid(row=0, column=2, rowspan=2, sticky="e", padx=(p(12), 0))
        self.header_subtitle = self.label(header, "檔案在本機處理", 12, MUTED)
        self.header_subtitle.grid(
            row=1, column=1, sticky="w", pady=(p(2), 0))
        nav_card = self.nav_card = Card(body,p,color=NAV,outline=NAV,radius=14,inset=4)
        nav_card.grid(row=1,column=0,sticky="ew",pady=(0,p(14)))
        navrow = nav_card.content
        self.nav = {}
        for index, ((key, *_style), text) in enumerate(zip(TOOLS, NAV_LABELS)):
            navrow.grid_columnconfigure(index, weight=1)
            button = ttk.Button(navrow, text=text, style="Mode.TButton", image=self.visuals.icon(key,16),compound="left",
                                command=lambda k=key: self.open_tool(k))
            button.grid(row=0, column=index, sticky="ew",
                        padx=(0 if index == 0 else p(3), 0 if index == len(TOOLS) - 1 else p(3)))
            self.nav[key] = button
        files_card = Card(body,p)
        files_card.grid(row=2, column=0, sticky="nsew", pady=(0, p(12)))
        files = files_card.content
        files.grid_columnconfigure(0, weight=1)
        files.grid_rowconfigure(2, weight=1)
        titlebar = self.files_titlebar = tk.Frame(files, bg="white")
        titlebar.grid(row=0, column=0, sticky="ew", padx=p(16), pady=(p(12), p(8)))
        titlebar.grid_columnconfigure(0, weight=1)
        self.files_title = self.label(titlebar, "待處理檔案", 14, INK, True)
        self.files_title.grid(row=0, column=0, sticky="w")
        self.count = self.label(titlebar, "尚未加入", 12, MUTED)
        self.count.grid(row=0, column=1, sticky="e")
        bar = tk.Frame(files, bg="white")
        bar.grid(row=1, column=0, sticky="ew", padx=p(16), pady=(0, p(10)))
        self.add_button = ttk.Button(bar, text="加入檔案", style="Secondary.TButton",image=self.visuals.icon("add",16),compound="left",command=self.choose_files)
        self.add_button.pack(side="left")
        self.inspect_button = ttk.Button(bar, text="查看內容", command=self.inspect_selected)
        self.ffmpeg_button = ttk.Button(bar, text="選擇 FFmpeg", command=self.choose_video_tools)
        self.download_ffmpeg = ttk.Button(bar, text="取得 FFmpeg", style="Quiet.TButton",
                                           command=lambda: webbrowser.open(video.DOWNLOAD_PAGE))
        self.folder_button = ttk.Button(bar, text="加入資料夾",image=self.visuals.icon("folder",16,MUTED),compound="left",command=self.choose_folder)
        self.folder_button.pack(side="left", padx=(p(8), 0))
        self.remove_button = ttk.Button(bar, text="移出清單", style="Quiet.TButton",command=self.remove_selected)
        self.remove_button.pack(side="right")
        self.clear_button = ttk.Button(bar, text="清空",style="Quiet.TButton",command=self.clear_list)
        self.clear_button.pack(side="right", padx=(0, p(8)))
        tree_frame = tk.Frame(files, bg="white")
        tree_frame.grid(row=2, column=0, sticky="nsew", padx=p(16))
        self.tree = ttk.Treeview(tree_frame, columns=("name", "kind", "size"),
                                show="headings", height=6, selectmode="extended")
        self.tree.heading("name", text="檔案名稱", anchor="w")
        self.tree.heading("kind", text="類型", anchor="w")
        self.tree.heading("size", text="大小", anchor="e")
        self.tree.tag_configure("alternate", background=ROW_ALT)
        self.tree.column("name", width=p(420), minwidth=p(170))
        self.tree.column("kind", width=p(90), stretch=False)
        self.tree.column("size", width=p(105), stretch=False, anchor="e")
        scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Delete>", lambda event: self.remove_selected())
        self.tree.bind("<Control-a>", lambda event: self.tree.selection_set(self.tree.get_children()))
        self.tree.bind("<<TreeviewSelect>>", lambda event: self.update_inspector_state())
        scroll.pack(side="right", fill="y")
        self.empty_state = ttk.Button(tree_frame, text="選取檔案", style="Primary.TButton",
                                      image=self.visuals.icon("add", 18, "white"), compound="left",
                                      command=self.choose_files)
        self.empty_state.place(relx=0.5, rely=0.61, anchor="center")
        self.drop_hint = self.label(files, "將檔案或資料夾拖到這裡，或使用上方按鈕加入。", 12, MUTED)
        self.drop_hint.grid(row=3, column=0, sticky="ew", padx=p(16), pady=(p(8), p(10)))
        self.title = self.files_title
        self.subtitle = self.drop_hint

        settings_card = Card(body,p)
        settings_card.grid(row=3, column=0, sticky="ew", pady=(0, p(12)))
        settings = settings_card.content
        settings.grid_columnconfigure(0, weight=1)
        self.label(settings, "輸出設定", 14, INK, True).grid(
            row=0, column=0, sticky="w", padx=p(16), pady=(p(12), p(8)))
        row = tk.Frame(settings, bg="white")
        row.grid(row=1, column=0, sticky="ew", padx=p(16))
        row.grid_columnconfigure(0, weight=3)
        row.grid_columnconfigure(1, weight=1)
        row.grid_columnconfigure(2, weight=2)
        self.name_label = self.label(row, "壓縮包名稱", 12, MUTED)
        self.name_label.grid(row=0, column=0, sticky="w", pady=(0, p(4)))
        self.name_entry = ttk.Entry(row, textvariable=self.name, width=22, font=self.font())
        self.name_entry.grid(row=1, column=0, sticky="ew", padx=(0, p(12)))
        self.label(row, "格式", 12, MUTED).grid(row=0, column=1, sticky="w", pady=(0, p(4)))
        self.format_combo = ttk.Combobox(row, textvariable=self.format,
                                        values=list(engine.FORMATS), state="readonly", width=9, font=self.font())
        self.format_combo.grid(row=1, column=1, sticky="ew", padx=(0, p(12)))
        self.format_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh_format())
        self.level_label = self.label(row, "壓縮程度", 12, MUTED)
        self.level_label.grid(row=0, column=2, sticky="w", pady=(0, p(4)))
        self.level_combo = ttk.Combobox(row, textvariable=self.level, state="readonly", width=23, font=self.font(),
                                       values=("快速 · 優先節省時間", "標準 · 速度與大小平衡",
                                               "最小 · 花較多時間壓縮"))
        self.level_combo.grid(row=1, column=2, sticky="ew")
        self.format_note = self.label(settings, "", 12, MUTED)
        self.format_note.grid(row=2, column=0, sticky="ew", padx=p(16), pady=(p(6), p(8)))
        outputrow = tk.Frame(settings, bg="white")
        outputrow.grid(row=3, column=0, sticky="ew", padx=p(16), pady=(0, p(12)))
        outputrow.grid_columnconfigure(1, weight=1)
        self.label(outputrow, "儲存位置", 12, MUTED).grid(row=0, column=0, padx=(0, p(10)))
        self.output_entry = ttk.Entry(outputrow, textvariable=self.output, width=25, font=self.font())
        self.output_entry.grid(row=0, column=1, sticky="ew")
        self.browse_button = ttk.Button(outputrow, text="瀏覽…", command=self.choose_output)
        self.browse_button.grid(row=0, column=2, padx=(p(8), 0))
        self.output_entry.bind("<KeyRelease>", lambda e: setattr(self, "output_chosen", True))
        self.archive_output_hint = self.label(settings, "", 12, MUTED)
        self.archive_output_hint.grid(row=4, column=0, sticky="ew", padx=p(16), pady=(0, p(7)))
        self.name.trace_add("write", self.update_archive_output_hint)
        self.format.trace_add("write", self.update_archive_output_hint)

        bottom = self.footer = tk.Frame(body, bg=BG)
        bottom.grid(row=4, column=0, sticky="ew")
        bottom.grid_columnconfigure(0, weight=1)
        self.status = self.label(bottom, "準備就緒", 13, INK, True)
        self.status.grid(row=0, column=0, sticky="ew")
        self.percent = self.label(bottom, "0%", 12, MUTED)
        self.percent.grid(row=0, column=1, sticky="e")
        self.progress = ttk.Progressbar(bottom, maximum=100, mode="determinate")
        self.progress.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(p(7), p(7)))
        self.detail = self.label(bottom, "原始檔保留；同名輸出自動編號。", 12, MUTED, wraplength=p(760))
        self.detail.grid(row=2, column=0, columnspan=2, sticky="ew")
        actions = tk.Frame(bottom, bg=BG)
        actions.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(p(10), 0))
        self.open_button = ttk.Button(actions, text="開啟輸出位置",style="Footer.TButton",image=self.visuals.icon("open",16,MUTED),compound="left",command=self.open_result,
                                      state="disabled")
        self.open_button.pack(side="left")
        self.result_button = ttk.Button(actions, text="查看逐張結果", style="Footer.TButton",
                                        command=self.show_results, state="disabled")
        self.copy_button = ttk.Button(actions, text="複製路徑", style="Footer.TButton", command=self.copy_result_path)
        self.start_button = ttk.Button(actions, style="Primary.TButton", text="開始壓縮",
                                      command=self.start)
        self.start_button.pack(side="right")
        self.cancel_button = ttk.Button(actions, text="取消",style="Footer.TButton",command=self.cancel_work, state="disabled")
        self.cancel_button.pack(side="right", padx=(0, p(8)))
        self.archive_files = files_card
        self.archive_settings = settings_card
        self.photo_panel = PhotoPanel(self, body, persist=self.persist_preferences)
        self.pdf_panel = PdfWorkspace(self, body)
        self.home = ToolHome(self, body)

    def adapt_layout(self, event=None):
        if event is not None and event.widget is not self.root:
            return
        compact = self.root.winfo_height() < self.px(740)
        if compact == self.compact:
            return
        self.compact = compact
        for widget in (self.header_subtitle, self.files_titlebar, self.format_note,
                       self.drop_hint, self.detail):
            if compact:
                widget.grid_remove()
            else:
                widget.grid()
        self.photo_panel.adapt_layout(compact)

    def open_tool(self, key):
        if self.busy:
            return
        if key == "pdf":
            self.photo_panel.format.set(PDF_FORMAT)
            self.photo_panel.refresh_options()
            key = "photos"
        elif key == "photos" and self.photo_panel.pdf_active():
            self.photo_panel.format.set(self.photo_panel.last_image_format)
            self.photo_panel.refresh_options()
        self.switch_mode(key)

    def update_navigation(self):
        selected = "pdf" if self.mode == "photos" and self.photo_panel.pdf_active() else self.mode
        for key, button in self.nav.items():
            button.configure(style="Selected.Mode.TButton" if key == selected else "Mode.TButton")

    def switch_mode(self, mode):
        if self.busy:
            return
        if self.mode in MODES and self.mode not in ("photos", *PDF_MODES):
            self.archive_options[self.mode] = (self.name.get(), self.output.get(), self.output_chosen,
                                               self.format.get(), self.level.get())
        self.mode = mode
        self.home_button.configure(state="disabled" if mode == HOME else "normal")
        if mode == HOME:
            self.last_result = None
            for view in (self.nav_card, self.archive_files, self.archive_settings,
                         self.photo_panel.frame, self.pdf_panel.frame, self.footer):
                view.grid_remove()
            self.home.grid(row=2, column=0, rowspan=3, sticky="nsew")
            self.home.buttons["compress"].focus_set()
            return
        self.home.grid_remove()
        self.nav_card.grid()
        self.footer.grid()
        self.last_result = self.mode_results[mode]
        self.update_result_buttons()
        title, subtitle, action = MODES[mode]
        self.start_button.configure(text=action)
        self.progress["value"] = 100 if self.last_result else 0
        self.percent.configure(text="100%" if self.last_result else "0%")
        self.update_navigation()
        if mode in PDF_MODES:
            self.nav_card.grid_remove()
            self.archive_files.grid_remove()
            self.archive_settings.grid_remove()
            self.photo_panel.frame.grid_remove()
            self.pdf_panel.frame.grid(row=2, column=0, rowspan=2, sticky="nsew")
            self.status.configure(text="準備就緒", fg=INK)
            self.detail.configure(text="原始 PDF 會保留。")
            self.pdf_panel.show(title)
            if self.last_result:
                self.show_single_summary(self.last_result)
            return
        self.pdf_panel.frame.grid_remove()
        if mode == "photos":
            self.archive_files.grid_remove()
            self.archive_settings.grid_remove()
            self.photo_panel.frame.grid(row=2, column=0, rowspan=2, sticky="nsew")
            if self.last_result:
                self.status.configure(text="上次處理結果", fg=INK)
                self.detail.configure(text=self.last_result.path.name)
            else:
                self.status.configure(text="加入照片後，選取一張即可預覽。", fg=INK)
                self.detail.configure(text="批次轉換照片，或依清單順序合併成一份 PDF。")
            self.photo_panel.schedule_preview()
            self.update_start_state()
            return
        self.photo_panel.frame.grid_remove()
        self.archive_files.grid()
        self.archive_settings.grid()
        name, output, self.output_chosen, fmt, level = self.archive_options.get(
            mode, (DEFAULT_ARCHIVE_NAME, DEFAULT_ARCHIVE_FOLDER,
                   False, "ZIP", "標準 · 速度與大小平衡"))
        self.name.set(name)
        self.output.set(output)
        self.format.set(fmt)
        self.level.set(level)
        self.add_button.configure(text={"compress": "加入檔案", "video": "加入影片"}.get(mode, "加入壓縮包"))
        self.ffmpeg_button.pack_forget()
        self.download_ffmpeg.pack_forget()
        if mode == "compress":
            self.inspect_button.pack_forget()
            self.folder_button.pack(side="left", padx=(self.px(8), 0))
            self.drop_hint.configure(text="將檔案或資料夾拖到這裡，或使用上方按鈕加入。")
        elif mode == "video":
            self.folder_button.pack_forget()
            self.inspect_button.pack_forget()
            self.ffmpeg_button.pack(side="left", padx=(self.px(8), 0))
            self.drop_hint.configure(text="可一次加入多部 MPG 或 MPEG 影片。")
        else:
            self.folder_button.pack_forget()
            self.inspect_button.pack(side="left", padx=(self.px(8), 0))
            self.drop_hint.configure(text="可一次加入多個 ZIP、RAR 或 TAR 壓縮包。")
        self.files_title.configure(text="要轉成 MP4 的影片" if mode == "video" else
                                  "待壓縮的檔案與資料夾" if mode == "compress" else
                                  "要解壓縮的壓縮包" if mode == "extract" else "要轉換的壓縮包")
        self.refresh_tree()
        self.refresh_format()
        if self.selections[mode] and mode not in self.archive_options:
            self.suggest_name()
        self.status.configure(text="準備就緒", fg=INK)
        self.detail.configure(text="轉檔在本機完成，保留原始影片。" if mode == "video" else
                              "原始檔保留；同名輸出自動編號。" if mode == "compress" else
                              "可讀 ZIP、RAR、TAR；RAR 可解壓或轉成 ZIP／TAR。")
        if isinstance(self.last_result, BatchResult):
            self.show_batch_summary(self.last_result)
        elif self.last_result:
            self.show_single_summary(self.last_result)
        self.update_start_state()

    def install_integration(self):
        try:
            from windows_integration import register
            register()
            messagebox.showinfo("右鍵選單已加入", "對檔案或資料夾按右鍵，即可使用 Archive Studio。\nWindows 11 請展開「顯示其他選項」。", parent=self.root)
        except Exception as exc:
            messagebox.showerror("無法加入右鍵選單", str(exc), parent=self.root)


    def refresh_format(self):
        if self.mode in ("photos", *PDF_MODES):
            return
        self.update_archive_output_hint()
        extracting = self.mode == "extract"
        video_mode = self.mode == "video"
        batch = self.mode in ("extract", "convert") and len(self.selections[self.mode]) > 1
        self.name_entry.configure(textvariable=self.batch_name if batch or video_mode else self.name,
                                  state="disabled" if extracting or batch or video_mode or self.busy else "normal")
        self.format_combo.configure(textvariable=self.video_format if video_mode else self.format,
                                    state="disabled" if extracting or video_mode or self.busy else "readonly")
        self.level_combo.configure(state="disabled" if extracting or self.busy or
                                   (not video_mode and self.format.get() == "TAR") else "readonly")
        self.name_label.configure(text="輸出名稱" if extracting or batch or video_mode else "壓縮包名稱")
        self.level_label.configure(text="輸出偏好" if video_mode else "壓縮程度")
        if video_mode:
            ready = self.video_tools is not None
            if not ready:
                self.download_ffmpeg.pack(side="left", padx=(self.px(4), 0))
            else:
                self.download_ffmpeg.pack_forget()
            self.format_note.configure(text="預設保留畫面尺寸，以 H.264／AAC 輸出。" if ready else
                                       "首次使用請取得 FFmpeg，解壓後選擇 bin 資料夾內的 ffmpeg.exe。")
            return
        text = ("每個壓縮包都會解壓到獨立資料夾。" if extracting else
                "每個壓縮包依原名轉換，同名輸出會自動加上編號。" if batch else
                "TAR 只打包，不縮小檔案；需要壓縮請選 ZIP 或 TAR.GZ。"
                if self.format.get() == "TAR" else
                "ZIP 適合 Windows 分享；TAR.GZ 適合跨平台使用。")
        self.format_note.configure(text=text)

    def suggest_name(self):
        mode = self.mode
        paths = self.selections[self.mode]
        previous_name, previous_folder = self.archive_defaults.get(mode, (DEFAULT_ARCHIVE_NAME, DEFAULT_ARCHIVE_FOLDER))
        name, folder = DEFAULT_ARCHIVE_NAME, DEFAULT_ARCHIVE_FOLDER
        if paths:
            path = Path(paths[0])
            stem = (path.name if path.is_dir() else path.stem) if mode == "compress" else engine.archive_stem(path)
            name = suggested_stem(stem)
            folder = str(path.parent / ARCHIVE_FOLDERS[mode])
        self.archive_defaults[mode] = (
            suggest_value(self.name, previous_name, name),
            previous_folder if self.output_chosen else suggest_value(self.output, previous_folder, folder),
        )

    def update_archive_output_hint(self, *_):
        mode = self.mode
        paths = self.selections.get(mode, ())
        if mode not in ARCHIVE_FOLDERS or not paths:
            self.archive_output_hint.grid_remove()
            return
        count = len(paths)
        first = Path(paths[0])
        if mode == "extract":
            detail = f"{count} 個解壓資料夾" if count > 1 else "資料夾  " + display_filename(engine.archive_stem(first) or "解壓縮")
            text = "預計輸出  " + detail
        elif mode == "video":
            text = (f"預計輸出  {count} 個 .mp4 檔案" if count > 1 else filename_hint(video.mp4_filename, first))
        elif mode == "convert" and count > 1:
            text = f"預計輸出  {count} 個 {engine.FORMATS[self.format.get()]} 檔案"
        else:
            text = filename_hint(engine.archive_name, self.name.get(), self.format.get())
        self.archive_output_hint.configure(text=text)
        self.archive_output_hint.grid()

    def add_paths(self, paths):
        if self.busy:
            return
        if self.mode == HOME:
            if not paths:
                return
            self.open_tool(infer_tool(paths))
        if self.mode == "photos":
            self.photo_panel.add_paths(paths)
            return
        if self.mode in PDF_MODES:
            self.pdf_panel.add_paths(paths)
            return
        valid = []
        for value in paths:
            path = Path(value)
            if not path.exists():
                messagebox.showerror("找不到檔案", str(path), parent=self.root)
                return
            if self.mode == "video" and (not path.is_file() or path.suffix.lower() not in video.EXTENSIONS):
                messagebox.showinfo("請選擇影片", "影片轉檔接受 MPG 或 MPEG 檔案。", parent=self.root)
                return
            if self.mode != "compress" and not path.is_file():
                messagebox.showinfo("請選擇壓縮包", "解壓縮與轉換格式需要壓縮包檔案。", parent=self.root)
                return
            valid.append(str(path.absolute()))

        current = self.selections[self.mode]
        was_empty = not current
        known = {os.path.normcase(path) for path in current}
        for path in valid:
            key = os.path.normcase(path)
            if key not in known:
                current.append(path)
                known.add(key)
        self.refresh_tree()
        if was_empty:
            self.suggest_name()
        if valid:
            self.last_input_dir = str(Path(valid[0]).parent)

    def refresh_tree(self):
        self.tree.delete(*self.tree.get_children())
        paths = self.selections[self.mode]
        if paths:
            self.empty_state.place_forget()
        else:
            label = {"compress": "選取檔案", "video": "選取 MPG／MPEG"}.get(self.mode, "選取壓縮包")
            self.empty_state.configure(text=label)
            self.empty_state.place(relx=0.5, rely=0.61, anchor="center")
        for index, value in enumerate(paths):
            path = Path(value)
            try:
                directory = path.is_dir()
                kind = "資料夾" if directory else (path.suffix.upper().lstrip(".") or "檔案")
                size = "—" if directory else readable_size(path.stat().st_size)
            except OSError:
                kind, size = "無法讀取", "—"
            self.tree.insert("", "end", iid=str(index), values=(path.name, kind, size),tags=("alternate",) if index%2 else ())
        self.count.configure(text=str(len(paths)) + " 個項目" if paths else "尚未加入")
        self.refresh_format()
        self.update_inspector_state()
        self.update_start_state()

    def choose_files(self):
        if self.mode == HOME:
            paths = filedialog.askopenfilenames(parent=self.root, title="選取要處理的檔案",
                                                initialdir=self.last_input_dir)
            if paths:
                self.add_paths(paths)
            return
        if self.mode == "photos":
            self.photo_panel.choose_files()
            return
        if self.mode in PDF_MODES:
            self.pdf_panel.choose_files()
            return
        types = [("壓縮包（ZIP／RAR／TAR）", engine.ARCHIVE_FILTER), ("所有檔案", "*.*")]
        if self.mode == "compress":
            paths = filedialog.askopenfilenames(parent=self.root, title="加入要壓縮的檔案", initialdir=self.last_input_dir, filetypes=[("所有檔案", "*")])
        elif self.mode == "video":
            paths = filedialog.askopenfilenames(parent=self.root, title="加入 MPEG 影片",
                                              initialdir=self.last_input_dir, filetypes=[("MPEG", "*.mpg *.mpeg")])
        else:
            paths = filedialog.askopenfilenames(parent=self.root, title="加入壓縮包",
                                               initialdir=self.last_input_dir, filetypes=types)
        if paths:
            self.add_paths(paths)

    def choose_video_tools(self):
        selected = filedialog.askopenfilename(parent=self.root, title="選擇 FFmpeg 的 ffmpeg.exe",
                                              filetypes=[("FFmpeg", "ffmpeg.exe")])
        if selected:
            try:
                self.video_tools = video.save_tools(selected)
            except (engine.ArchiveError, OSError) as exc:
                messagebox.showerror("無法設定 FFmpeg", str(exc), parent=self.root)
            self.refresh_format()
            self.update_start_state()

    def choose_folder(self):
        if self.mode == HOME:
            self.open_tool("compress")
        if self.mode == "photos":
            self.photo_panel.choose_folder()
            return
        if self.mode != "compress":
            self.choose_files()
            return
        path = filedialog.askdirectory(parent=self.root, title="加入要壓縮的資料夾", initialdir=self.last_input_dir)
        if path:
            self.add_paths([path])

    def remove_selected(self):
        if self.busy:
            return
        if self.mode == "photos":
            self.photo_panel.remove_selected()
            return
        selected = {int(index) for index in self.tree.selection()}
        self.selections[self.mode] = [p for i, p in enumerate(self.selections[self.mode])
                                      if i not in selected]
        self.refresh_tree()
        if 0 in selected:
            self.suggest_name()

    def clear_list(self):
        if self.mode == "photos":
            self.photo_panel.clear()
            return
        if not self.busy:
            self.selections[self.mode] = []
            self.refresh_tree()
            self.suggest_name()

    def choose_output(self):
        if self.mode == "photos":
            self.photo_panel.choose_output()
            return
        if self.mode in PDF_MODES:
            self.pdf_panel.choose_output()
            return
        path = filedialog.askdirectory(parent=self.root, title="選擇輸出資料夾")
        if path:
            self.output.set(path)
            self.output_chosen = True

    def set_busy(self, value):
        self.busy = value
        for button in (self.add_button, self.folder_button, self.remove_button,
                       self.clear_button, self.browse_button, self.start_button, self.integration_button,
                       self.ffmpeg_button, self.download_ffmpeg, self.home_button):
            button.configure(state="disabled" if value else "normal")
        for button in self.nav.values():
            button.configure(state="disabled" if value else "normal")
        self.output_entry.configure(state="disabled" if value else "normal")
        self.cancel_button.configure(state="normal" if value else "disabled")
        self.refresh_format()
        self.update_inspector_state()
        self.photo_panel.set_busy(value)
        self.pdf_panel.update_controls()
        self.update_start_state()

    def inspector_path(self):
        if self.busy or self.mode not in ("extract", "convert"):
            return None
        paths = self.selections[self.mode]
        selected = self.tree.selection()
        if len(selected) == 1:
            return paths[int(selected[0])]
        if len(paths) == 1:
            return paths[0]
        return None

    def update_inspector_state(self):
        self.inspect_button.configure(state="normal" if self.inspector_path() else "disabled")

    def inspect_selected(self):
        path = self.inspector_path()
        if path:
            from archive_inspector import show_archive_inspector
            show_archive_inspector(self.root, path)

    def update_start_state(self):
        if self.mode == HOME:
            return
        available = bool(self.selections[self.mode])
        if self.mode == "photos":
            available = bool(self.photo_panel.sources) and not self.photo_panel.loading
            self.photo_panel.update_action()
        elif self.mode == "pdf_merge":
            available = len(self.selections[self.mode]) >= 2
        elif self.mode == "video":
            available = available and self.video_tools is not None
            self.start_button.configure(text="轉檔中…" if self.busy else MODES["video"][2])
        self.start_button.configure(state="normal" if available and not self.busy else "disabled")

    def start(self, password=None):
        if self.busy or self.mode == HOME:
            return
        if self.mode == "photos":
            self.photo_panel.start()
            return
        if self.mode in PDF_MODES:
            minimum = 2 if self.mode == "pdf_merge" else 1
            if len(self.selections[self.mode]) >= minimum:
                self.pdf_panel.start()
            return
        paths = self.selections[self.mode][:]
        if not paths:
            messagebox.showinfo("先加入檔案", "請先選擇檔案、資料夾或壓縮包。", parent=self.root)
            return
        if not self.output.get().strip():
            messagebox.showinfo("選擇儲存位置", "請選擇輸出資料夾。", parent=self.root)
            return
        mode, output, name, fmt = self.mode, self.output.get(), self.name.get(), self.format.get()
        batch = mode in ("extract", "convert") and len(paths) > 1
        if mode == "video":
            tools = self.video_tools
            if tools is None:
                return
            self.active_video_output = Path(output).resolve()
        elif mode != "extract":
            try:
                engine.archive_name("batch" if batch else name, fmt)
            except engine.ArchiveError as exc:
                messagebox.showerror("檔名無效", str(exc), parent=self.root)
                return
        level = 1 if self.level.get().startswith("快速") else 9 if self.level.get().startswith("最小") else 6
        self.cancel.clear()
        self.last_result = None
        self.mode_results[mode] = None
        self.update_result_buttons()
        self.progress["value"] = 0
        self.percent.configure(text="0%")
        self.status.configure(text="正在檢查來源檔案…", fg=INK)
        self.detail.configure(text="處理中，你可以隨時取消。")
        self.set_busy(True)
        if mode == "video":
            self.update_result_buttons()

        def progress(fraction, current, done, total):
            self.events.put(("progress", (fraction, current, done, total)))

        def request_password(source, message):
            response = queue.Queue(maxsize=1)
            self.events.put(("batch_password", (source, message, response)))
            while True:
                engine.check_cancel(self.cancel)
                try:
                    return response.get(timeout=.1)
                except queue.Empty:
                    pass

        def worker():
            try:
                if mode == "video":
                    quality = {1: "fast", 6: "standard", 9: "small"}[level]
                    result = video.convert_videos(paths, output, tools, quality,
                                                  progress=lambda item: self.events.put(("batch_progress", item)),
                                                  cancel=self.cancel)
                elif batch:
                    result = run_batch(paths, output, mode, fmt, level,
                                       progress=lambda item: self.events.put(("batch_progress", item)),
                                       request_password=request_password, cancel=self.cancel)
                elif mode == "compress":
                    result = engine.compress(paths, output, name, fmt, level, progress, self.cancel)
                elif mode == "convert":
                    result = engine.convert(paths[0], output, name, fmt, level, progress, self.cancel, password=password)
                else:
                    result = engine.extract(paths[0], output, progress, self.cancel, password=password)
                self.events.put(("done", result))
            except engine.Cancelled as exc:
                self.events.put(("cancelled", str(exc)))
            except engine.PasswordRequired as exc:
                self.events.put(("password_required", str(exc)))
            except Exception as exc:
                self.events.put(("error", str(exc) or type(exc).__name__))

        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        latest = None
        terminal = None
        while True:
            try:
                event, data = self.events.get_nowait()
            except queue.Empty:
                break
            if event == "drop_paths":
                self.add_paths(data)
            elif event == "pdf_page_count":
                self.pdf_panel.handle_page_count(data)
            elif event.startswith("photo_"):
                self.photo_panel.handle_event(event, data)
            elif event in ("progress", "batch_progress"):
                latest = (event, data)
            else:
                terminal = (event, data)
        if latest:
            event, data = latest
            if event == "batch_progress":
                fraction = data.fraction
                title = "處理中 %d / %d · %s" % (data.index, data.count, self.short_label(data.source.name))
                detail = self.short_label(data.current) + (" · " if data.current else "")
                if self.mode == "video":
                    title = "正在轉檔 · 第 %d / %d 部 · %s" % (
                        data.index, data.count, self.short_label(data.source.name))
                    active = self.active_video_output and self.active_video_output.is_dir()
                    if active:
                        self.open_button.configure(state="normal")
                    detail = "已完成的 MP4 可先從輸出位置查看。" if active else "轉檔期間會依序處理每部影片。"
                elif data.total:
                    detail += readable_size(data.done) + " / " + readable_size(data.total)
            else:
                fraction, current, done, total = data
                title = "正在處理：" + self.short_label(current)
                detail = ("正在整理頁面及寫入輸出。" if self.mode in PDF_MODES
                          else readable_size(done) + " / " + readable_size(total))
            self.progress["value"] = fraction * 100
            self.percent.configure(text=str(int(fraction * 100)) + "%")
            self.status.configure(text=title)
            self.detail.configure(text=detail)
        if terminal:
            event, data = terminal
            if event != "batch_password":
                self.active_video_output = None
                self.set_busy(False)
            if event == "done":
                self.last_result = data
                self.mode_results[self.mode] = data
                if isinstance(data, BatchResult):
                    self.show_batch_summary(data)
                else:
                    self.show_single_summary(data)
                self.update_result_buttons()
            elif event == "batch_password":
                source, reason, response = data
                value = None
                if not self.cancel.is_set():
                    self.status.configure(text="等待 RAR 密碼 · " + self.short_label(source.name), fg=INK)
                    value = simpledialog.askstring(
                        "RAR 密碼", source.name + "\n\n" + reason + "\n取消會跳過此壓縮包。",
                        show="●", parent=self.root)
                response.put_nowait(value)
            elif event == "password_required":
                self.status.configure(text="這個 RAR 需要密碼", fg=INK)
                value = simpledialog.askstring("RAR 密碼", data + "\n密碼只用於本次工作，不會儲存。",
                                               show="●", parent=self.root)
                if value is None:
                    self.status.configure(text="已取消輸入密碼", fg=MUTED)
                    self.detail.configure(text="原始檔案已保留；按開始可重新輸入密碼。")
                else:
                    self.start(password=value)
            else:
                self.status.configure(text="工作已取消" if event == "cancelled" else "無法完成",
                                      fg=MUTED if event == "cancelled" else DANGER)
                self.detail.configure(text="原始檔案已保留。請查看訊息中的原因與未完成檔案位置。")
                if event == "cancelled":
                    messagebox.showinfo("工作已取消", data, parent=self.root)
                else:
                    messagebox.showerror("無法完成", data, parent=self.root)
        self.poll_job = self.root.after(80, self.poll)

    @staticmethod
    def short_label(text):
        return text[:42] + "…" if len(text) > 42 else text

    def show_single_summary(self, data):
        self.progress["value"] = 100
        self.percent.configure(text="100%")
        summary = f"PDF 已完成 · {data.files} 頁" if self.mode in PDF_MODES else f"完成！已處理 {data.files} 個檔案"
        self.status.configure(text=summary, fg=SUCCESS)
        info = readable_size(data.output_bytes) + " · %.1f 秒" % data.seconds
        if self.mode not in ("extract", *PDF_MODES) and data.original_bytes:
            saving = (1 - data.output_bytes / data.original_bytes) * 100
            info += (" · 減少 %.1f%%" % saving if saving >= 0 else " · 此內容壓縮後未縮小")
        self.detail.configure(text=data.path.name + "   /   " + info)
        if self.mode == "photos":
            self.photo_panel.finish(data)

    def show_batch_summary(self, result):
        title = "已取消" if result.cancelled else "批次處理結束"
        title += " · %d 個完成" % result.completed
        if result.failures:
            title += " · %d 個失敗" % result.failures
        if result.skipped:
            title += " · %d 個跳過" % result.skipped
        color = MUTED if result.cancelled else DANGER if result.failures else SUCCESS
        self.status.configure(text=title, fg=color)
        if not result.cancelled:
            self.progress["value"] = 100
        self.percent.configure(text="已取消" if result.cancelled else "100%")
        self.detail.configure(text="使用「查看結果」檢查每個項目的輸出位置或失敗原因。")

    def update_result_buttons(self):
        result = self.last_result
        batch = isinstance(result, BatchResult)
        has_output = result is not None and (not batch or result.completed > 0)
        if self.busy and self.active_video_output and self.active_video_output.is_dir():
            has_output = True
        self.open_button.configure(state="normal" if has_output else "disabled")
        if self.mode == "photos" or batch or self.mode in PDF_MODES:
            self.result_button.pack(side="left", padx=(self.px(8), 0))
            available = (bool(result) if self.mode in PDF_MODES else batch or self.photo_panel.result is not None)
            label = ("開啟 PDF" if self.mode in PDF_MODES else self.photo_panel.result_action_label()
                     if self.mode == "photos" else "查看結果")
            self.result_button.configure(text=label,
                                         state="normal" if available else "disabled")
        else:
            self.result_button.pack_forget()
        self.copy_button.pack_forget()
        if result is not None and (not batch or result.completed):
            self.copy_button.configure(text="複製路徑")
            self.copy_button.pack(side="left", padx=(self.px(8), 0))

    def copy_result_path(self):
        if self.last_result is None:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(str(self.last_result.path))
        self.copy_button.configure(text="已複製")

    def show_results(self):
        if self.mode == "photos":
            self.photo_panel.show_results()
        elif self.mode in PDF_MODES and self.last_result:
            try:
                os.startfile(str(self.last_result.path))
            except OSError as exc:
                messagebox.showerror("無法開啟 PDF", str(exc), parent=self.root)
        elif isinstance(self.last_result, BatchResult):
            from archive_batch_view import show_batch_results
            show_batch_results(self, self.last_result, source_label="影片" if self.mode == "video" else "壓縮包")

    def cancel_work(self):
        self.cancel.set()
        self.cancel_button.configure(state="disabled")
        self.status.configure(text="正在取消，請稍候…")

    def open_result(self):
        if self.busy and self.active_video_output and self.active_video_output.is_dir():
            folder = self.active_video_output
        elif self.last_result:
            path = self.last_result.path
            folder = path if path.is_dir() else path.parent
        else:
            return
        try:
            os.startfile(str(folder))
        except OSError as exc:
            messagebox.showerror("無法開啟資料夾", str(exc), parent=self.root)

    def close(self):
        if self.busy:
            messagebox.showinfo("檔案處理中", "請先按「取消」，等待工作停止後再關閉程式。", parent=self.root)
            return
        if getattr(self, "poll_job", None):
            self.root.after_cancel(self.poll_job)
            self.poll_job = None
        if self.drop:
            self.drop.close()
        self.photo_panel.close()
        self.root.destroy()


def parse_launch(arguments=None):
    import argparse
    parser = argparse.ArgumentParser(description=APP_NAME)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--compress", action="store_true")
    group.add_argument("--extract", action="store_true")
    group.add_argument("--convert", action="store_true")
    group.add_argument("--photos", action="store_true")
    group.add_argument("--video", action="store_true")
    group.add_argument("--pdf-merge", action="store_true")
    group.add_argument("--pdf-extract", action="store_true")
    group.add_argument("--pdf-rotate", action="store_true")
    group.add_argument("--pdf-remove", action="store_true")
    group.add_argument("--pdf-reorder", action="store_true")
    parser.add_argument("--register-shell", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--diagnostic", metavar="REPORT")
    parser.add_argument("--diagnostic-drop", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--diagnostic-run", action="store_true")
    parser.add_argument("--diagnostic-pdf", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--diagnostic-pages", help=argparse.SUPPRESS)
    parser.add_argument("--diagnostic-rotation", type=int, choices=ROTATION_ANGLES.values(), help=argparse.SUPPRESS)
    parser.add_argument("paths", nargs="*")
    args = parser.parse_args(arguments)
    explicit_mode = next((name for name in MODES if getattr(args, name)), None)
    mode = explicit_mode or infer_tool(args.paths)
    if args.diagnostic_drop and not (args.diagnostic and args.paths and sys.platform == "win32"):
        parser.error("--diagnostic-drop requires --diagnostic and paths on Windows")
    if args.diagnostic_pdf and not (args.diagnostic and args.diagnostic_run and mode == "photos"):
        parser.error("--diagnostic-pdf requires a photo run with --diagnostic and --diagnostic-run")
    if args.diagnostic_pages is not None and not (
        args.diagnostic and args.diagnostic_run and mode in PDF_PAGE_SETTINGS
    ):
        parser.error("--diagnostic-pages requires a PDF page-editing diagnostic run")
    if args.diagnostic_rotation is not None and not (args.diagnostic and args.diagnostic_run and mode == "pdf_rotate"):
        parser.error("--diagnostic-rotation requires a PDF rotation diagnostic run")
    if args.diagnostic_drop:
        return args, (explicit_mode or HOME, [])
    return args, (mode, args.paths)


def enable_dpi_awareness():
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


def main():
    args, launch = parse_launch()
    if args.register_shell:
        from windows_integration import register
        register()
        if not args.quiet:
            root = tk.Tk()
            root.withdraw()
            messagebox.showinfo("已加入", "Archive Studio 右鍵選單與開始功能表捷徑已加入。", parent=root)
            root.destroy()
        return
    enable_dpi_awareness()
    root = tk.Tk()
    if args.diagnostic:
        root.withdraw()

        def diagnostic_dialog(title, message, **_):
            raise RuntimeError(f"{title}: {message}")

        messagebox.showerror = messagebox.showinfo = diagnostic_dialog
    icon = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "assets" / "studio.ico"
    if icon.exists():
        root.iconbitmap(str(icon))
    app = ArchiveApp(root, launch=launch, persist_preferences=not bool(args.diagnostic))
    if args.diagnostic:
        import json
        import time
        if args.diagnostic_drop:
            from windows_drop_diagnostic import post_file_drop
            if not app.drop or not app.drop.hwnd:
                raise RuntimeError("Windows file drop target unavailable")
            post_file_drop(app.drop.hwnd, args.paths)
            # The crash occurred while Windows delivered the message to Tk's loop.
            root.after(500, root.quit)
            root.mainloop()
        else:
            root.update()
        deadline = time.monotonic() + 30
        while app.photo_panel.loading and time.monotonic() < deadline:
            root.update()
            time.sleep(.01)
        if args.diagnostic_run:
            if app.mode == "photos":
                app.photo_panel.output.set(str(Path(args.diagnostic).parent / "converted"))
                if args.diagnostic_pdf:
                    from photo_panel import PDF_FORMAT
                    app.photo_panel.format.set(PDF_FORMAT)
                    app.photo_panel.refresh_options()
            elif app.mode in PDF_PAGE_SETTINGS:
                if args.diagnostic_pages is not None or app.mode in ("pdf_extract", "pdf_remove"):
                    app.pdf_panel.pages[app.mode].set(args.diagnostic_pages or "1")
                if args.diagnostic_rotation is not None:
                    label = next(key for key, angle in ROTATION_ANGLES.items() if angle == args.diagnostic_rotation)
                    app.pdf_panel.rotation.set(label)
            app.start()
            while app.busy and time.monotonic() < deadline:
                root.update()
                time.sleep(.01)
        tree = (app.photo_panel.tree if app.mode == "photos" else
                app.pdf_panel.tree if app.mode in PDF_MODES else app.tree)
        import rarfile
        report = {"mode": app.mode, "paths": app.selections.get(app.mode, []),
                  "rows": [] if app.mode == HOME else [list(tree.item(i, "values")) for i in tree.get_children()],
                  "home_tools": list(app.home.buttons) if app.home.winfo_manager() == "grid" else [],
                  "window": [root.winfo_width(), root.winfo_height()], "scale": app.scale,
                  "start_button_visible": app.footer.winfo_manager() == "grid" and bool(app.start_button.winfo_manager()),
                  "result": str(app.last_result.path) if app.last_result else None,
                  "files": app.last_result.files if app.last_result else 0,
                  "failures": getattr(app.last_result, "failures", 0),
                  "codecs": list(photos.available_formats()),
                  "rar_header_crypto": bool(rarfile._have_crypto)}
        if isinstance(app.last_result, BatchResult):
            report["batch_items"] = [
                {"source": str(item.source), "status": item.status,
                 "output": str(item.output) if item.output else None, "message": item.message}
                for item in app.last_result.items
            ]
        Path(args.diagnostic).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        app.close()
        return
    root.mainloop()


if __name__ == "__main__":
    main()
