"""Code-native desktop visuals shared by the archive and photo workspaces."""
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageDraw, ImageTk

BG = "#eef4f2"
INK = "#152b2a"
MUTED = "#4e645f"
ACCENT = "#086b60"
ACCENT_DARK = "#05554c"
ACCENT_MARK = "#a9e6d9"
LINE = "#cbdcd6"
SOFT = "#dcefe9"
NAV = "#deebe6"
STAGE = "#edf5f2"
FIELD = "#f7faf9"
ROW_ALT = "#f5f9f7"
CHECKER = "#dce9e5"
EMPTY_INK = "#78948c"
DISABLED = "#61736e"
DISABLED_BG = "#e5eeeb"
SUCCESS = "#17643e"
WARNING = "#854600"
DANGER = "#a03345"


class Card(tk.Frame):
    """A rounded surface with an ordinary Tk frame for its contents."""
    def __init__(self, parent, px, color="white", outline=LINE, radius=14, inset=7, **kwargs):
        super().__init__(parent, bg=parent.cget("bg"), bd=0, highlightthickness=0, **kwargs)
        self.color, self.outline, self.radius = color, outline, px(radius)
        self.canvas = tk.Canvas(self, bg=parent.cget("bg"), highlightthickness=0, bd=0)
        self.canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.content = tk.Frame(self, bg=color, bd=0)
        self.content.pack(fill="both", expand=True, padx=px(inset), pady=px(inset))
        self.bind("<Configure>", self.paint, add="+")

    def paint(self, event=None):
        w, h, r = self.winfo_width()-1, self.winfo_height()-1, self.radius
        r = min(r, max(1,w//2), max(1,h//2))
        points = (r,1,w-r,1,w,1,w,r,w,h-r,w,h,w-r,h,r,h,1,h,1,h-r,1,r,1,1)
        self.canvas.delete("surface")
        self.canvas.create_polygon(points, smooth=True, splinesteps=24, fill=self.color,
                                   outline=self.outline, width=1, tags="surface")
        self.canvas.tk.call("lower", self.canvas._w)


class Visuals:
    def __init__(self, app):
        self.app, self.root, self.px = app, app.root, app.px
        self.images = {}

    def icon(self, name, size=20, color=ACCENT, badge=None):
        key = (name, size, color, badge)
        if key in self.images:
            return self.images[key]
        side = self.px(size)
        factor = 3
        image = Image.new("RGBA", (side*factor, side*factor))
        draw = ImageDraw.Draw(image)
        u = side*factor/(32 if badge else 24)
        inset = 4*u if badge else 0
        def box(points): return tuple(round(v*u + inset) for v in points)
        line = max(2, round(1.6*u))
        if badge:
            draw.rounded_rectangle((0, 0, side*factor - 1, side*factor - 1),
                                   radius=round(7*u), fill=badge)
        if name == "brand":
            draw.rounded_rectangle(box((0,0,24,24)), radius=round(6*u), fill=ACCENT)
            draw.rounded_rectangle(box((6,5,18,20)), radius=round(2*u), outline="white", width=line)
            draw.line(box((12,5,12,15)), fill=ACCENT_MARK, width=line)
            for y in (7,10,13):
                draw.line(box((10.5,y,13.5,y)), fill="white", width=max(1,round(u)))
            draw.rounded_rectangle(box((10,15,14,18)), radius=round(u), fill="white")
        elif name in ("compress", "extract"):
            draw.rounded_rectangle(box((4,4,20,20)), radius=round(3*u), outline=color, width=line)
            draw.line(box((4,9,20,9)), fill=color, width=line)
            if name == "compress":
                draw.line(box((12,12,12,18)), fill=color, width=line)
                draw.line(box((9,15,12,18,15,15)), fill=color, width=line, joint="curve")
            else:
                draw.line(box((12,18,12,12)), fill=color, width=line)
                draw.line(box((9,15,12,12,15,15)), fill=color, width=line, joint="curve")
        elif name == "convert":
            draw.line(box((4,8,19,8,16,5)), fill=color, width=line, joint="curve")
            draw.line(box((20,16,5,16,8,19)), fill=color, width=line, joint="curve")
        elif name == "photos":
            draw.rounded_rectangle(box((3,4,21,20)), radius=round(3*u), outline=color, width=line)
            draw.ellipse(box((6,7,10,11)), fill=color)
            draw.line(box((4,17,10,12,14,16,17,13,21,17)), fill=color, width=line, joint="curve")
        elif name == "video":
            draw.rounded_rectangle(box((3,5,21,19)), radius=round(3*u), outline=color, width=line)
            draw.polygon([box((10,8)), box((16,12)), box((10,16))], fill=color)
        elif name in ("pdf", "pdf_merge", "pdf_extract", "pdf_remove", "pdf_reorder"):
            draw.line(box((6,3,15,3,19,7,19,21,6,21,6,3)), fill=color, width=line, joint="curve")
            draw.line(box((14,3,14,8,19,8)), fill=color, width=line)
            if name == "pdf_remove":
                draw.line(box((9,14,16,14)), fill=color, width=line)
            elif name == "pdf_reorder":
                draw.line(box((9,13,16,13,14,11)), fill=color, width=line, joint="curve")
                draw.line(box((16,17,9,17,11,19)), fill=color, width=line, joint="curve")
            else:
                draw.line(box((9,13,16,13)), fill=color, width=line)
                draw.line(box((9,17,14,17)), fill=color, width=line)
        elif name == "pdf_rotate":
            draw.arc(box((4,4,20,20)), start=25, end=323, fill=color, width=line)
            draw.line(box((15,8,19,8,19,4)), fill=color, width=line, joint="curve")
        elif name == "home":
            draw.line(box((3,11,12,4,21,11)), fill=color, width=line, joint="curve")
            draw.line(box((6,10,6,20,10,20,10,14,14,14,14,20,18,20,18,10)),
                      fill=color, width=line, joint="curve")
        elif name == "folder":
            draw.line(box((3,8,3,5,10,5,13,8,21,8,21,20,3,20,3,8,21,8)), fill=color, width=line, joint="curve")
        elif name == "add":
            draw.line(box((12,5,12,19)), fill=color, width=line)
            draw.line(box((5,12,19,12)), fill=color, width=line)
        elif name == "settings":
            for y, x in ((6,9),(12,16),(18,7)):
                draw.line(box((3,y,21,y)), fill=color, width=line)
                draw.ellipse(box((x-2,y-2,x+2,y+2)), fill=BG, outline=color, width=max(1,round(u)))
        elif name == "open":
            draw.line(box((13,4,21,4,21,12)), fill=color, width=line)
            draw.line(box((21,4,11,14)), fill=color, width=line)
            draw.line(box((9,5,4,5,4,20,19,20,19,15)), fill=color, width=line, joint="curve")
        image = image.resize((side,side), Image.Resampling.LANCZOS)
        result = ImageTk.PhotoImage(image, master=self.root)
        self.images[key] = result
        return result

    def apply(self):
        app, p = self.app, self.px
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", font=app.font(), background=BG, foreground=INK)
        style.configure("TCheckbutton", background="white", foreground=MUTED, padding=0)
        style.map("TCheckbutton", background=[("active","white")], foreground=[("disabled",DISABLED)])
        style.configure("TRadiobutton", background="white", foreground=MUTED, padding=(p(2),p(3)))
        style.map("TRadiobutton", background=[("active","white")], foreground=[("selected",ACCENT)])

        def skin(name, fill, hover, text, outline=None, padding=(12,8), disabled=DISABLED_BG):
            states = []
            focus_outline = INK if fill == ACCENT else ACCENT
            for variant, color, edge in (("normal",fill,outline),("hover",hover,outline),
                                         ("pressed",hover,outline),("disabled",disabled,None),
                                         ("focus",fill,focus_outline)):
                side = p(42)
                im = Image.new("RGBA", (side*3,side*3))
                d = ImageDraw.Draw(im)
                d.rounded_rectangle((1,1,side*3-2,side*3-2), radius=p(7)*3, fill=color,
                                    outline=edge, width=p(2)*3 if variant == "focus" else 3)
                im = im.resize((side,side),Image.Resampling.LANCZOS)
                photo = ImageTk.PhotoImage(im,master=self.root)
                self.images[(name,variant)] = photo
                states.append(photo)
            element = "Studio."+name
            style.element_create(element,"image",states[0],("disabled",states[3]),
                ("pressed",states[2]),("focus",states[4]),("active",states[1]),border=p(7),padding=0,width=0,height=0,sticky="nsew")
            style.layout(name,[(element,{"sticky":"nsew","children":[("Button.padding",{
                "sticky":"nsew","children":[("Button.label",{"sticky":"nsew"})]})]})])
            style.configure(name,font=app.font(13),foreground=text,padding=(p(padding[0]),p(padding[1])),
                            background="white",borderwidth=0,anchor="center")
            style.map(name,foreground=[("disabled",DISABLED)])

        skin("TButton","white",STAGE,INK,LINE)
        skin("Tool.TButton","white",STAGE,INK,padding=(10,10))
        style.configure("Tool.TButton", font=app.font(17, True), anchor="w")
        skin("Primary.TButton",ACCENT,ACCENT_DARK,"white",padding=(23,11))
        style.configure("Primary.TButton",font=app.font(14,True))
        skin("Secondary.TButton",SOFT,"#cde6df",ACCENT,padding=(12,8))
        skin("Quiet.TButton","white",STAGE,MUTED,padding=(9,8))
        skin("Ghost.TButton",BG,NAV,MUTED,padding=(9,8))
        skin("Footer.TButton",BG,NAV,INK,LINE,padding=(12,8))
        style.configure("Footer.TButton",background=BG)
        style.configure("Ghost.TButton",background=BG)
        style.configure("Primary.TButton",background=BG)
        skin("Small.TButton","white",SOFT,ACCENT,LINE,padding=(9,5))
        skin("Mode.TButton",NAV,STAGE,MUTED,padding=(4,9),disabled=NAV)
        skin("Selected.Mode.TButton","white","white",ACCENT,"#a9cfc3",padding=(4,9))
        style.configure("Selected.Mode.TButton",font=app.font(13,True))
        style.configure("Mode.TButton",background=NAV)
        style.configure("Selected.Mode.TButton",background=NAV)

        # Input fields keep native editing and dropdown behavior, with softer borders.
        style.configure("TEntry",fieldbackground=FIELD,foreground=INK,padding=(p(10),p(7)),
                        bordercolor=LINE,lightcolor=LINE,darkcolor=LINE,insertcolor=ACCENT)
        focus = [("focus",ACCENT)]
        style.map("TEntry",bordercolor=focus,lightcolor=focus,darkcolor=focus,
                  fieldbackground=[("disabled",DISABLED_BG),("readonly",FIELD)])
        style.configure("TCombobox",fieldbackground=FIELD,foreground=INK,padding=(p(9),p(7)),
                        bordercolor=LINE,lightcolor=LINE,darkcolor=LINE,background=FIELD,arrowsize=p(12))
        style.map("TCombobox",fieldbackground=[("disabled",DISABLED_BG),("readonly",FIELD)],
                  foreground=[("disabled",DISABLED),("readonly",INK)],
                  bordercolor=focus,lightcolor=focus,darkcolor=focus)
        self.root.option_add("*TCombobox*Listbox.font",app.font(13))
        self.root.option_add("*TCombobox*Listbox.selectBackground",SOFT)
        self.root.option_add("*TCombobox*Listbox.selectForeground",ACCENT)
        style.configure("Treeview",background="white",fieldbackground="white",font=app.font(13),
                        rowheight=p(36),borderwidth=0,foreground=INK)
        style.layout("Treeview",[("Treeview.treearea",{"sticky":"nsew"})])
        style.configure("Treeview.Heading",background=STAGE,foreground=INK,
                        font=app.font(12,True),padding=(p(10),p(7)),borderwidth=0,relief="flat")
        style.layout("Treeview.Heading",[("Treeheading.padding",{"sticky":"nsew","children":[
            ("Treeheading.text",{"sticky":"we"})]})])
        style.map("Treeview",background=[("selected",SOFT)],foreground=[("selected",ACCENT)])
        style.configure("Vertical.TScrollbar",arrowsize=p(10),width=p(10),borderwidth=0,
                        background=LINE,troughcolor="white",lightcolor="white",darkcolor="white")
        style.configure("Horizontal.TProgressbar",background=ACCENT,troughcolor=NAV,
                        borderwidth=0,thickness=p(4),lightcolor=ACCENT,darkcolor=ACCENT)
        style.configure("Horizontal.TScale",background="white",troughcolor=NAV,
                        sliderlength=p(14),sliderrelief="flat",borderwidth=0)
