"""Workspace for editing and organizing PDF pages."""
import os
from pathlib import Path
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from archive_engine import ArchiveError, Cancelled
from output_naming import filename_hint, suggest_value, suggested_stem
from pdf_tools import MAX_PAGES, pdf_page_count, write_pdf
from photo_pdf import pdf_filename
from visual_theme import BG, INK, MUTED, ROW_ALT, Card

PDF_NOTES = {
    "pdf_merge": "依清單順序將多份 PDF 合併成一份。",
    "pdf_extract": "選一份 PDF，輸入頁碼，把指定頁面另存成一份 PDF。",
    "pdf_rotate": "選擇旋轉方向，將整份文件另存為 PDF。",
    "pdf_remove": "輸入要移除的頁碼，其餘頁面依原順序另存。",
    "pdf_reorder": "依想要的順序輸入完整頁碼，再另存整份文件。",
}
PDF_MODES = tuple(PDF_NOTES)
PDF_ACTIONS = {"pdf_merge": "合併", "pdf_extract": "擷取", "pdf_rotate": "旋轉",
               "pdf_remove": "移除頁面", "pdf_reorder": "重排"}
PDF_PAGE_SETTINGS = {
    "pdf_extract": ("頁碼", "例如 2,4-6"),
    "pdf_rotate": ("頁碼", "留白旋轉全部，或輸入 2,4-6"),
    "pdf_remove": ("移除頁碼", "例如 2,4-6"),
    "pdf_reorder": ("輸出順序", "例如 4,1-3 或 4-1"),
}
PDF_PAGE_ACTIONS = {"pdf_remove": "remove", "pdf_reorder": "reorder"}
ROTATION_ANGLES = {"向右 90°": 90, "向左 90°": -90, "旋轉 180°": 180}


class PdfWorkspace:
    def __init__(self, app, parent):
        self.app = app
        p = app.px
        self.frame = tk.Frame(parent, bg=BG)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(0, weight=1)
        self.suggested_names = {mode: f"{action}結果" for mode, action in PDF_ACTIONS.items()}
        self.suggested_folders = dict.fromkeys(PDF_MODES, str(Path.home() / "Downloads" / "PDF 結果"))
        self.names = {mode: tk.StringVar(value=name) for mode, name in self.suggested_names.items()}
        self.folders = {mode: tk.StringVar(value=path) for mode, path in self.suggested_folders.items()}
        self.pages = {mode: tk.StringVar() for mode in PDF_PAGE_SETTINGS}
        self.count_requests = {}
        self.page_counts = {}
        self.rotation = tk.StringVar(value=next(iter(ROTATION_ANGLES)))
        body = Card(self.frame, p)
        body.grid(row=0, column=0, sticky="nsew", pady=(0, p(10)))
        content = body.content
        content.columnconfigure(0, weight=1)
        content.rowconfigure(3, weight=1)
        content_pad = p(14)
        self.title = app.label(content, "", 22, INK, True)
        self.title.grid(row=0, column=0, sticky="w", padx=content_pad, pady=(p(8), p(5)))
        self.note = app.label(content, "", 13, MUTED)
        self.note.grid(row=1, column=0, sticky="w", padx=content_pad)
        toolbar = tk.Frame(content, bg="white")
        toolbar.grid(row=2, column=0, sticky="ew", padx=content_pad, pady=p(9))
        self.add = ttk.Button(toolbar, text="選取 PDF", style="Secondary.TButton", command=self.choose_files)
        self.add.pack(side="left")
        self.up = ttk.Button(toolbar, text="上移", command=lambda: self.move(-1))
        self.down = ttk.Button(toolbar, text="下移", command=lambda: self.move(1))
        self.reverse = ttk.Button(toolbar, text="全部倒序", command=self.reverse_pages)
        self.remove = ttk.Button(toolbar, text="移出", command=self.remove_selected)
        self.remove.pack(side="right")
        self.page_count = app.label(toolbar, "", 12, MUTED)
        self.page_count.pack(side="right", padx=(p(8), p(10)))
        self.tree = ttk.Treeview(content, columns=("order", "name"), show="headings", selectmode="browse", height=4)
        self.tree.heading("order", text="順序")
        self.tree.heading("name", text="檔案名稱", anchor="w")
        self.tree.column("order", width=p(65), stretch=False, anchor="center")
        self.tree.column("name", width=p(380))
        self.tree.tag_configure("alternate", background=ROW_ALT)
        self.tree.grid(row=3, column=0, sticky="nsew", padx=(content_pad, 0), pady=(0, p(8)))
        scroll = ttk.Scrollbar(content, orient="vertical", command=self.tree.yview)
        scroll.grid(row=3, column=1, sticky="ns", padx=(0, content_pad), pady=(0, p(8)))
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.update_controls())
        self.tree.bind("<Delete>", lambda _: self.remove_selected())
        self.tree.bind("<Alt-Up>", lambda _: self.move(-1))
        self.tree.bind("<Alt-Down>", lambda _: self.move(1))

        settings = Card(self.frame, p)
        settings.grid(row=1, column=0, sticky="ew", pady=(0, p(10)))
        area = settings.content
        area.columnconfigure(1, weight=1)
        self.page_label = app.label(area, "頁碼", 13, MUTED)
        self.page_label.grid(row=0, column=0, padx=(content_pad, p(12)), sticky="w")
        self.page_entry = ttk.Entry(area)
        self.page_entry.grid(row=0, column=1, sticky="ew", pady=p(3), padx=(0, p(10)))
        self.page_hint = app.label(area, "例如 2,4-6", 12, MUTED)
        self.page_hint.grid(row=0, column=2, sticky="w", padx=(0, content_pad))
        self.angle_label = app.label(area, "方向", 13, MUTED)
        self.angle_label.grid(row=1, column=0, padx=(content_pad, p(12)), sticky="w")
        self.angle = ttk.Combobox(area, textvariable=self.rotation, values=tuple(ROTATION_ANGLES), state="readonly")
        self.angle.grid(row=1, column=1, sticky="ew", pady=p(3), padx=(0, p(10)))
        app.label(area, "PDF 檔名", 13, MUTED).grid(row=2, column=0, padx=(content_pad, p(12)), sticky="w")
        self.name = ttk.Entry(area)
        self.name.grid(row=2, column=1, columnspan=2, sticky="ew", pady=p(3), padx=(0, content_pad))
        app.label(area, "儲存至", 13, MUTED).grid(row=3, column=0, padx=(content_pad, p(12)), sticky="w")
        self.folder = ttk.Entry(area)
        self.folder.grid(row=3, column=1, sticky="ew", pady=p(3), padx=(0, p(10)))
        self.browse = ttk.Button(area, text="瀏覽…", command=self.choose_output)
        self.browse.grid(row=3, column=2, sticky="ew", padx=(0, content_pad))
        self.output_hint = app.label(area, "", 12, MUTED)
        self.output_hint.grid(row=4, column=1, columnspan=2, sticky="ew", padx=(0, content_pad), pady=(p(2), p(6)))
        for name in self.names.values():
            name.trace_add("write", self.update_output_hint)

    @property
    def merge(self):
        return self.app.mode == "pdf_merge"

    @property
    def paths(self):
        return self.app.selections[self.app.mode]

    def show(self, title):
        mode = self.app.mode
        rotate = mode == "pdf_rotate"
        self.title.configure(text=title)
        self.note.configure(text=PDF_NOTES[mode])
        if not self.merge:
            self.page_entry.configure(textvariable=self.pages[mode])
            label, hint = PDF_PAGE_SETTINGS[mode]
            self.page_label.configure(text=label)
            self.page_hint.configure(text=hint)
        for widget in (self.page_label, self.page_entry, self.page_hint):
            (widget.grid_remove if self.merge else widget.grid)()
        for widget in (self.angle_label, self.angle):
            (widget.grid if rotate else widget.grid_remove)()
        for widget in (self.up, self.down):
            if self.merge:
                widget.pack(side="left", padx=(self.app.px(8), 0))
            else:
                widget.pack_forget()
        if mode == "pdf_reorder":
            self.reverse.pack(side="left", padx=(self.app.px(8), 0))
        else:
            self.reverse.pack_forget()
        self.name.configure(textvariable=self.names[mode])
        self.folder.configure(textvariable=self.folders[mode])
        self.refresh()

    def choose_files(self):
        options = {"parent": self.app.root, "title": "選取 PDF", "filetypes": [("PDF 文件", "*.pdf")]}
        if self.merge:
            paths = filedialog.askopenfilenames(**options)
        else:
            path = filedialog.askopenfilename(**options)
            paths = (path,) if path else ()
        if paths:
            self.add_paths(paths)

    def choose_output(self):
        folder = filedialog.askdirectory(parent=self.app.root, title="選擇輸出資料夾")
        if folder:
            self.folders[self.app.mode].set(folder)

    def add_paths(self, paths):
        additions = [Path(value).absolute() for value in paths]
        if any(path.suffix.casefold() != ".pdf" or not path.is_file() for path in additions):
            messagebox.showerror("請選取 PDF", "請確認選取的檔案是存在的 PDF。", parent=self.app.root)
            return
        if not self.merge and len(additions) != 1:
            messagebox.showinfo("選取一份 PDF", "此工具一次可處理一份 PDF。", parent=self.app.root)
            return
        if not self.paths and additions:
            mode = self.app.mode
            self.suggested_folders[mode] = suggest_value(
                self.folders[mode], self.suggested_folders[mode], str(additions[0].parent / "PDF 結果"))
        if self.merge:
            existing = {os.path.normcase(value) for value in self.paths}
            for path in additions:
                key = os.path.normcase(str(path))
                if key not in existing:
                    self.paths.append(str(path))
                    existing.add(key)
        else:
            self.paths[:] = [str(additions[0])]
            mode = self.app.mode
            self.pages[mode].set("")
            if mode in PDF_PAGE_ACTIONS:
                self.request_page_count(mode, additions[0])
        self.refresh()

    def request_page_count(self, mode, path):
        token = self.count_requests[mode] = object()
        self.page_counts.pop(mode, None)

        def work():
            try:
                count = pdf_page_count(path)
            except ArchiveError as exc:
                count = str(exc)
            except Exception:
                count = "無法讀取 PDF 頁數。"
            self.app.events.put(("pdf_page_count", (mode, token, count)))

        threading.Thread(target=work, daemon=True).start()

    def handle_page_count(self, data):
        mode, token, count = data
        if self.count_requests.get(mode) is token:
            self.page_counts[mode] = count
            if self.app.mode == mode:
                self.update_controls()

    def reverse_pages(self):
        count = self.page_counts.get("pdf_reorder")
        if self.app.mode == "pdf_reorder" and not self.app.busy and isinstance(count, int) and 1 < count <= MAX_PAGES:
            self.pages["pdf_reorder"].set(f"{count}-1")

    def refresh(self, selected=None):
        mode = self.app.mode
        action = PDF_ACTIONS[mode]
        name = suggested_stem(Path(self.paths[0]).stem, action) if self.paths else f"{action}結果"
        self.suggested_names[mode] = suggest_value(self.names[mode], self.suggested_names[mode], name)
        self.update_output_hint()
        self.tree.delete(*self.tree.get_children())
        for index, path in enumerate(self.paths):
            self.tree.insert("", "end", iid=str(index), values=(index+1, Path(path).name),
                             tags=("alternate",) if index % 2 else ())
        if selected is not None:
            self.tree.selection_set(str(selected))
            self.tree.focus(str(selected))
            self.tree.see(str(selected))
        self.update_controls()
        self.app.update_start_state()

    def update_output_hint(self, *_):
        if self.app.mode in PDF_MODES and self.paths:
            self.output_hint.configure(text=filename_hint(pdf_filename, self.names[self.app.mode].get()))
            self.output_hint.grid()
        else:
            self.output_hint.grid_remove()

    def update_controls(self):
        mode = self.app.mode
        if mode not in PDF_MODES:
            return
        selected = self.tree.selection()
        index = int(selected[0]) if selected else None
        can_edit = not self.app.busy
        for widget in (self.add, self.browse, self.page_entry, self.name, self.folder):
            widget.configure(state="normal" if can_edit else "disabled")
        self.angle.configure(state="readonly" if can_edit else "disabled")
        self.remove.configure(state="normal" if can_edit and index is not None else "disabled")
        count = self.page_counts.get(mode)
        description = ""
        if mode in PDF_PAGE_ACTIONS and self.paths:
            description = f"共 {count:,} 頁" if isinstance(count, int) else (count or "讀取頁數中…")
        self.page_count.configure(text=description)
        reversible = mode == "pdf_reorder" and can_edit and isinstance(count, int) and 1 < count <= MAX_PAGES
        self.reverse.configure(state="normal" if reversible else "disabled")
        for offset, button in ((-1, self.up), (1, self.down)):
            enabled = can_edit and self.merge and index is not None and 0 <= index+offset < len(self.paths)
            button.configure(state="normal" if enabled else "disabled")

    def move(self, offset):
        selected = self.tree.selection()
        if self.merge and selected and not self.app.busy:
            old = int(selected[0])
            new = old + offset
            if 0 <= new < len(self.paths):
                self.paths[old], self.paths[new] = self.paths[new], self.paths[old]
                self.refresh(new)
        return "break"

    def remove_selected(self):
        selected = self.tree.selection()
        if selected and not self.app.busy:
            self.paths.pop(int(selected[0]))
            self.count_requests.pop(self.app.mode, None)
            self.page_counts.pop(self.app.mode, None)
            self.refresh()

    def start(self):
        app = self.app
        mode = app.mode
        name = self.names[mode].get()
        output = self.folders[mode].get().strip()
        spec = None if self.merge else self.pages[mode].get().strip()
        rotation = ROTATION_ANGLES[self.rotation.get()] if mode == "pdf_rotate" else None
        paths = tuple(self.paths)
        if not output or (mode in PDF_PAGE_SETTINGS and mode != "pdf_rotate" and not spec):
            messagebox.showinfo("檢查設定", "請填寫輸出位置與必要的頁碼。", parent=app.root)
            return
        try:
            pdf_filename(name)
        except ArchiveError as exc:
            messagebox.showerror("檔名無效", str(exc), parent=app.root)
            return
        app.cancel.clear()
        app.mode_results[app.mode] = app.last_result = None
        app.update_result_buttons()
        app.progress["value"] = 0
        app.percent.configure(text="0%")
        app.status.configure(text="正在讀取 PDF…", fg=INK)
        app.detail.configure(text="請等候輸出完成。")
        app.set_busy(True)

        def work():
            def progress(*values):
                app.events.put(("progress", values))
            try:
                result = write_pdf(paths, output, name, page_spec=spec or None, rotation=rotation,
                                   page_action=PDF_PAGE_ACTIONS.get(mode, "select"),
                                   progress=progress, cancel=app.cancel)
                app.events.put(("done", result))
            except Cancelled as exc:
                app.events.put(("cancelled", str(exc)))
            except Exception as exc:
                app.events.put(("error", str(exc) or type(exc).__name__))

        threading.Thread(target=work, daemon=True).start()
