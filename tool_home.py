"""Tool directory for the Archive Studio start page."""
import tkinter as tk
from tkinter import ttk

from visual_theme import ACCENT, BG, INK, MUTED, Card


TOOLS = (
    ("compress", "壓縮檔案", "將檔案和資料夾打包成 ZIP、TAR 或 TAR.GZ。", "#dcefe9", "#166652"),
    ("extract", "解壓縮", "開啟 ZIP、RAR 或 TAR，可先查看裡面的檔案。", "#dfeaf6", "#265c91"),
    ("convert", "壓縮包互轉", "批次將壓縮包轉成 ZIP、TAR 或 TAR.GZ。", "#eae5f7", "#6e458c"),
    ("photos", "照片轉檔", "批次轉換 HEIC、JPG 等照片，可調整尺寸。", "#e2eddc", "#456636"),
    ("pdf", "照片轉 PDF", "把多張照片排好順序，合併成一份 PDF。", "#f4e4dd", "#994a37"),
    ("video", "影片轉 MP4", "將 MPG 或 MPEG 影片轉成 MP4，保留聲音。", "#f3ead8", "#7c581b"),
    ("pdf_merge", "合併 PDF", "將多份 PDF 依指定順序合成一份。", "#dceaf3", "#315d80"),
    ("pdf_extract", "擷取 PDF 頁面", "輸入頁碼，把需要的頁面另存成 PDF。", "#eadff0", "#74468c"),
    ("pdf_rotate", "旋轉 PDF 頁面", "調整整份 PDF 或指定頁面的方向。", "#d9edec", "#206864"),
    ("pdf_remove", "移除 PDF 頁面", "指定要移除的頁碼，保留其餘頁面。", "#f2e2e6", "#87475a"),
    ("pdf_reorder", "重排 PDF 頁面", "自訂整份文件的頁序，或一鍵倒序。", "#e2ebd9", "#476c36"),
)


class ToolHome(tk.Frame):
    def __init__(self, app, parent):
        super().__init__(parent, bg=BG)
        self.app = app
        p = app.px
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill="both", expand=True)
        self.horizontal_pad = 0
        self.bind("<Configure>", self._center)

        heading = app.label(self.body, "選擇工具", 30, INK, True)
        heading.pack(anchor="w", pady=(p(8), p(6)))
        app.label(self.body, "也可以把檔案直接拖到這裡開啟對應工具。", 13, MUTED).pack(
            anchor="w", pady=(0, p(22)))

        grid = tk.Frame(self.body, bg=BG)
        grid.pack(fill="x")
        self.buttons = {}
        for col in range(3):
            grid.columnconfigure(col, weight=1, uniform="home")
        for index, (key, title, description, tint, ink) in enumerate(TOOLS):
            row, col = divmod(index, 3)
            tile = Card(grid, p, radius=18, inset=14)
            tile.grid(row=row, column=col, sticky="nsew", padx=(0 if col == 0 else p(6),
                      0 if col == 2 else p(6)), pady=(0 if row == 0 else p(6), p(6)))
            body = tile.content
            body.columnconfigure(0, weight=1)
            command = lambda tool=key: app.open_tool(tool)
            button = ttk.Button(body, text=title, style="Tool.TButton", compound="left",
                                image=app.visuals.icon(key, 32, ink, badge=tint), command=command)
            button.grid(row=0, column=0, sticky="ew")
            button.bind("<Return>", lambda event, run=command: run())
            self.buttons[key] = button
            desc = app.label(body, description, 13, MUTED, wraplength=p(194), justify="left")
            desc.grid(row=1, column=0, sticky="new", padx=p(10), pady=(p(3), p(11)))
            desc.configure(cursor="hand2")
            desc.bind("<Button-1>", lambda event, run=command: run())

    def _center(self, event):
        padding = max(0, (event.width - self.app.px(1100)) // 2)
        if padding != self.horizontal_pad:
            self.body.pack_configure(padx=padding)
            self.horizontal_pad = padding
