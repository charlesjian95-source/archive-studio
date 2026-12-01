"""Photo workspace layout. Conversion and queue behavior live in photo_panel."""
import tkinter as tk
from tkinter import ttk

from visual_theme import Card, MUTED, ACCENT, STAGE, DANGER, ROW_ALT, SUCCESS, WARNING
import photo_engine as photos


def build_workspace(self):
    from photo_panel import PDF_FORMAT, PDF_MARGINS, PDF_ORIENTATIONS, PDF_PAGE_SIZES
    from photo_panel import PRESETS, QUALITY_MODE, SIZES, TARGET_MODE
    app, p = self.app, self.app.px
    self.frame.grid_columnconfigure(0, weight=3, minsize=p(440))
    self.frame.grid_columnconfigure(1, weight=2, minsize=p(265))
    self.frame.grid_rowconfigure(0, weight=1)

    queue_card = Card(self.frame,p)
    queue_card.grid(row=0,column=0,sticky="nsew",pady=(0,p(10)))
    queue = queue_card.content
    queue.grid_columnconfigure(0,weight=1)
    queue.grid_rowconfigure(2,weight=1)
    self.queue_titlebar = tk.Frame(queue, bg=queue.cget("bg"))
    self.queue_titlebar.grid(row=0,column=0,sticky="ew",padx=p(10),pady=(p(5),p(8)))
    self.label(self.queue_titlebar,"照片清單",14,bold=True).pack(side="left")
    self.label(self.queue_titlebar,"支援拖放與整個資料夾",11,color=MUTED).pack(side="right")
    toolbar = tk.Frame(queue, bg=queue.cget("bg"))
    toolbar.grid(row=1,column=0,sticky="ew",padx=p(10),pady=(0,p(8)))
    self.add_button = ttk.Button(toolbar,text="加入照片",style="Secondary.TButton",
        image=app.visuals.icon("add",16),compound="left",command=self.choose_files)
    self.add_button.pack(side="left")
    self.folder_button = ttk.Button(toolbar,text="資料夾",image=app.visuals.icon("folder",16,MUTED),
        compound="left",command=self.choose_folder)
    self.folder_button.pack(side="left",padx=(p(6),0))
    self.remove_button = ttk.Button(toolbar,text="移出",style="Quiet.TButton",command=self.remove_selected)
    self.remove_button.pack(side="right")
    self.clear_button = ttk.Button(toolbar,text="清空",style="Quiet.TButton",command=self.clear)
    self.clear_button.pack(side="right",padx=(0,p(4)))

    queue_frame = tk.Frame(queue, bg=queue.cget("bg"))
    queue_frame.grid(row=2,column=0,sticky="nsew",padx=p(10))
    self.tree = ttk.Treeview(queue_frame,columns=("name","bytes","status","page"),
        displaycolumns=("name","bytes","status"),show="headings",height=5,selectmode="extended")
    for key,title in (("page","頁序"),("name","照片名稱"),("bytes","原始大小"),("status","狀態")):
        self.tree.heading(key,text=title,anchor="w")
    self.tree.column("page",width=p(52),minwidth=p(52),stretch=False,anchor="center")
    self.tree.column("name",width=p(250),minwidth=p(100))
    self.tree.column("bytes",width=p(80),minwidth=p(65),stretch=False)
    self.tree.column("status",width=p(105),minwidth=p(80),stretch=False)
    self.tree.tag_configure("alternate", background=ROW_ALT)
    self.tree.tag_configure("done", foreground=SUCCESS)
    self.tree.tag_configure("above_target", foreground=WARNING)
    self.tree.tag_configure("error", foreground=DANGER)
    scroll = ttk.Scrollbar(queue_frame,orient="vertical",command=self.tree.yview)
    self.tree.configure(yscrollcommand=scroll.set)
    self.tree.pack(side="left",fill="both",expand=True)
    scroll.pack(side="right",fill="y")
    self.tree.bind("<<TreeviewSelect>>",self.selection_changed)
    self.tree.bind("<Delete>",lambda event:self.remove_selected())
    self.tree.bind("<Control-a>",self.select_all)
    self.tree.bind("<Alt-Up>", lambda event: self.move_selected(-1))
    self.tree.bind("<Alt-Down>", lambda event: self.move_selected(1))
    self.empty = ttk.Button(queue_frame, text="選取照片", style="Primary.TButton",
        image=app.visuals.icon("add", 17, "white"), compound="left", command=self.choose_files)
    self.empty.place(relx=.5,rely=.6,anchor="center")
    def size_empty(event):
        self.empty.configure(style="Small.TButton" if event.height < p(88) else "Primary.TButton",
                             compound="none" if event.height < p(88) else "left")
    queue_frame.bind("<Configure>", size_empty)
    self.queue_footer = tk.Frame(queue, bg=queue.cget("bg"))
    self.queue_footer.grid(row=3,column=0,sticky="ew",padx=p(10),pady=(p(7),p(5)))
    self.count = self.label(self.queue_footer,"尚未加入照片",11,color=MUTED)
    self.count.pack(side="left")
    self.order_controls = tk.Frame(self.queue_footer, bg=queue.cget("bg"))
    self.move_up = ttk.Button(self.order_controls, text="上移", style="Small.TButton",
        command=lambda: self.move_selected(-1))
    self.move_up.pack(side="left", padx=(0,p(5)))
    self.move_down = ttk.Button(self.order_controls, text="下移", style="Small.TButton",
        command=lambda: self.move_selected(1))
    self.move_down.pack(side="left")

    settings_card = Card(self.frame,p)
    settings_card.grid(row=1,column=0,sticky="ew",pady=(0,p(10)))
    settings = settings_card.content
    settings.grid_columnconfigure(0,weight=1)
    top = tk.Frame(settings, bg=settings.cget("bg"))
    top.grid(row=0,column=0,sticky="ew",padx=p(10),pady=(p(5),p(8)))
    self.label(top,"輸出設定",14,bold=True).pack(side="left")
    self.preset_combo = ttk.Combobox(top,textvariable=self.preset,values=list(PRESETS),width=22,
        state="readonly",font=app.font(12))
    self.preset_combo.pack(side="right")
    self.preset_combo.bind("<<ComboboxSelected>>",lambda event:self.apply_preset())
    fields = tk.Frame(settings, bg=settings.cget("bg"))
    fields.grid(row=1,column=0,sticky="ew",padx=p(10))
    fields.grid_columnconfigure(0,weight=1,uniform="fields")
    fields.grid_columnconfigure(1,weight=1,uniform="fields")
    self.label(fields,"輸出格式",11,color=MUTED).grid(row=0,column=0,sticky="w",pady=(0,p(4)))
    self.resize_label = self.label(fields,"最長邊（保持比例）",11,color=MUTED)
    self.resize_label.grid(row=2,column=0,sticky="w",pady=(p(7),p(4)))
    self.background_label = self.label(fields,"透明區域背景",11,color=MUTED)
    self.background_label.grid(row=2,column=1,sticky="w",pady=(p(7),p(4)))
    self.format_combo = ttk.Combobox(fields,textvariable=self.format,values=(*photos.available_formats(), PDF_FORMAT),
        state="readonly",width=8,font=app.font(13))
    self.format_combo.grid(row=1,column=0,sticky="ew",padx=(0,p(10)))
    self.format_combo.bind("<<ComboboxSelected>>",lambda event:self.refresh_options())
    self.lossless_label = self.label(fields, "照片品質", 11, color=MUTED)
    self.lossless_label.grid(row=0, column=1, sticky="w", pady=(0, p(4)))
    self.compression_combo = ttk.Combobox(fields, textvariable=self.compression_mode,
        values=(QUALITY_MODE, TARGET_MODE), state="readonly", width=12, font=app.font(11))
    self.compression_combo.grid(row=0, column=1, sticky="ew", pady=(0, p(4)))
    self.compression_combo.bind("<<ComboboxSelected>>", lambda event: self.refresh_options())
    self.quality_frame = tk.Frame(fields, bg=fields.cget("bg"))
    self.quality_frame.grid(row=1,column=1,sticky="ew")
    self.quality_frame.grid_columnconfigure(0,weight=1)
    self.quality_slider = ttk.Scale(self.quality_frame,from_=1,to=100,variable=self.quality,
        command=lambda value:self.quality_changed(value))
    self.quality_slider.grid(row=0,column=0,sticky="ew")
    self.quality_label = self.label(self.quality_frame,"90",13,color=ACCENT,bold=True)
    self.quality_label.grid(row=0,column=1,padx=(p(8),0))
    self.target_frame = tk.Frame(fields, bg=fields.cget("bg"))
    self.target_frame.grid(row=1, column=1, sticky="ew")
    self.target_frame.grid_columnconfigure(1, weight=1)
    self.label(self.target_frame, "每張", 11, color=MUTED).grid(row=0, column=0)
    self.target_entry = ttk.Entry(self.target_frame, textvariable=self.target_kb, width=6, font=app.font(13))
    self.target_entry.grid(row=0, column=1, sticky="ew", padx=p(5))
    self.label(self.target_frame, "KB", 11, color=MUTED).grid(row=0, column=2)
    self.pdf_name_label = self.label(fields, "PDF 檔名", 11, color=MUTED)
    self.pdf_name_label.grid(row=0, column=1, sticky="w", pady=(0, p(4)))
    self.pdf_name_entry = ttk.Entry(fields, textvariable=self.pdf_name, width=12, font=app.font(13))
    self.pdf_name_entry.grid(row=1, column=1, sticky="ew")
    self.pdf_page_controls = tk.Frame(fields, bg=fields.cget("bg"))
    self.pdf_page_controls.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(p(7),p(6)))
    for col, (label, variable, choices, attribute) in enumerate((
            ("頁面大小", self.pdf_page_size, PDF_PAGE_SIZES, "pdf_page_size_combo"),
            ("頁面方向", self.pdf_orientation, PDF_ORIENTATIONS, "pdf_orientation_combo"),
            ("邊距", self.pdf_margin, PDF_MARGINS, "pdf_margin_combo"))):
        self.pdf_page_controls.columnconfigure(col, weight=1, uniform="pdf")
        self.label(self.pdf_page_controls, label, 11, color=MUTED).grid(
            row=0, column=col, sticky="w", pady=(0,p(4)))
        combo = ttk.Combobox(self.pdf_page_controls, textvariable=variable, values=tuple(choices),
            state="readonly", width=8, font=app.font(13))
        combo.grid(row=1, column=col, sticky="ew", padx=(0,p(9) if col < 2 else 0))
        combo.bind("<<ComboboxSelected>>", lambda event: self.refresh_options())
        setattr(self, attribute, combo)
    self.resize_combo = ttk.Combobox(fields,textvariable=self.resize,values=SIZES,state="readonly",width=16,font=app.font(13))
    self.resize_combo.grid(row=3,column=0,sticky="ew",padx=(0,p(10)))
    self.resize_combo.bind("<<ComboboxSelected>>",lambda event:self.refresh_options())
    self.background_combo = ttk.Combobox(fields,textvariable=self.background,values=("白色背景","黑色背景"),
        state="readonly",width=12,font=app.font(13))
    self.background_combo.grid(row=3,column=1,sticky="ew")
    self.background_combo.bind("<<ComboboxSelected>>",lambda event:self.refresh_options())
    self.extras = extras = tk.Frame(settings, bg=settings.cget("bg"))
    extras.grid(row=2,column=0,sticky="ew",padx=p(10),pady=(p(7),p(6)))
    self.metadata_button = ttk.Checkbutton(extras,text="保留拍攝資訊（含位置）",variable=self.metadata,command=self.refresh_options)
    self.metadata_button.pack(side="left")
    self.custom_frame = tk.Frame(extras, bg=extras.cget("bg"))
    self.label(self.custom_frame,"長邊",11).pack(side="left")
    self.custom_entry = ttk.Entry(self.custom_frame,textvariable=self.custom_edge,width=6,font=app.font(12))
    self.custom_entry.pack(side="left",padx=p(4))
    self.label(self.custom_frame,"px",11).pack(side="left")
    self.custom_entry.bind("<KeyRelease>",lambda event:self.schedule_preview())
    self.note = self.label(settings,"",11,color=MUTED)
    self.note.grid(row=3,column=0,sticky="ew",padx=p(10),pady=(0,p(6)))
    destination = tk.Frame(settings, bg=settings.cget("bg"))
    destination.grid(row=4,column=0,sticky="ew",padx=p(10),pady=(0,p(5)))
    destination.grid_columnconfigure(1,weight=1)
    self.label(destination,"儲存至",11,color=MUTED).grid(row=0,column=0,padx=(0,p(7)))
    self.output_entry = ttk.Entry(destination,textvariable=self.output,font=app.font(12),width=16)
    self.output_entry.grid(row=0,column=1,sticky="ew")
    self.output_entry.bind("<KeyRelease>",lambda event:setattr(self,"output_chosen",True))
    self.browse_button = ttk.Button(destination,text="瀏覽",command=self.choose_output,style="Small.TButton")
    self.browse_button.grid(row=0,column=2,padx=(p(6),0))

    preview_card = Card(self.frame,p)
    preview_card.grid(row=0,column=1,rowspan=2,sticky="nsew",padx=(p(12),0),pady=(0,p(10)))
    self.preview_frame = preview_card.content
    self.preview_frame.grid_columnconfigure(0,weight=1)
    self.preview_frame.grid_rowconfigure(2,weight=1)
    title = tk.Frame(self.preview_frame, bg=self.preview_frame.cget("bg"))
    title.grid(row=0,column=0,sticky="ew",padx=p(10),pady=(p(5),p(8)))
    self.label(title,"照片預覽",14,bold=True).pack(side="left")
    self.zoom_button = ttk.Button(title,text="放大",command=self.show_preview,width=4,style="Small.TButton")
    self.zoom_button.pack(side="right")
    toggles = tk.Frame(self.preview_frame, bg=self.preview_frame.cget("bg"))
    toggles.grid(row=1,column=0,sticky="ew",padx=p(10),pady=(0,p(8)))
    self.before_button = ttk.Radiobutton(toggles,text="原圖",value="before",variable=self.preview_choice,command=self.render_preview)
    self.before_button.pack(side="left")
    self.after_button = ttk.Radiobutton(toggles,text="轉檔結果",value="after",variable=self.preview_choice,command=self.render_preview)
    self.after_button.pack(side="left",padx=(p(12),0))
    self.canvas = tk.Canvas(self.preview_frame,bg=STAGE,highlightthickness=0,bd=0,width=1,height=1)
    self.canvas.grid(row=2,column=0,sticky="nsew",padx=p(8))
    self.canvas.bind("<Configure>",lambda event:self.render_preview())
    self.canvas.bind("<Double-1>",lambda event:self.show_preview())
    self.preview_info = self.label(self.preview_frame,"選取一張照片，查看轉檔效果。",12,color=MUTED,wraplength=p(290),justify="left")
    self.preview_info.grid(row=3,column=0,sticky="ew",padx=p(10),pady=p(10))
