"""Open popup windows over the window that opened them (so on the same monitor), in front."""
from __future__ import annotations

import tkinter as tk


def owner_of(widget):
    try:
        return widget.winfo_toplevel()
    except (tk.TclError, AttributeError):
        return None


def centre_over(win, owner, width: int | None = None, height: int | None = None, upper: bool = False) -> str:
    """Position win centered over owner (its window). Works on any monitor, including ones left of or above the
    main one (negative coordinates). Returns the geometry string it set."""
    try:
        win.update_idletasks()
        w = width or max(win.winfo_width(), win.winfo_reqwidth())
        h = height or max(win.winfo_height(), win.winfo_reqheight())
        if owner is not None and owner.winfo_viewable():
            ox, oy = owner.winfo_rootx(), owner.winfo_rooty()
            ow, oh = owner.winfo_width(), owner.winfo_height()
        else:                                          # nothing to sit over: the middle of the main screen
            ox, oy, ow, oh = 0, 0, win.winfo_screenwidth(), win.winfo_screenheight()
        x = ox + (ow - w) // 2
        y = oy + ((oh - h) // 3 if upper else (oh - h) // 2)
        y = max(oy, y)                                 # never above the owner's top edge (title bar stays reachable)
        geo = (f"{w}x{h}" if width or height else "") + f"+{x}+{y}"
        win.geometry(geo)
        return geo
    except (tk.TclError, TypeError, ValueError):     # never let placing a window break opening it
        return ""


def popup(win, parent, width: int | None = None, height: int | None = None, upper: bool = False):
    """Make win a popup of parent's window: on top of it, centered over it, focused."""
    owner = owner_of(parent)
    try:
        if owner is not None and owner is not win:
            win.transient(owner)
    except tk.TclError:
        pass
    centre_over(win, owner, width, height, upper)
    try:
        keep_on_top = bool(owner is not None and owner.attributes("-topmost"))
    except tk.TclError:
        keep_on_top = False
    if keep_on_top:                                    # the pop-out crew board / mini listener stay on top
        try:
            win.attributes("-topmost", True)
        except tk.TclError:
            pass
    try:
        win.lift()
        win.after_idle(win.focus_force)
    except tk.TclError:
        pass
    return win
