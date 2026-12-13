"""Dark theme for ttk."""
from __future__ import annotations

# One Elite-style palette for every VoxPilot page: HUD orange on near-black (matches the crew board).
C = {
    "bg": "#030201", "panel": "#0c0704", "panel2": "#160d06", "border": "#3a1d06",
    "field": "#080503", "field_focus": "#120a05", "text": "#f3e6d8", "dim": "#a3804f",
    "accent": "#ff7100", "accent_hi": "#ff9a3c", "ink": "#050200", "good": "#7fd37a", "warn": "#ffc24d",
    "error": "#ff5a4a", "wake": "#59b8ff", "select": "#5a2c08",
}
BODY = ["Bahnschrift", "Segoe UI"]
HEAD = ["Bahnschrift SemiBold SemiConden", "Bahnschrift SemiBold", "Bahnschrift", "Segoe UI Semibold"]
_fam = {"body": "Segoe UI", "head": "Segoe UI Semibold"}
FONT = ("Segoe UI", 10)


def UF(size: int = 10, bold: bool = False) -> tuple:
    """The UI font, the same on every page (Bahnschrift on Windows 10/11, Segoe UI otherwise)."""
    return (_fam["head"] if bold else _fam["body"], size)


def _pick_fonts(root):
    try:
        from tkinter import font as tkfont
        fams = set(tkfont.families(root))
    except Exception:
        return
    _fam["body"] = next((f for f in BODY if f in fams), "Segoe UI")
    _fam["head"] = next((f for f in HEAD if f in fams), _fam["body"])


def apply(root):
    from tkinter import ttk
    from . import shipcolours
    shipcolours.install_style_log()          # every style colour is logged, to follow your ship's HUD colour
    shipcolours.register_palettes()
    _pick_fonts(root)
    try:
        root.configure(bg=C["bg"])
    except Exception:
        pass
    root.option_add("*Font", UF(10))
    root.option_add("*TCombobox*Listbox.background", C["field"])
    root.option_add("*TCombobox*Listbox.foreground", C["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", C["select"])
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=C["bg"], foreground=C["text"], fieldbackground=C["field"],
                bordercolor=C["border"], lightcolor=C["panel"], darkcolor=C["panel"],
                troughcolor=C["field"], focuscolor=C["accent"], selectbackground=C["select"],
                selectforeground=C["text"], insertcolor=C["text"], font=UF(10))
    s.configure("TFrame", background=C["bg"])
    s.configure("Panel.TFrame", background=C["panel"])
    s.configure("Card.TFrame", background=C["panel2"])
    s.configure("TLabel", background=C["bg"], foreground=C["text"])
    s.configure("Panel.TLabel", background=C["panel"])
    s.configure("Card.TLabel", background=C["panel2"])
    s.configure("CardDim.TLabel", background=C["panel2"], foreground=C["dim"])
    s.configure("Dim.TLabel", foreground=C["dim"])
    s.configure("PanelDim.TLabel", background=C["panel"], foreground=C["dim"])
    s.configure("Title.TLabel", font=UF(16, True), foreground=C["accent"], background=C["panel"])
    s.configure("PageTitle.TLabel", font=UF(18, True), foreground=C["accent"], background=C["bg"])
    s.configure("H2.TLabel", font=UF(12, True), foreground=C["accent"])
    s.configure("H3.TLabel", font=UF(10, True))
    s.configure("PanelH3.TLabel", font=UF(10, True), background=C["panel"])
    s.configure("CardH3.TLabel", font=UF(11, True), background=C["panel2"])
    s.configure("Warn.TLabel", foreground=C["warn"])
    s.configure("Error.TLabel", foreground=C["error"])
    s.configure("Good.TLabel", foreground=C["good"])

    s.configure("TButton", background=C["panel2"], foreground=C["accent"], borderwidth=0,
                padding=(12, 6), relief="flat", font=UF(10, True))
    s.map("TButton", background=[("active", C["border"]), ("disabled", C["panel"])],
          foreground=[("disabled", C["dim"])])
    s.configure("Accent.TButton", background=C["accent"], foreground=C["ink"],
                font=UF(10, True))
    s.map("Accent.TButton", background=[("active", C["accent_hi"])])
    s.configure("Big.TButton", background=C["accent"], foreground=C["ink"],
                font=UF(11, True), padding=(18, 8))
    s.map("Big.TButton", background=[("active", C["accent_hi"])])
    s.configure("Stop.TButton", background=C["error"], foreground="#1a0606",
                font=UF(11, True), padding=(18, 8))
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
    s.configure("Card.TRadiobutton", background=C["panel2"], font=UF(11, True))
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
                borderwidth=0, font=UF(10, True))
    s.map("TNotebook.Tab", background=[("selected", C["accent"]), ("active", C["border"])],
          foreground=[("selected", C["ink"]), ("active", C["accent_hi"])])

    s.configure("Treeview", background=C["panel"], fieldbackground=C["panel"], foreground=C["text"],
                rowheight=28, borderwidth=0)
    s.map("Treeview", background=[("selected", C["accent"])], foreground=[("selected", C["ink"])])
    s.configure("Treeview.Heading", background=C["panel2"], foreground=C["dim"], relief="flat",
                font=UF(9, True), padding=(6, 4))
    s.map("Treeview.Heading", background=[("active", C["border"])])
    s.configure("Horizontal.TScale", background=C["bg"], troughcolor=C["field"])
    s.configure("TPanedwindow", background=C["bg"])
    s.configure("Vertical.TScrollbar", background=C["panel2"], troughcolor=C["bg"], arrowcolor=C["dim"],
                borderwidth=0)
    s.configure("TLabelframe", background=C["bg"], bordercolor=C["border"])
    s.configure("TLabelframe.Label", background=C["bg"], foreground=C["dim"])
    return s
