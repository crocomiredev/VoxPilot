"""Settings > Navigation bar: choose which pages get a tab in the bar across the top, and their order."""
import tkinter as tk
from tkinter import ttk

from .crewboard import ED


class NavEditor(ttk.Frame):
    """Two lists: the tabs in the bar (in order) and the other pages. Changes show in the bar straight away."""

    def __init__(self, master, shell):
        super().__init__(master, style="Panel.TFrame", padding=16)
        from . import hub
        self.shell, self.hub = shell, hub
        ttk.Label(self, text="Navigation bar", style="PanelH3.TLabel").pack(anchor="w")
        ttk.Label(self, text=f"Pick which pages get a tab in the bar across the top, and their order (up to "
                             f"{hub.MAX_NAV}; Ctrl+1 to Ctrl+{hub.MAX_NAV} open them in this order). SETTINGS "
                             "always stays, so you can change it back. Every page is still on Home. In a narrow "
                             "window the bar shortens names, then leaves out tabs from the end.",
                  style="PanelDim.TLabel", wraplength=640, justify="left").pack(anchor="w", pady=(2, 10))
        body = ttk.Frame(self, style="Panel.TFrame")
        body.pack(fill="both", expand=True)
        self.inbar = self._list(body, "IN THE BAR")
        mid = ttk.Frame(body, style="Panel.TFrame")
        mid.pack(side="left", fill="y", padx=10, pady=(22, 0))
        for text, cmd in (("▲  Up", lambda: self.move(-1)), ("▼  Down", lambda: self.move(1)),
                          ("◀  Add", self.add), ("Remove  ▶", self.remove), ("Default", self.reset)):
            ttk.Button(mid, text=text, command=cmd, width=11).pack(pady=3)
        self.others = self._list(body, "OTHER PAGES")
        self.others.bind("<Double-Button-1>", lambda e: self.add())
        self.inbar.bind("<Double-Button-1>", lambda e: self.remove())
        self.msg = ttk.Label(self, text="", style="PanelDim.TLabel")
        self.msg.pack(anchor="w", pady=(8, 0))
        self.fill()

    def _list(self, parent, title):
        col = ttk.Frame(parent, style="Panel.TFrame")
        col.pack(side="left", fill="y")
        ttk.Label(col, text=title, style="PanelDim.TLabel").pack(anchor="w")
        lb = tk.Listbox(col, height=17, width=24, activestyle="none", exportselection=False, bg=ED["panel"],
                        fg=ED["orange"], selectbackground=ED["orange"], selectforeground=ED["ink"],
                        highlightthickness=1, highlightbackground=ED["faint"], borderwidth=0, font=("Segoe UI", 11))
        lb.pack(fill="y", expand=True)
        return lb

    def names(self) -> list[str]:
        return [n for n, _l in self.shell.nav_tabs()]

    def fill(self, select: str | None = None):
        labels = dict(self.hub.PAGES)
        tabs = self.names()
        self.inbar.delete(0, "end")
        for n in tabs:
            self.inbar.insert("end", labels[n] + ("   (always)" if n == "settings" else ""))
        self.others.delete(0, "end")
        self._others = [n for n, _l in self.hub.PAGES if n not in tabs]
        for n in self._others:
            self.others.insert("end", labels[n])
        if select in tabs:
            self.inbar.selection_set(tabs.index(select))
        elif select in self._others:
            self.others.selection_set(self._others.index(select))
        self.msg.configure(text=f"{len(tabs)} of {self.hub.MAX_NAV} tabs.")

    def _save(self, names, select=None):
        self.shell.set_nav_tabs(names)
        self.fill(select)

    def _picked(self, lb):
        sel = lb.curselection()
        return sel[0] if sel else None

    def move(self, step):
        i = self._picked(self.inbar)
        tabs = self.names()
        if i is None or not 0 <= i + step < len(tabs):
            return
        tabs[i], tabs[i + step] = tabs[i + step], tabs[i]
        self._save(tabs, tabs[i + step])

    def add(self):
        i = self._picked(self.others)
        tabs = self.names()
        if i is None:
            return
        if len(tabs) >= self.hub.MAX_NAV:
            self.msg.configure(text=f"The bar holds {self.hub.MAX_NAV} tabs. Remove one first.")
            return
        name = self._others[i]
        at = self._picked(self.inbar)
        tabs.insert(at + 1 if at is not None else len(tabs) - (1 if tabs[-1] == "settings" else 0), name)
        self._save(tabs, name)

    def remove(self):
        i = self._picked(self.inbar)
        tabs = self.names()
        if i is None or tabs[i] == "settings":
            return
        name = tabs.pop(i)
        self._save(tabs, name)

    def reset(self):
        self._save(list(self.hub.DEFAULT_NAV))
