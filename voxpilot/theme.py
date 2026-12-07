"""Dark theme for ttk."""
from __future__ import annotations

C = {
    "bg": "#12151b", "panel": "#1a1e26", "panel2": "#222733", "border": "#2e3442",
    "field": "#0f1217", "field_focus": "#171b22", "text": "#e7eaf0", "dim": "#8b94a7",
    "accent": "#ff8a1f", "accent_hi": "#ffa24d", "good": "#4cd38a", "warn": "#f2c14e",
    "error": "#ff6464", "wake": "#5aa9ff", "select": "#33405a",
}
FONT = ("Segoe UI", 10)


def apply(root):
    from tkinter import ttk
    root.configure(bg=C["bg"])
    root.option_add("*Font", FONT)
    root.option_add("*TCombobox*Listbox.background", C["field"])
    root.option_add("*TCombobox*Listbox.foreground", C["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", C["select"])
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=C["bg"], foreground=C["text"], fieldbackground=C["field"],
                bordercolor=C["border"], lightcolor=C["panel"], darkcolor=C["panel"],
                troughcolor=C["field"], focuscolor=C["accent"], selectbackground=C["select"],
                selectforeground=C["text"], insertcolor=C["text"], font=FONT)
    s.configure("TFrame", background=C["bg"])
    s.configure("Panel.TFrame", background=C["panel"])
    s.configure("Card.TFrame", background=C["panel2"])
    s.configure("TLabel", background=C["bg"], foreground=C["text"])
    s.configure("Panel.TLabel", background=C["panel"])
    s.configure("Card.TLabel", background=C["panel2"])
    s.configure("CardDim.TLabel", background=C["panel2"], foreground=C["dim"])
    s.configure("Dim.TLabel", foreground=C["dim"])
    s.configure("PanelDim.TLabel", background=C["panel"], foreground=C["dim"])
    s.configure("Title.TLabel", font=("Segoe UI Semibold", 16), foreground=C["accent"], background=C["panel"])
    s.configure("H2.TLabel", font=("Segoe UI Semibold", 12))
    s.configure("H3.TLabel", font=("Segoe UI Semibold", 10))
    s.configure("PanelH3.TLabel", font=("Segoe UI Semibold", 10), background=C["panel"])
    s.configure("CardH3.TLabel", font=("Segoe UI Semibold", 11), background=C["panel2"])
    s.configure("Warn.TLabel", foreground=C["warn"])
    s.configure("Error.TLabel", foreground=C["error"])
    s.configure("Good.TLabel", foreground=C["good"])

    s.configure("TButton", background=C["panel2"], foreground=C["text"], borderwidth=1,
                padding=(12, 6), relief="flat")
    s.map("TButton", background=[("active", C["border"]), ("disabled", C["panel"])],
          foreground=[("disabled", C["dim"])])
    s.configure("Accent.TButton", background=C["accent"], foreground="#1a1006",
                font=("Segoe UI Semibold", 10))
    s.map("Accent.TButton", background=[("active", C["accent_hi"])])
    s.configure("Big.TButton", background=C["accent"], foreground="#1a1006",
                font=("Segoe UI Semibold", 11), padding=(18, 8))
    s.map("Big.TButton", background=[("active", C["accent_hi"])])
    s.configure("Stop.TButton", background=C["error"], foreground="#1a0606",
                font=("Segoe UI Semibold", 11), padding=(18, 8))
    s.map("Stop.TButton", background=[("active", "#ff8585")])
    s.configure("Small.TButton", padding=(8, 3))
    s.configure("Ghost.TButton", background=C["panel"], padding=(8, 4))

    for w in ("TCheckbutton", "TRadiobutton"):
        s.configure(w, background=C["bg"], foreground=C["text"], indicatorbackground=C["field"],
                    indicatorforeground=C["accent"])
        s.map(w, background=[("active", C["bg"])], indicatorbackground=[("selected", C["accent"])])
    s.configure("Panel.TCheckbutton", background=C["panel"])
    s.map("Panel.TCheckbutton", background=[("active", C["panel"])])
    s.configure("Panel.TRadiobutton", background=C["panel"])
    s.map("Panel.TRadiobutton", background=[("active", C["panel"])])
    s.configure("Card.TCheckbutton", background=C["panel2"])
    s.map("Card.TCheckbutton", background=[("active", C["panel2"])])
    s.configure("Card.TRadiobutton", background=C["panel2"], font=("Segoe UI Semibold", 11))
    s.map("Card.TRadiobutton", background=[("active", C["panel2"])])

    s.configure("TEntry", fieldbackground=C["field"], foreground=C["text"], padding=5)
    s.configure("TSpinbox", fieldbackground=C["field"], foreground=C["text"], arrowcolor=C["text"],
                background=C["panel2"], padding=4)
    s.configure("TCombobox", fieldbackground=C["field"], foreground=C["text"], arrowcolor=C["text"],
                background=C["panel2"], padding=4)
    s.map("TCombobox", fieldbackground=[("readonly", C["field"])], foreground=[("readonly", C["text"])],
          selectbackground=[("readonly", C["field"])])

    s.configure("TNotebook", background=C["bg"], borderwidth=0, tabmargins=(12, 8, 12, 0))
    s.configure("TNotebook.Tab", background=C["bg"], foreground=C["dim"], padding=(16, 8),
                borderwidth=0, font=("Segoe UI Semibold", 10))
    s.map("TNotebook.Tab", background=[("selected", C["panel"])], foreground=[("selected", C["text"])])

    s.configure("Treeview", background=C["panel"], fieldbackground=C["panel"], foreground=C["text"],
                rowheight=28, borderwidth=0)
    s.map("Treeview", background=[("selected", C["select"])])
    s.configure("Treeview.Heading", background=C["panel2"], foreground=C["dim"], relief="flat",
                font=("Segoe UI Semibold", 9), padding=(6, 4))
    s.map("Treeview.Heading", background=[("active", C["border"])])
    s.configure("Horizontal.TScale", background=C["bg"], troughcolor=C["field"])
    s.configure("TPanedwindow", background=C["bg"])
    s.configure("Vertical.TScrollbar", background=C["panel2"], troughcolor=C["bg"], arrowcolor=C["dim"],
                borderwidth=0)
    s.configure("TLabelframe", background=C["bg"], bordercolor=C["border"])
    s.configure("TLabelframe.Label", background=C["bg"], foreground=C["dim"])
    return s
