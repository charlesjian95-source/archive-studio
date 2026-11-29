"""Search an archive's member list and check its integrity without extracting."""
from pathlib import Path
from queue import Empty, SimpleQueue
import threading
import time
import tkinter as tk
from tkinter import simpledialog, ttk
import unicodedata

import archive_engine as engine
from visual_theme import BG, DANGER, INK, MUTED, ROW_ALT, SUCCESS, Card

PAGE_SIZE = 200


def _formatted_size(size):
    if size < 1024:
        return f"{size} B"
    for unit in ("KB", "MB", "GB"):
        size /= 1024
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}"


def _search_key(text):
    return unicodedata.normalize("NFC", text).casefold()


class ArchiveInspector:
    def __init__(self, parent, source):
        self.source = Path(source)
        self.password = None
        self.members = ()
        self.matches = ()
        self.page = 0
        self.loaded = False
        self.cancel = threading.Event()
        self.events = SimpleQueue()
        self.job = None
        self.poll_id = None
        self.window = window = tk.Toplevel(parent)
        window.withdraw()
        window.title("壓縮包內容")
        window.configure(bg=BG)
        window.transient(parent)
        window.protocol("WM_DELETE_WINDOW", self.close)
        window.bind("<Escape>", lambda event: self.close())
        scale = max(1.0, parent.winfo_fpixels("1i") / 96)

        def px(n):
            return round(n * scale)

        width = min(px(770), parent.winfo_width(), window.winfo_screenwidth() - px(24))
        height = min(px(560), parent.winfo_height(), window.winfo_screenheight() - px(74))
        if width <= 1 or height <= 1:
            width, height = px(720), px(530)
        window.geometry(f"{width}x{height}")
        window.minsize(min(width, px(540)), min(height, px(410)))
        body = tk.Frame(window, bg=BG)
        body.pack(fill="both", expand=True, padx=px(19), pady=px(16))
        name = self.source.name
        if len(name) > 42:
            name = name[:30] + "…" + name[-11:]
        tk.Label(body, text=name, bg=BG, fg=INK,
                 font=("Microsoft JhengHei UI", -px(21), "bold"), anchor="w").pack(fill="x")
        self.summary = tk.Label(body, text="讀取檔案清單…", bg=BG, fg=MUTED, anchor="w")
        self.summary.pack(fill="x", pady=(0, px(9)))

        card = Card(body, px)
        card.pack(fill="both", expand=True)
        content = card.content
        search = tk.Frame(content, bg="white")
        search.pack(fill="x", padx=px(6), pady=(px(5), px(8)))
        tk.Label(search, text="搜尋檔名或路徑", bg="white", fg=INK).pack(side="left", padx=(0, px(8)))
        self.query = tk.StringVar(master=window)
        self.search = ttk.Entry(search, textvariable=self.query, state="disabled")
        self.search.pack(side="left", fill="x", expand=True)
        self.query.trace_add("write", lambda *_: self.filter_members())
        window.bind("<Control-f>", lambda event: self.search.focus_set())

        rows = tk.Frame(content, bg="white")
        rows.pack(fill="both", expand=True)
        rows.columnconfigure(0, weight=1)
        rows.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(rows, columns=("name", "kind", "size"), show="headings",
                                 selectmode="browse", height=5)
        self.tree.heading("name", text="壓縮包內的路徑")
        self.tree.heading("kind", text="類型")
        self.tree.heading("size", text="原始大小", anchor="e")
        self.tree.column("name", minwidth=px(205), width=px(470))
        self.tree.column("kind", minwidth=px(63), width=px(72), stretch=False)
        self.tree.column("size", minwidth=px(83), width=px(91), anchor="e", stretch=False)
        self.tree.tag_configure("even", background=ROW_ALT)
        self.tree.bind("<<TreeviewSelect>>", self.show_selected_path)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(rows, orient="vertical", command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)

        tools = tk.Frame(content, bg="white")
        tools.pack(fill="x", padx=px(5), pady=(px(6), px(3)))
        self.previous = ttk.Button(tools, text="上一頁", style="Small.TButton",
                                   command=lambda: self.turn_page(-1), state="disabled")
        self.previous.pack(side="left")
        self.next = ttk.Button(tools, text="下一頁", style="Small.TButton",
                               command=lambda: self.turn_page(1), state="disabled")
        self.next.pack(side="left", padx=px(5))
        self.page_info = tk.Label(tools, text="", bg="white", fg=MUTED, anchor="w")
        self.page_info.pack(side="left", padx=(px(3), 0))
        self.selected_path = tk.StringVar(master=window)
        ttk.Entry(content, textvariable=self.selected_path, state="readonly").pack(
            fill="x", padx=px(5), pady=(px(4), px(3)))

        self.status = tk.Label(body, text="", bg=BG, fg=MUTED, anchor="w",
                               justify="left", wraplength=width - px(53))
        self.status.pack(fill="x", pady=(px(7), px(3)))
        self.progress = ttk.Progressbar(body, mode="determinate", maximum=100)
        self.progress.pack(fill="x")
        actions = tk.Frame(body, bg=BG)
        actions.pack(fill="x", pady=(px(8), 0))
        self.verify = ttk.Button(actions, text="檢查完整性", style="Primary.TButton",
                                 state="disabled", command=lambda: self.run("verify"))
        self.verify.pack(side="left")
        self.stop = ttk.Button(actions, text="取消檢查", style="Footer.TButton",
                               state="disabled", command=self.request_cancel)
        self.stop.pack(side="left", padx=px(8))
        ttk.Button(actions, text="關閉", style="Footer.TButton", command=self.close).pack(side="right")
        window.bind("<Configure>", self._resize_status, add="+")
        window.deiconify()
        window.grab_set()
        window.focus_set()
        self.run("load")
        self.poll_id = window.after(50, self.poll)

    def _resize_status(self, event):
        if event.widget is self.window:
            self.status.configure(wraplength=max(200, int(event.width * .92)))

    def show_selected_path(self, _event=None):
        selection = self.tree.selection()
        self.selected_path.set(self.tree.set(selection[0], "name") if selection else "")

    def filter_members(self):
        phrase = _search_key(self.query.get().strip())
        self.matches = (
            tuple(member for member in self.members if phrase in _search_key(member.name))
            if phrase else self.members
        )
        self.page = 0
        self.render_page()

    def turn_page(self, amount):
        self.page += amount
        self.render_page()

    def render_page(self):
        children = self.tree.get_children()
        if children:
            self.tree.delete(*children)
        self.selected_path.set("")
        offset = self.page * PAGE_SIZE
        for row, member in enumerate(self.matches[offset:offset + PAGE_SIZE]):
            self.tree.insert("", "end", values=(member.name,
                "資料夾" if member.is_dir else "檔案",
                "—" if member.is_dir else _formatted_size(member.size)),
                tags=("even",) if row % 2 == 0 else ())
        pages = max(1, (len(self.matches) + PAGE_SIZE - 1) // PAGE_SIZE)
        count = len(self.matches)
        self.page_info.configure(text=f"{count:,} 項 · {self.page + 1} / {pages} 頁" if count else "沒有符合的項目")
        self.previous.configure(state="normal" if self.page else "disabled")
        self.next.configure(state="normal" if self.page + 1 < pages else "disabled")

    def run(self, job):
        if self.job is not None:
            return
        self.job = job
        password = self.password
        self.cancel.clear()
        self.progress["value"] = 0
        self.status.configure(text="正在讀取壓縮包…" if job == "load" else "正在讀取檔案內容…", fg=MUTED)
        self.verify.configure(state="disabled")
        self.stop.configure(state="normal" if job == "verify" else "disabled")

        def worker():
            last_update = 0.0

            def progress(fraction, _current, _done, _total):
                nonlocal last_update
                now = time.monotonic()
                if now - last_update >= .12:
                    self.events.put(("progress", fraction))
                    last_update = now

            try:
                if job == "load":
                    payload = engine.inspect_archive(self.source, self.cancel, password=password)
                else:
                    payload = engine.verify_archive(self.source, progress, self.cancel, password=password)
                self.events.put(("done", payload))
            except engine.PasswordRequired as exc:
                self.events.put(("password", str(exc)))
            except engine.Cancelled:
                self.events.put(("cancelled", None))
            except Exception as exc:
                self.events.put(("error", str(exc) or type(exc).__name__))

        threading.Thread(target=worker, daemon=True).start()

    def request_cancel(self):
        self.cancel.set()
        self.stop.configure(state="disabled")
        self.status.configure(text="正在取消…")

    def poll(self):
        self.poll_id = None
        while True:
            try:
                event, data = self.events.get_nowait()
            except Empty:
                break
            if event == "progress":
                self.progress["value"] = data * 100
                continue
            job, self.job = self.job, None
            self.stop.configure(state="disabled")
            if event == "done" and job == "load":
                self.members = data
                self.loaded = True
                total = _formatted_size(sum(member.size for member in data))
                self.summary.configure(text=f"{len(data):,} 個項目 · 解壓後 {total}")
                self.search.configure(state="normal")
                self.filter_members()
                self.status.configure(text="可搜尋壓縮包內容，或檢查檔案是否能完整讀取。")
                self.search.focus_set()
            elif event == "done":
                files, size = data
                self.progress["value"] = 100
                text = f"檢查完成，已讀取 {files:,} 個檔案（{_formatted_size(size)}）。"
                if self.source.name.lower().endswith((".tar", ".tgz", ".tbz2", ".txz", ".tar.gz", ".tar.bz2", ".tar.xz")):
                    text += "\nTAR 會檢查結構與大小，格式本身沒有逐檔校驗值。"
                self.status.configure(text=text, fg=SUCCESS)
            elif event == "password":
                self.password = simpledialog.askstring("RAR 密碼", data, show="●", parent=self.window)
                if self.password:
                    self.run(job)
                else:
                    self.status.configure(text="已取消輸入密碼。")
            elif event == "cancelled":
                self.status.configure(text="已取消檢查。")
            else:
                self.status.configure(text="讀取失敗\n" + data[:500], fg=DANGER)
                if job == "load":
                    self.summary.configure(text="無法載入檔案清單")
            self.verify.configure(state="normal" if self.loaded and self.job is None else "disabled")
        self.poll_id = self.window.after(50, self.poll)

    def close(self):
        self.cancel.set()
        self.password = None
        if self.poll_id is not None:
            self.window.after_cancel(self.poll_id)
        self.window.destroy()


def show_archive_inspector(parent, path):
    return ArchiveInspector(parent, path)
