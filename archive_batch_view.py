"""Show the result and output location for each archive in a batch."""

import os
import tkinter as tk
from tkinter import messagebox, ttk

from visual_theme import BG, INK, MUTED, ROW_ALT


STATUSES = {
    "done": "完成", "error": "失敗", "skipped": "已跳過",
    "cancelled": "已取消", "pending": "尚未處理",
}


def show_batch_results(app, result, source_label="壓縮包"):
    p = app.px
    dialog = tk.Toplevel(app.root)
    dialog.title(source_label + "處理結果")
    width = min(p(820), dialog.winfo_screenwidth() - p(48))
    height = min(p(490), dialog.winfo_screenheight() - p(72))
    dialog.geometry("%dx%d" % (width, height))
    dialog.minsize(min(p(480), width), min(p(360), height))
    dialog.configure(bg=BG)
    dialog.transient(app.root)
    dialog.bind("<Escape>", lambda event: dialog.destroy())

    summary = "完成 %d　失敗 %d　跳過 %d　共 %d 個%s" % (
        result.completed, result.failures, result.skipped, len(result.items), source_label)
    app.label(dialog, summary, 13, INK, True).pack(anchor="w", padx=p(16), pady=(p(14), p(8)))
    body = tk.Frame(dialog, bg=BG)
    body.pack(fill="both", expand=True, padx=p(16))
    table = ttk.Treeview(body, columns=("source", "status", "detail"),
                         show="headings", selectmode="browse")
    for key, heading, size in (("source", source_label, 210), ("status", "結果", 84),
                               ("detail", "輸出位置或原因", 405)):
        table.heading(key, text=heading, anchor="w")
        table.column(key, width=p(size), minwidth=p(70), stretch=key != "status")
    table.tag_configure("alternate", background=ROW_ALT)
    scroll = ttk.Scrollbar(body, orient="vertical", command=table.yview)
    table.configure(yscrollcommand=scroll.set)
    table.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")

    for index, item in enumerate(result.items):
        preview = item.output.name if item.output else item.message.split("\n", 1)[0]
        table.insert("", "end", iid=str(index), values=(item.source.name, STATUSES[item.status], preview),
                     tags=("alternate",) if index % 2 else ())

    detail = tk.Text(dialog, height=4, wrap="word", font=app.font(12), relief="flat",
                     fg=MUTED, padx=p(8), pady=p(6), state="disabled")
    detail.pack(fill="x", padx=p(16), pady=(p(10), 0))
    actions = tk.Frame(dialog, bg=BG)
    actions.pack(fill="x", padx=p(16), pady=p(10))

    def selected_item():
        selection = table.selection()
        return result.items[int(selection[0])] if selection else None

    def select(event=None):
        item = selected_item()
        if item:
            outcome = str(item.output) if item.output else item.message or STATUSES[item.status]
            detail.configure(state="normal")
            detail.delete("1.0", "end")
            detail.insert("1.0", str(item.source) + "\n" + outcome)
            detail.configure(state="disabled")
        open_output.configure(state="normal" if item and item.output else "disabled")

    def open_selected(event=None):
        item = selected_item()
        if item and item.output:
            try:
                os.startfile(str(item.output if item.output.is_dir() else item.output.parent))
            except OSError as exc:
                messagebox.showerror("無法開啟輸出位置", str(exc), parent=dialog)

    open_output = ttk.Button(actions, text="開啟選取項目的輸出位置", command=open_selected)
    open_output.pack(side="left")
    ttk.Button(actions, text="關閉", command=dialog.destroy).pack(side="right")
    table.bind("<<TreeviewSelect>>", select)
    if result.items:
        table.selection_set("0")
        table.focus("0")
    select()
    return dialog
