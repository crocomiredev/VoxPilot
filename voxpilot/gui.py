"""VoxPilot main window."""
from __future__ import annotations

import copy
import os
from pathlib import Path
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import actions, binds_import, keys
from .controller import Controller
from .dialogs import (AppActionDialog, JoyActionDialog, KeyActionDialog, PttDialog, SayDialog, SoundDialog, TextPrompt, WaitDialog)
from .engine import list_microphones
from .matcher import expand, normalize
from .profiles import PROFILE_DIR, find_model, new_command, new_id
from .replies import ROLE_LINE_KINDS, new_role, parse_lines
from .theme import C, apply, UF
from .voicegen import MODELS, ElevenLabs, ElevenLabsError, protect, unprotect
from .profiles import SETUP

PRIVACY_NOTE = ("🔒 Your voice never leaves this PC and is never recorded or saved. The speech engine "
                "only knows your command phrases, so anything else you say is ignored, not written down. "
                "This activity log is kept in memory and cleared when you close the app.")


class App:
    def __init__(self, root, ctl: Controller, shell=None):
        """root: the Tk root (standalone, --classic) or the page frame when VoxPilot's main window (shell) owns it."""
        self.root = root
        self.ctl = ctl
        self.shell = shell                # main window with the navigation bar (None = classic window)
        self.board_view = None            # crew board page (set by the shell)
        self.cur: dict | None = None      # command being edited
        self._loading = False
        self._save_job = None
        self._rebuild_job = None
        self._partial_clear = None
        if shell is None:
            root.title("VoxPilot · Voice commands")
            root.geometry("1220x800")
            root.minsize(1000, 660)
            apply(root)

        self._header()
        if shell is not None:
            # main window: this page is just your commands; every setting lives on the Settings page (Home tile)
            self.tab_cmds = ttk.Frame(root, style="Panel.TFrame")
            self.tab_cmds.pack(fill="both", expand=True, padx=12)
            self.settings_page = ttk.Frame(shell.body, style="Panel.TFrame")
            self._settings_title(self.settings_page)
            self.nb = ttk.Notebook(self.settings_page)
            self.nb.pack(fill="both", expand=True, padx=12, pady=(8, 0))
            self.tab_setup = ttk.Frame(self.nb, style="Panel.TFrame")
            self.tab_listen = ttk.Frame(self.nb, style="Panel.TFrame")
            self.tab_voices = ttk.Frame(self.nb, style="Panel.TFrame")
            self.nb.add(self.tab_setup, text="  General  ")
            self.nb.add(self.tab_listen, text="  Activation words & listening  ")
            self.nb.add(self.tab_voices, text="  Voices & replies  ")
            self.tab_keys = ttk.Frame(self.nb, style="Panel.TFrame")
            self.nb.add(self.tab_keys, text="  Hotkeys  ")
            self.tab_eddn = ttk.Frame(self.nb, style="Panel.TFrame")
            self.nb.add(self.tab_eddn, text="  Community data  ")
            self.tab_overlay = ttk.Frame(self.nb, style="Panel.TFrame")
            self.nb.add(self.tab_overlay, text="  In-game overlay  ")
            self.tab_ovinfo = ttk.Frame(self.nb, style="Panel.TFrame")
            self.nb.add(self.tab_ovinfo, text="  Overlay info  ")
            from .navedit import NavEditor
            self.tab_nav = NavEditor(self.nb, shell)
            self.nb.add(self.tab_nav, text="  Navigation bar  ")
        else:
            self.nb = ttk.Notebook(root)
            self.nb.pack(fill="both", expand=True, padx=12)
            self.tab_cmds = ttk.Frame(self.nb, style="Panel.TFrame")
            self.tab_listen = ttk.Frame(self.nb, style="Panel.TFrame")
            self.tab_voices = ttk.Frame(self.nb, style="Panel.TFrame")
            self.tab_setup = ttk.Frame(self.nb, style="Panel.TFrame")
            self.nb.add(self.tab_cmds, text="  Commands  ")
            self.nb.add(self.tab_listen, text="  Activation words & listening  ")
            self.nb.add(self.tab_voices, text="  Voices & replies  ")
            self.nb.add(self.tab_setup, text="  Settings  ")
            self.tab_keys = ttk.Frame(self.nb, style="Panel.TFrame")
            self.nb.add(self.tab_keys, text="  Hotkeys  ")
            self.tab_eddn = ttk.Frame(self.nb, style="Panel.TFrame")
            self.nb.add(self.tab_eddn, text="  Community data  ")
            self.tab_overlay = ttk.Frame(self.nb, style="Panel.TFrame")
            self.nb.add(self.tab_overlay, text="  In-game overlay  ")
            self.tab_ovinfo = ttk.Frame(self.nb, style="Panel.TFrame")
            self.nb.add(self.tab_ovinfo, text="  Overlay info  ")
        self.el_voices: list[dict] = []
        self.board = None
        self._commands_tab()
        self._listen_tab()
        self._voices_tab()
        from .voicelinesedit import VoiceLinesEditor
        self.tab_lines = VoiceLinesEditor(self.nb, self)       # every spoken line, in one place
        self.nb.insert(self.tab_keys, self.tab_lines, text="  Voice lines  ")
        self.nb.bind("<<NotebookTabChanged>>", self._on_settings_tab, add="+")
        if shell is not None:
            self.settings_page.on_show = self._on_settings_tab   # the shell calls it when Settings opens
        self._setup_tab()
        self._hotkeys_tab()
        self._eddn_tab()
        self._overlay_tab()
        self._overlay_info_tab()
        self._log_panel()

        self.load_profile_into_ui()
        for line in self.ctl.log_lines:
            self._append_log(line)
        if shell is None:
            root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.bind_all("<Control-s>", lambda e: self.save_now())
        self._ready = True
        if self.ctl.settings.get("crew_open"):
            self.root.after(300, self.toggle_board)
        if self.ctl.settings.get("elevenlabs_key"):
            self.connect_elevenlabs()  # loads your voice list in the background
        if self.ctl.settings.get("check_updates", True):
            self.root.after(1500, lambda: self.check_updates(manual=False))
        self.tick()
        if self.ctl.settings.get("engine", "smart") in ("vosk", "smart") and not find_model(self.ctl.settings):
            self.ctl.log(f"Speech model not found. Run {SETUP} once to download it (free, about 40 MB).", "warn")
        elif self.ctl.settings.get("start_listening_on_launch"):
            self.toggle_listening()

    # =====================================================================
    # Header
    # =====================================================================
    def _header(self):
        h = ttk.Frame(self.root, style="Panel.TFrame", padding=(16, 10))
        h.pack(fill="x")
        if self.shell is None:
            ttk.Label(h, text="◢ VoxPilot", style="Title.TLabel").pack(side="left")
        ttk.Label(h, text="Profile", style="PanelDim.TLabel").pack(side="left", padx=(28 if self.shell is None else 0, 6))
        self.profile_var = tk.StringVar()
        self.profile_box = ttk.Combobox(h, textvariable=self.profile_var, state="readonly", width=26)
        self.profile_box.pack(side="left")
        self.profile_box.bind("<<ComboboxSelected>>", self.on_profile_pick)
        mb = ttk.Button(h, text="Profile ▾", style="Ghost.TButton", command=self.profile_menu)
        mb.pack(side="left", padx=6)
        self._profile_btn = mb
        ttk.Button(h, text="⇩ Import Elite keybinds", style="Ghost.TButton",
                   command=self.import_binds).pack(side="left", padx=(2, 0))
        if self.shell is not None:
            from .helpwin import help_button
            help_button(h, "voice").pack(side="left", padx=(10, 0))
        self.board_btn = ttk.Button(h, text="▣ Pop out crew board" if self.shell else "▣ Crew board",
                                    style="Ghost.TButton", command=self.toggle_board)
        self.board_btn.pack(side="left", padx=(8, 0))

        self.listen_btn = ttk.Button(h, text="▶  Start listening", style="Big.TButton",
                                     command=self.toggle_listening)
        self.listen_btn.pack(side="right")
        self.test_var = tk.BooleanVar(value=self.ctl.test_mode)
        ttk.Checkbutton(h, text="🧪 Test mode (no key presses)", variable=self.test_var, style="Panel.TCheckbutton",
                        command=lambda: self.ctl.set_test_mode(self.test_var.get())).pack(side="right", padx=(0, 12))
        self.pill = tk.Label(h, text="OFF", bg=C["panel2"], fg=C["dim"], padx=14, pady=6,
                             font=UF(10, True))
        self.pill.pack(side="right", padx=12)
        meter_wrap = ttk.Frame(h, style="Panel.TFrame")
        meter_wrap.pack(side="right")
        ttk.Label(meter_wrap, text="MIC", style="PanelDim.TLabel").pack(side="left", padx=(0, 6))
        self.meter = tk.Canvas(meter_wrap, width=120, height=10, bg=C["field"], highlightthickness=0)
        self.meter.pack(side="left")
        self.meter_bar = self.meter.create_rectangle(0, 0, 0, 10, fill=C["good"], width=0)
        self.heard_var = tk.StringVar()
        ttk.Label(h, textvariable=self.heard_var, style="PanelDim.TLabel").pack(side="right", padx=12)

    def profile_menu(self):
        m = tk.Menu(self.root, tearoff=0, bg=C["panel2"], fg=C["text"], activebackground=C["select"],
                    activeforeground=C["text"], bd=0)
        m.add_command(label="New profile…", command=self.new_profile)
        m.add_command(label="Duplicate profile", command=self.dup_profile)
        m.add_command(label="Rename profile…", command=self.rename_profile)
        m.add_separator()
        m.add_command(label="Import Elite keybinds…", command=self.import_binds)
        m.add_command(label="Open profiles folder", command=self.open_profiles_folder)
        m.add_separator()
        m.add_command(label="Delete profile…", command=self.delete_profile)
        b = self._profile_btn
        m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    # =====================================================================
    # Commands tab
    # =====================================================================
    def _commands_tab(self):
        pw = ttk.PanedWindow(self.tab_cmds, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=12, pady=12)

        # --- left: list
        left = ttk.Frame(pw, style="Panel.TFrame")
        pw.add(left, weight=3)
        top = ttk.Frame(left, style="Panel.TFrame")
        top.pack(fill="x", pady=(0, 8))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh_tree())
        se = ttk.Entry(top, textvariable=self.search_var)
        se.pack(side="left", fill="x", expand=True)
        ttk.Label(top, text="🔍", style="Panel.TLabel").pack(side="left", padx=(6, 0))
        self.filter_word = tk.StringVar(value="All activation words")
        self.filter_box = ttk.Combobox(top, textvariable=self.filter_word, state="readonly", width=20)
        self.filter_box.pack(side="left", padx=(8, 0))
        self.filter_box.bind("<<ComboboxSelected>>", lambda e: self.refresh_tree())

        tf = ttk.Frame(left, style="Panel.TFrame")
        tf.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tf, columns=("word", "actions"), show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="SAY")
        self.tree.heading("word", text="ACTIVATION")
        self.tree.heading("actions", text="DOES")
        self.tree.column("#0", width=260, stretch=True)
        self.tree.column("word", width=120, stretch=False)
        self.tree.column("actions", width=230, stretch=True)
        self.tree.tag_configure("cat", foreground=C["accent"], font=UF(10, True))
        self.tree.tag_configure("off", foreground=C["dim"])
        self.tree.tag_configure("warn", foreground=C["warn"])
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.on_tree_select)
        self.tree.bind("<Delete>", lambda e: self.delete_command())

        bb = ttk.Frame(left, style="Panel.TFrame")
        bb.pack(fill="x", pady=(8, 0))
        ttk.Button(bb, text="＋ New command", style="Accent.TButton", command=self.add_command).pack(side="left")
        ttk.Button(bb, text="Duplicate", command=self.dup_command).pack(side="left", padx=6)
        ttk.Button(bb, text="Delete", command=self.delete_command).pack(side="left")
        self.count_var = tk.StringVar()
        ttk.Label(bb, textvariable=self.count_var, style="PanelDim.TLabel").pack(side="right")

        # --- right: editor
        right = ttk.Frame(pw, style="Card.TFrame", padding=16)
        pw.add(right, weight=4)
        self.editor = right
        self.empty_lbl = ttk.Label(right, text="Select a command on the left, or click ＋ New command.",
                                   style="CardDim.TLabel")
        self.ed = ttk.Frame(right, style="Card.TFrame")

        ttk.Label(self.ed, text="When I say…", style="CardH3.TLabel").pack(anchor="w")
        ttk.Label(self.ed, text="One phrase per line. [deploy|lower] = either word.  [please|] = optional word.",
                  style="CardDim.TLabel").pack(anchor="w", pady=(0, 4))
        self.phr = tk.Text(self.ed, height=4, bg=C["field"], fg=C["text"], insertbackground=C["text"],
                           relief="flat", wrap="word", font=UF(11), padx=8, pady=6,
                           highlightthickness=1, highlightbackground=C["border"], highlightcolor=C["accent"])
        self.phr.pack(fill="x")
        self.phr.bind("<KeyRelease>", lambda e: self._debounce_phrases())
        self.phr_info = ttk.Label(self.ed, text="", style="CardDim.TLabel", wraplength=520, justify="left")
        self.phr_info.pack(anchor="w", pady=(4, 0))

        ttk.Label(self.ed, text="Only after this activation word", style="CardH3.TLabel").pack(anchor="w", pady=(14, 2))
        self.act_frame = ttk.Frame(self.ed, style="Card.TFrame")
        self.act_frame.pack(fill="x")
        self.act_hint = ttk.Label(self.ed, text="", style="CardDim.TLabel")
        self.act_hint.pack(anchor="w")
        self.no_act_var = tk.BooleanVar()
        ttk.Checkbutton(self.ed, text="Works without an activation word (always responds; use sparingly)",
                        style="Card.TCheckbutton", variable=self.no_act_var,
                        command=self.on_meta_change).pack(anchor="w", pady=(4, 0))

        row = ttk.Frame(self.ed, style="Card.TFrame")
        row.pack(fill="x", pady=(12, 0))
        ttk.Label(row, text="Category", style="Card.TLabel").pack(side="left")
        self.cat_var = tk.StringVar()
        self.cat_box = ttk.Combobox(row, textvariable=self.cat_var, width=18)
        self.cat_box.pack(side="left", padx=8)
        self.cat_box.bind("<<ComboboxSelected>>", lambda e: self.on_meta_change())
        self.cat_box.bind("<FocusOut>", lambda e: self.on_meta_change())
        self.cat_box.bind("<Return>", lambda e: self.on_meta_change())
        self.enabled_var = tk.BooleanVar()
        ttk.Checkbutton(row, text="Enabled", style="Card.TCheckbutton", variable=self.enabled_var,
                        command=self.on_meta_change).pack(side="left", padx=12)

        ttk.Label(self.ed, text="…do this", style="CardH3.TLabel").pack(anchor="w", pady=(16, 4))
        af = ttk.Frame(self.ed, style="Card.TFrame")
        af.pack(fill="both", expand=True)
        self.act_list = tk.Listbox(af, height=5, bg=C["field"], fg=C["text"], selectbackground=C["select"],
                                   selectforeground=C["text"], relief="flat", highlightthickness=1,
                                   highlightbackground=C["border"], activestyle="none",
                                   font=UF(11))
        self.act_list.pack(side="left", fill="both", expand=True)
        self.act_list.bind("<Double-Button-1>", lambda e: self.edit_action())
        self.act_list.bind("<Delete>", lambda e: self.remove_action())
        side = ttk.Frame(af, style="Card.TFrame")
        side.pack(side="left", fill="y", padx=(8, 0))
        for txt, cmd in (("↑", lambda: self.move_action(-1)), ("↓", lambda: self.move_action(1)),
                         ("Edit", self.edit_action), ("Remove", self.remove_action)):
            ttk.Button(side, text=txt, style="Small.TButton", command=cmd).pack(fill="x", pady=2)

        add = ttk.Frame(self.ed, style="Card.TFrame")
        add.pack(fill="x", pady=(8, 0))
        ttk.Label(add, text="Add:", style="CardDim.TLabel").pack(side="left")
        for txt, kind in (("⌨ Key press", "key"), ("🕹 Joystick", "joy"), ("⏱ Wait", "wait"), ("🗣 Spoken reply", "say"),
                          ("♪ Sound", "sound"), ("◢ VoxPilot", "app")):
            ttk.Button(add, text=txt, style="Small.TButton",
                       command=lambda k=kind: self.add_action(k)).pack(side="left", padx=4)

        rp = ttk.Frame(self.ed, style="Card.TFrame")
        rp.pack(fill="x", pady=(14, 0))
        ttk.Label(rp, text="…and reply", style="CardH3.TLabel").pack(side="left")
        self.reply_mode = tk.StringVar()
        self.reply_box = ttk.Combobox(rp, textvariable=self.reply_mode, state="readonly", width=24,
                                      values=["Random acknowledgment", "Custom lines", "Silent"])
        self.reply_box.pack(side="left", padx=8)
        self.reply_box.bind("<<ComboboxSelected>>", lambda e: self.on_reply_change())
        self.reply_who = ttk.Label(rp, text="", style="CardDim.TLabel")
        self.reply_who.pack(side="left")
        ttk.Button(rp, text="▶ Hear it", style="Small.TButton", command=self.hear_reply).pack(side="right")
        self.reply_txt = tk.Text(self.ed, height=3, bg=C["field"], fg=C["text"], insertbackground=C["text"],
                                 relief="flat", wrap="word", font=UF(10), padx=8, pady=4,
                                 highlightthickness=1, highlightbackground=C["border"], highlightcolor=C["accent"])
        self.reply_txt.pack(fill="x", pady=(4, 0))
        self.reply_txt.bind("<FocusOut>", lambda e: self.on_reply_change())
        self.reply_hint = ttk.Label(self.ed, text="", style="CardDim.TLabel", wraplength=560, justify="left")
        self.reply_hint.pack(anchor="w")

        test = ttk.Frame(self.ed, style="Card.TFrame")
        test.pack(fill="x", pady=(12, 0))
        ttk.Button(test, text="▶ Test in 3 s", command=lambda: self.test_command(3)).pack(side="left")
        ttk.Button(test, text="Test now", style="Small.TButton", command=lambda: self.test_command(0)).pack(side="left", padx=6)
        ttk.Label(test, text="Use the 3-second test to switch to the game first.",
                  style="CardDim.TLabel").pack(side="left", padx=6)

    # =====================================================================
    # Listening tab
    # =====================================================================
    def _listen_tab(self):
        s = self.ctl.settings
        outer = ttk.Frame(self.tab_listen, style="Panel.TFrame", padding=16)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.columnconfigure(1, weight=1)

        # --- mode cards
        mode_col = ttk.Frame(outer, style="Panel.TFrame")
        mode_col.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        ttk.Label(mode_col, text="How should VoxPilot listen?", style="PanelH3.TLabel").pack(anchor="w", pady=(0, 8))
        self.mode_var = tk.StringVar(value=s["mode"])
        for value, title, desc in (
            ("activation", "Activation word  (recommended)",
             'Say a word like "Computer" first. Say it with the command ("Computer, landing gear") or on '
             "its own and then give commands while the listening window is open."),
            ("always", "Always listening", "Every command works straight away. Quickest, but more likely to "
                                           "fire by accident while you're talking on comms."),
            ("ptt", "Push-to-talk", "Hold a key or mouse button while speaking. No activation word needed."),
        ):
            card = ttk.Frame(mode_col, style="Card.TFrame", padding=12)
            if value == "ptt" and not keys.IS_WINDOWS:
                pass               # Steam Deck: built but not shown (VoxPilot can't see held keys there)
            else:
                card.pack(fill="x", pady=4)
            ttk.Radiobutton(card, text=title, value=value, variable=self.mode_var, style="Card.TRadiobutton",
                            command=self.on_settings_change).pack(anchor="w")
            ttk.Label(card, text=desc, style="CardDim.TLabel", wraplength=470, justify="left").pack(anchor="w", padx=(24, 0))
            if value == "ptt":
                r = ttk.Frame(card, style="Card.TFrame")
                r.pack(anchor="w", padx=(24, 0), pady=(6, 0))
                self.ptt_lbl = ttk.Label(r, text="", style="Card.TLabel")
                self.ptt_lbl.pack(side="left")
                ttk.Button(r, text="Change key…", style="Small.TButton", command=self.pick_ptt).pack(side="left", padx=8)

        g = ttk.Frame(mode_col, style="Panel.TFrame")
        g.pack(fill="x", pady=(14, 0))
        g.columnconfigure(1, weight=1)
        self.win_var = tk.DoubleVar(value=s["window_seconds"])
        self.cont_var = tk.BooleanVar(value=s["continuous"])
        self.sleep_var = tk.StringVar(value=s.get("sleep_phrase", ""))
        self.ack_var = tk.StringVar(value=s.get("ack", "voice"))
        self.prompt_var = tk.DoubleVar(value=float(s.get("prompt_after", 3.0)))
        self.say_timeout_var = tk.BooleanVar(value=bool(s.get("say_timeout", True)))
        self.conf_var = tk.DoubleVar(value=s["min_confidence"] * 100)

        ttk.Label(g, text="Listening window", style="Panel.TLabel").grid(row=0, column=0, sticky="w", pady=4)
        wrow = ttk.Frame(g, style="Panel.TFrame")
        wrow.grid(row=0, column=1, sticky="ew")
        ttk.Scale(wrow, from_=2, to=30, variable=self.win_var, command=lambda v: self._win_lbl_update()).pack(side="left", fill="x", expand=True)
        self.win_lbl = ttk.Label(wrow, width=6, style="Panel.TLabel")
        self.win_lbl.pack(side="left", padx=6)
        self._win_lbl_update()
        ttk.Checkbutton(g, text="Keep listening after a command (otherwise the crew member stops once it fires)",
                        variable=self.cont_var, command=self.on_settings_change,
                        style="Panel.TCheckbutton").grid(row=1, column=1, sticky="w")
        ttk.Label(g, text="Stop phrases", style="Panel.TLabel").grid(row=2, column=0, sticky="w", pady=4)
        se = ttk.Entry(g, textvariable=self.sleep_var)
        se.grid(row=2, column=1, sticky="ew")
        se.bind("<FocusOut>", lambda e: self.on_settings_change())
        ttk.Label(g, text="Close the listening window early. Separate several with commas, e.g. "
                          "that's all, dismissed, stand down.",
                  style="PanelDim.TLabel").grid(row=3, column=1, sticky="w")
        ttk.Label(g, text="When woken", style="Panel.TLabel").grid(row=4, column=0, sticky="w", pady=4)
        arow = ttk.Frame(g, style="Panel.TFrame")
        arow.grid(row=4, column=1, sticky="w")
        for v, t in (("voice", "Role answers (e.g. \"Yes, Commander?\")"), ("beep", "Beep"), ("none", "Nothing")):
            ttk.Radiobutton(arow, text=t, value=v, variable=self.ack_var, style="Panel.TRadiobutton",
                            command=self.on_settings_change).pack(side="left", padx=(0, 10))
        ttk.Label(g, text="Strictness", style="Panel.TLabel").grid(row=5, column=0, sticky="w", pady=4)
        crow = ttk.Frame(g, style="Panel.TFrame")
        crow.grid(row=5, column=1, sticky="ew")
        ttk.Scale(crow, from_=20, to=95, variable=self.conf_var, command=lambda v: self._conf_lbl_update()).pack(side="left", fill="x", expand=True)
        self.conf_lbl = ttk.Label(crow, width=6, style="Panel.TLabel")
        self.conf_lbl.pack(side="left", padx=6)
        self._conf_lbl_update()
        ttk.Label(g, text="Raise it if commands fire by accident; lower it if you have to repeat yourself.",
                  style="PanelDim.TLabel").grid(row=6, column=1, sticky="w")
        ttk.Label(g, text="If I pause", style="Panel.TLabel").grid(row=7, column=0, sticky="w", pady=(10, 4))
        prow = ttk.Frame(g, style="Panel.TFrame")
        prow.grid(row=7, column=1, sticky="w", pady=(10, 4))
        ttk.Label(prow, text="Ask \"Sir?\" after", style="Panel.TLabel").pack(side="left")
        psp = ttk.Spinbox(prow, from_=0, to=20, increment=0.5, width=5, textvariable=self.prompt_var,
                          command=self.on_settings_change)
        psp.pack(side="left", padx=6)
        psp.bind("<FocusOut>", lambda e: self.on_settings_change())
        ttk.Label(prow, text="seconds of silence after the activation word (0 = never)",
                  style="PanelDim.TLabel").pack(side="left")
        ttk.Checkbutton(g, text="Sign off when the listening window ends (e.g. \"Standing by.\")",
                        variable=self.say_timeout_var, command=self.on_settings_change,
                        style="Panel.TCheckbutton").grid(row=8, column=1, sticky="w")

        # --- activation words
        wcol = ttk.Frame(outer, style="Card.TFrame", padding=14)
        wcol.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        ttk.Label(wcol, text="Activation words in this profile", style="CardH3.TLabel").pack(anchor="w")
        ttk.Label(wcol, text="Give groups of commands their own word, e.g. \"Computer\" for ship systems and "
                             "\"Navigator\" for maps. Pick each command's word in the Commands tab. Commands "
                             "with no word picked respond to any of them.",
                  style="CardDim.TLabel", wraplength=470, justify="left").pack(anchor="w", pady=(2, 8))
        lf = ttk.Frame(wcol, style="Card.TFrame")
        lf.pack(fill="both", expand=True)
        self.word_list = tk.Listbox(lf, height=8, bg=C["field"], fg=C["text"], selectbackground=C["select"],
                                    relief="flat", highlightthickness=1, highlightbackground=C["border"],
                                    activestyle="none", font=UF(12, True))
        self.word_list.pack(side="left", fill="both", expand=True)
        self.word_list.bind("<Double-Button-1>", lambda e: self.rename_word())
        wb = ttk.Frame(lf, style="Card.TFrame")
        wb.pack(side="left", fill="y", padx=(8, 0))
        ttk.Button(wb, text="＋ Add", style="Accent.TButton", command=self.add_word).pack(fill="x", pady=2)
        ttk.Button(wb, text="Rename", command=self.rename_word).pack(fill="x", pady=2)
        ttk.Button(wb, text="Remove", command=self.remove_word).pack(fill="x", pady=2)
        ttk.Label(wcol, text="Tip: pick words with two or more syllables that you wouldn't say "
                             "by accident: \"Computer\", \"Navigator\", \"Tactical\", \"Jarvis\".",
                  style="CardDim.TLabel", wraplength=470, justify="left").pack(anchor="w", pady=(10, 0))

        tw = ttk.Frame(wcol, style="Card.TFrame")
        tw.pack(fill="x", pady=(18, 0))
        ttk.Label(tw, text="Only press keys while this window is active", style="CardH3.TLabel").pack(anchor="w")
        trow = ttk.Frame(tw, style="Card.TFrame")
        trow.pack(fill="x", pady=4)
        self.target_var = tk.StringVar()
        te = ttk.Entry(trow, textvariable=self.target_var)
        te.pack(side="left", fill="x", expand=True)
        te.bind("<FocusOut>", lambda e: self.on_target_change())
        ttk.Button(trow, text="Pick in 5 s", style="Small.TButton", command=self.pick_window).pack(side="left", padx=(6, 0))
        ttk.Label(tw, text="Part of the window title, e.g. \"Elite - Dangerous\". Leave blank to allow any window.",
                  style="CardDim.TLabel").pack(anchor="w")

    def _win_lbl_update(self):
        self.win_lbl.configure(text=f"{self.win_var.get():.0f} s")
        self._debounce(self.on_settings_change)

    def _conf_lbl_update(self):
        self.conf_lbl.configure(text=f"{self.conf_var.get():.0f}%")
        self._debounce(self.on_settings_change)

    # =====================================================================
    # Voices & replies tab
    # =====================================================================
    REPLY_MODES = {"ack": "Random acknowledgment", "custom": "Custom lines", "none": "Silent"}

    def _voices_tab(self):
        s = self.ctl.settings
        outer = ttk.Frame(self.tab_voices, style="Panel.TFrame", padding=16)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=2)
        outer.columnconfigure(1, weight=3)
        outer.rowconfigure(0, weight=1)

        # --- ElevenLabs connection
        left = ttk.Frame(outer, style="Card.TFrame", padding=14)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        ttk.Label(left, text="ElevenLabs voices", style="CardH3.TLabel").pack(anchor="w")
        ttk.Label(left, text="Each activation word answers in its own voice. Every line is made once, saved on "
                             "this PC and replayed from there, so replies are instant and work offline. Only the "
                             "reply text is sent to ElevenLabs. Your voice never is.",
                  style="CardDim.TLabel", wraplength=400, justify="left").pack(anchor="w", pady=(2, 10))
        ttk.Label(left, text="API key", style="Card.TLabel").pack(anchor="w")
        krow = ttk.Frame(left, style="Card.TFrame")
        krow.pack(fill="x", pady=(2, 0))
        self.key_var = tk.StringVar(value=unprotect(s.get("elevenlabs_key", "")))
        self.key_entry = ttk.Entry(krow, textvariable=self.key_var, show="•")
        self.key_entry.pack(side="left", fill="x", expand=True)
        ttk.Button(krow, text="👁", style="Small.TButton", width=3,
                   command=lambda: self.key_entry.configure(show="" if self.key_entry.cget("show") else "•")).pack(side="left", padx=4)
        ttk.Button(krow, text="Save & connect", style="Accent.TButton", command=self.connect_elevenlabs).pack(side="left")
        ttk.Label(left, text="elevenlabs.io → Developers → API Keys (allow Text to Speech and Voices). "
                             "Stored encrypted for your Windows account.",
                  style="CardDim.TLabel", wraplength=400, justify="left").pack(anchor="w", pady=(2, 0))
        self.el_status = ttk.Label(left, text="", style="Card.TLabel", wraplength=400, justify="left")
        self.el_status.pack(anchor="w", pady=(8, 0))

        mrow = ttk.Frame(left, style="Card.TFrame")
        mrow.pack(fill="x", pady=(12, 0))
        ttk.Label(mrow, text="Model", style="Card.TLabel").pack(side="left")
        self.model_var = tk.StringVar()
        self.model_box = ttk.Combobox(mrow, textvariable=self.model_var, state="readonly", width=40,
                                      values=[m[1] for m in MODELS])
        self.model_box.pack(side="left", padx=8)
        ids = [m[0] for m in MODELS]
        self.model_box.current(ids.index(s.get("el_model")) if s.get("el_model") in ids else 0)
        self.model_box.bind("<<ComboboxSelected>>", lambda e: self.on_voice_settings())

        self.replies_var = tk.BooleanVar(value=s.get("replies", True))
        self.auto_var = tk.BooleanVar(value=s.get("el_auto", True))
        ttk.Checkbutton(left, text="Spoken replies after commands", variable=self.replies_var,
                        style="Card.TCheckbutton", command=self.on_voice_settings).pack(anchor="w", pady=(12, 0))
        ttk.Checkbutton(left, text="Make a missing line the first time it's needed (short delay once)",
                        variable=self.auto_var, style="Card.TCheckbutton",
                        command=self.on_voice_settings).pack(anchor="w")

        grow = ttk.Frame(left, style="Card.TFrame")
        grow.pack(fill="x", pady=(14, 0))
        self.gen_btn = ttk.Button(grow, text="Generate all voice lines", style="Accent.TButton",
                                  command=self.generate_lines)
        self.gen_btn.pack(side="left")
        ttk.Button(grow, text="Clear saved clips", style="Small.TButton", command=self.clear_clips).pack(side="left", padx=8)
        self.gen_lbl = ttk.Label(left, text="", style="CardDim.TLabel", wraplength=400, justify="left")
        self.gen_lbl.pack(anchor="w", pady=(6, 0))
        self.stats_lbl = ttk.Label(left, text="", style="CardDim.TLabel", wraplength=400, justify="left")
        self.stats_lbl.pack(anchor="w", pady=(2, 0))
        ttk.Label(left, text="No key? Replies use Windows' built-in voice instead.",
                  style="CardDim.TLabel").pack(anchor="w", pady=(10, 0))

        # --- role editor
        right = ttk.Frame(outer, style="Card.TFrame", padding=14)
        right.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        top = ttk.Frame(right, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text="Role", style="CardH3.TLabel").pack(side="left")
        self.role_var = tk.StringVar()
        self.role_box = ttk.Combobox(top, textvariable=self.role_var, state="readonly", width=16)
        self.role_box.pack(side="left", padx=8)
        self.role_box.bind("<<ComboboxSelected>>", lambda e: self.load_role())
        ttk.Button(top, text="▶ Hear this role", style="Small.TButton", command=self.hear_role).pack(side="right")

        vg = ttk.Frame(right, style="Card.TFrame")
        vg.pack(fill="x", pady=(10, 0))
        vg.columnconfigure(1, weight=1)
        ttk.Label(vg, text="Voice", style="Card.TLabel").grid(row=0, column=0, sticky="w", pady=2)
        self.voice_var = tk.StringVar()
        self.voice_box = ttk.Combobox(vg, textvariable=self.voice_var, state="readonly")
        self.voice_box.grid(row=0, column=1, sticky="ew", padx=8)
        self.voice_box.bind("<<ComboboxSelected>>", lambda e: self.on_role_voice("voice_id", self.voice_box))
        ttk.Label(vg, text="Backup voice", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=2)
        self.backup_var = tk.StringVar()
        self.backup_box = ttk.Combobox(vg, textvariable=self.backup_var, state="readonly")
        self.backup_box.grid(row=1, column=1, sticky="ew", padx=8)
        self.backup_box.bind("<<ComboboxSelected>>", lambda e: self.on_role_voice("fallback_voice_id", self.backup_box))
        ttk.Label(vg, text="Used if the main voice isn't available to your account (e.g. a Voice Library "
                           "voice you haven't added to My Voices).", style="CardDim.TLabel",
                  wraplength=520, justify="left").grid(row=2, column=1, sticky="w", padx=8)
        # free, offline, non-AI voice (Windows voices or eSpeak NG)
        ttk.Label(vg, text="Free voice", style="Card.TLabel").grid(row=3, column=0, sticky="w", pady=(10, 2))
        fv = ttk.Frame(vg, style="Card.TFrame")
        fv.grid(row=3, column=1, sticky="ew", padx=8, pady=(10, 2))
        fv.columnconfigure(0, weight=1)
        self.free_var = tk.StringVar()
        self.free_box = ttk.Combobox(fv, textvariable=self.free_var, state="readonly")
        self.free_box.grid(row=0, column=0, sticky="ew")
        self.free_box.bind("<<ComboboxSelected>>", lambda e: self.on_free_voice())
        ttk.Button(fv, text="▶ Test", style="Small.TButton", command=self.hear_free_voice).grid(row=0, column=1,
                                                                                              padx=(6, 0))
        self.espeak_btn = ttk.Button(fv, text="Get eSpeak NG (free)", style="Small.TButton",
                                     command=self.install_espeak)
        self.espeak_btn.grid(row=0, column=2, padx=(6, 0))
        self.free_all_var = tk.BooleanVar()
        ttk.Checkbutton(vg, text="Use the free voice for all of this role's lines (no ElevenLabs)",
                        variable=self.free_all_var, style="Card.TCheckbutton",
                        command=self.on_free_all).grid(row=4, column=1, sticky="w", padx=8)
        ttk.Label(vg, text="Free voices are built into Windows (or eSpeak NG, free and open source): offline, "
                           "no AI, no credits. Station searches and courses always use this voice.",
                  style="CardDim.TLabel", wraplength=520, justify="left").grid(row=5, column=1, sticky="w", padx=8)
        self.free_voices = []      # systemvoice.SysVoice list (loaded in the background)
        self.after_idle_load_free_voices()

        lg = ttk.Frame(right, style="Card.TFrame")
        lg.pack(fill="both", expand=True, pady=(10, 0))
        lg.columnconfigure(0, weight=1)
        lg.columnconfigure(1, weight=1)
        self.role_txt = {}
        for i, (kind, (label, _)) in enumerate(ROLE_LINE_KINDS.items()):
            f = ttk.Frame(lg, style="Card.TFrame")
            f.grid(row=i // 2, column=i % 2, sticky="nsew", padx=(0 if i % 2 == 0 else 6, 6 if i % 2 == 0 else 0), pady=4)
            ttk.Label(f, text=label, style="Card.TLabel").pack(anchor="w")
            t = tk.Text(f, height=4, width=30, bg=C["field"], fg=C["text"], insertbackground=C["text"],
                        relief="flat", wrap="word", font=UF(10), padx=6, pady=4,
                        highlightthickness=1, highlightbackground=C["border"], highlightcolor=C["accent"])
            t.pack(fill="both", expand=True)
            t.bind("<FocusOut>", lambda e, k=kind: self.on_role_lines(k))
            self.role_txt[kind] = t
        ttk.Label(right, text="One line per row; one is picked at random each time. Leave a box empty for silence. "
                              "Commands set to \"Random acknowledgment\" use the first box.",
                  style="CardDim.TLabel", wraplength=560, justify="left").pack(anchor="w", pady=(6, 0))

    def refresh_roles(self):
        words = self.ctl.profile.get("activation_words", [])
        self.role_box["values"] = [w.title() for w in words]
        cur = self.role_var.get().lower()
        if words:
            self.role_var.set((cur if cur in words else words[0]).title())
        else:
            self.role_var.set("")
        self.load_role()
        self._update_voice_stats()

    def _cur_role(self):
        w = self.role_var.get().lower()
        return w, self.ctl.profile.get("roles", {}).get(w)

    def _voice_choices(self, role_key_id: str, role_key_name: str, role) -> tuple[list, list, int]:
        """(labels, ids, selected index) for a voice combobox."""
        labels, ids = ["Windows built-in voice"], [""]
        for v in self.el_voices:
            labels.append(f"{v['name']}  ·  {v['category']}" if v.get("category") else v["name"])
            ids.append(v["voice_id"])
        cur = (role or {}).get(role_key_id, "")
        if cur and cur not in ids:
            name = (role or {}).get(role_key_name) or cur
            labels.append(f"{name}  (not loaded yet)" if self.el_voices else name)
            ids.append(cur)
        return labels, ids, ids.index(cur) if cur in ids else 0

    def load_role(self):
        w, role = self._cur_role()
        if not role:
            for t in self.role_txt.values():
                t.delete("1.0", "end")
            return
        self._loading = True
        for box, kid, kname in ((self.voice_box, "voice_id", "voice_name"),
                                (self.backup_box, "fallback_voice_id", "fallback_voice_name")):
            labels, ids, idx = self._voice_choices(kid, kname, role)
            box["values"] = labels
            box._ids = ids
            box.current(idx)
        for kind, t in self.role_txt.items():
            t.delete("1.0", "end")
            t.insert("1.0", "\n".join(role.get(kind, [])))
        self._fill_free_box(role)
        self.free_all_var.set(bool(role.get("free_voice_all")))
        self._loading = False

    def on_role_voice(self, key, box):
        w, role = self._cur_role()
        i = box.current()
        if not role or i < 0:
            return
        vid = box._ids[i]
        role[key] = vid
        name = next((v["name"] for v in self.el_voices if v["voice_id"] == vid), "")
        role["voice_name" if key == "voice_id" else "fallback_voice_name"] = name
        self.ctl.bank._bad_voices.discard(vid)
        self._update_voice_stats()
        self.schedule_save()

    # ---- free voices
    def after_idle_load_free_voices(self):
        import threading

        def work():
            from . import systemvoice
            voices = systemvoice.list_voices()
            self.ctl.ui_events.append(("free_voices", voices))
        threading.Thread(target=work, daemon=True, name="free-voices").start()

    def _free_voices_loaded(self, voices):
        self.free_voices = voices
        from . import systemvoice
        self.espeak_btn.configure(text="eSpeak NG installed ✓" if systemvoice.find_espeak() else
                                  "Get eSpeak NG (free)",
                                  state="disabled" if systemvoice.find_espeak() else "normal")
        _w, role = self._cur_role()
        if role:
            self._fill_free_box(role)

    def _fill_free_box(self, role):
        from . import systemvoice
        ids = [v.id for v in self.free_voices] or [""]
        labels = [v.label for v in self.free_voices] or ["Windows default voice"]
        cur = role.get("tts_voice", "")
        if cur not in ids:
            ids.append(cur)
            labels.append(systemvoice.label_for(cur) + "  (not found on this PC)")
        self.free_box["values"] = labels
        self.free_box._ids = ids
        self.free_box.current(ids.index(cur))

    def on_free_voice(self):
        w, role = self._cur_role()
        i = self.free_box.current()
        if not role or i < 0:
            return
        role["tts_voice"] = self.free_box._ids[i]
        self.schedule_save()
        self.hear_free_voice()

    def on_free_all(self):
        if self._loading:
            return
        w, role = self._cur_role()
        if role:
            role["free_voice_all"] = bool(self.free_all_var.get())
            self.schedule_save()

    def hear_free_voice(self):
        w, role = self._cur_role()
        if not role:
            return
        self.ctl.say_as(w, f"{w.title()} here. Nearest is Jameson Memorial in Shinrarta Dezhra, "
                           "twelve light years away.", force=True, live=True)

    def install_espeak(self):
        if not messagebox.askyesno(
                "eSpeak NG", "Download and install eSpeak NG, a free, open-source voice (no AI), from its "
                             "official GitHub releases?\n\nWindows will ask for permission to install it.",
                parent=self.root):
            return
        import subprocess
        import threading
        from .profiles import APP_DIR
        self.espeak_btn.configure(state="disabled", text="Installing…")
        py = sys.executable.replace("pythonw.exe", "python.exe")

        def work():
            try:
                r = subprocess.run([py, str(APP_DIR / "tools" / "install_espeak.py"), "--no-pause"],
                                   capture_output=True, text=True, timeout=600,
                                   creationflags=0x08000000 if sys.platform == "win32" else 0)
                msg = (r.stdout or r.stderr or "").strip().splitlines()[-1:] or ["Done."]
                self.ctl.log("eSpeak NG: " + msg[0], "good" if r.returncode == 0 else "warn")
            except Exception as e:
                self.ctl.log(f"eSpeak NG install failed: {e}", "warn")
            self.after_idle_load_free_voices()
        threading.Thread(target=work, daemon=True).start()

    def on_role_lines(self, kind):
        if self._loading:
            return
        w, role = self._cur_role()
        if not role:
            return
        lines = [l.strip() for l in self.role_txt[kind].get("1.0", "end").splitlines() if l.strip()]
        if lines != role.get(kind):
            role[kind] = lines
            self._update_voice_stats()
            self.schedule_save()

    def hear_role(self):
        for k in self.role_txt:
            self.on_role_lines(k)
        w, role = self._cur_role()
        if role:
            line = self.ctl.replies.for_role(role, "wake") or self.ctl.replies.for_role(role, "acks")
            if line:
                self.ctl.say_as(w, line, force=True)
                self.ctl.log(f'{w.title()}: "{line}"', "wake")

    def connect_elevenlabs(self):
        key = self.key_var.get().strip()
        self.ctl.settings["elevenlabs_key"] = protect(key) if key else ""
        self.ctl.save_settings()
        if not key:
            self.el_status.configure(text="No key: replies use the Windows voice.")
            return
        self.el_status.configure(text="Connecting…")
        model = self.ctl.bank.model

        def work():
            try:
                c = ElevenLabs(key, model)
                voices = c.voices()
                sub = c.subscription()
                self.ctl.ui_events.append(("voices", {"voices": voices, "sub": sub}))
            except ElevenLabsError as e:
                self.ctl.ui_events.append(("voices", {"error": str(e)}))
        import threading
        threading.Thread(target=work, daemon=True).start()

    def _voices_loaded(self, data):
        if data.get("error"):
            self.el_status.configure(text="⚠ " + data["error"], style="Warn.TLabel")
            return
        self.el_voices = data["voices"]
        sub = data.get("sub") or {}
        txt = f"✓ Connected. {len(self.el_voices)} voices available."
        if sub.get("character_limit"):
            left = sub["character_limit"] - sub.get("character_count", 0)
            txt += f" {left:,} characters left this month."
        self.el_status.configure(text=txt, style="Good.TLabel")
        self.el_status.configure(background=C["panel2"])
        mine = {v["voice_id"] for v in self.el_voices}
        missing = [(w, r) for w, r in self.ctl.profile.get("roles", {}).items()
                   if r.get("voice_id") and r["voice_id"] not in mine]
        if missing:
            names = ", ".join(f'{w.title()} ({r.get("voice_name") or r["voice_id"]})' for w, r in missing)
            self.ctl.log(f"Not in your ElevenLabs voices yet: {names}. Add them from the Voice Library "
                         "(My Voices) or pick another voice. Until then the backup voice, or the Windows voice, is used.", "warn")
        self.load_role()
        self._update_voice_stats()

    def on_voice_settings(self):
        s = self.ctl.settings
        i = self.model_box.current()
        if i >= 0:
            s["el_model"] = MODELS[i][0]
        s["replies"] = bool(self.replies_var.get())
        s["el_auto"] = bool(self.auto_var.get())
        self.ctl.save_settings()
        self._update_voice_stats()

    def _update_voice_stats(self):
        if not hasattr(self, "stats_lbl"):
            return
        allx = self.ctl.all_voice_lines()
        miss = self.ctl.missing_voice_lines()
        chars = sum(len(t) for _, _, t in miss)
        mb = self.ctl.bank.cache.size_mb()
        self.stats_lbl.configure(text=f"{len(allx) - len(miss)} of {len(allx)} lines ready · "
                                      f"{len(miss)} to make (~{chars:,} characters) · {mb:.1f} MB saved")
        if not self.ctl.generating:
            self.gen_btn.configure(text=f"Generate {len(miss)} voice lines" if miss else "All lines ready",
                                   state="normal" if miss else "disabled")

    def generate_lines(self):
        if not self.ctl.settings.get("elevenlabs_key"):
            messagebox.showinfo("Voices", "Add your ElevenLabs API key first.", parent=self.root)
            return
        miss = self.ctl.missing_voice_lines()
        chars = sum(len(t) for _, _, t in miss)
        if not miss:
            return
        if not messagebox.askyesno("Generate voice lines",
                                   f"Make {len(miss)} voice lines with ElevenLabs?\n\nThis uses about {chars:,} "
                                   "characters of your ElevenLabs quota. Lines that already exist are skipped.",
                                   parent=self.root):
            return
        self.gen_btn.configure(state="disabled", text="Generating…")
        self.ctl.generate_all()

    def clear_clips(self):
        if messagebox.askyesno("Clear saved clips", "Delete every saved voice clip? They'll be made again "
                               "(using ElevenLabs credits) when needed.", parent=self.root):
            self.ctl.bank.cache.clear()
            self._update_voice_stats()

    # --- per-command reply
    def _load_reply(self):
        r = (self.cur or {}).get("reply") or {"mode": "ack", "lines": []}
        self.reply_mode.set(self.REPLY_MODES.get(r.get("mode", "ack"), "Random acknowledgment"))
        self.reply_txt.configure(state="normal")
        self.reply_txt.delete("1.0", "end")
        self.reply_txt.insert("1.0", "\n".join(r.get("lines", [])))
        self._reply_ui()

    def _reply_ui(self):
        if not self.cur:
            return
        mode = (self.cur.get("reply") or {}).get("mode", "ack")
        from .replies import role_for
        word, role = role_for(self.ctl.profile, self.cur, None)
        voice = (role or {}).get("voice_name") or ("Windows voice" if role else "")
        self.reply_who.configure(text=f"Spoken by {word.title()}" + (f" ({voice.split(' (')[0]})" if voice else "")
                                 if word else "")
        if mode == "custom":
            self.reply_txt.configure(state="normal", fg=C["text"])
            self.reply_hint.configure(text='One line per row, picked at random. To match what you said, start a line '
                                           'with words and =>, e.g.  retract|raise => Retracting landing gear, sir.')
        else:
            self.reply_txt.configure(state="disabled", fg=C["dim"])
            ack = ", ".join(f'"{a}"' for a in (role or {}).get("acks", [])[:3])
            self.reply_hint.configure(text=(f"Says one of the role's acknowledgments: {ack}…" if mode == "ack" and ack
                                            else "No spoken reply." if mode == "none" else ""))

    def on_reply_change(self):
        if self._loading or not self.cur:
            return
        inv = {v: k for k, v in self.REPLY_MODES.items()}
        mode = inv.get(self.reply_mode.get(), "ack")
        r = self.cur.setdefault("reply", {"mode": "ack", "lines": []})
        if str(self.reply_txt.cget("state")) == "normal":
            r["lines"] = [l.strip() for l in self.reply_txt.get("1.0", "end").splitlines() if l.strip()]
        if mode == "custom" and r.get("mode") != "custom" and not r.get("lines"):
            first = expand((self.cur.get("phrases") or [""])[0])
            r["lines"] = [f"{first[0].capitalize()}, sir." if first else "Done, sir."]
            self.reply_txt.configure(state="normal")
            self.reply_txt.delete("1.0", "end")
            self.reply_txt.insert("1.0", "\n".join(r["lines"]))
        r["mode"] = mode
        bad = [l for l in r.get("lines", []) if "=>" in l and not parse_lines([l])]
        self._reply_ui()
        if bad:
            self.reply_hint.configure(text=f'⚠ This line has "=>" but nothing after it: {bad[0]}')
        self._update_voice_stats()
        self.schedule_save()

    def hear_reply(self):
        if not self.cur:
            return
        self.on_reply_change()
        from .replies import role_for
        word, role = role_for(self.ctl.profile, self.cur, None)
        phrase = expand((self.cur.get("phrases") or [""])[0])
        line = self.ctl.replies.for_command(self.cur, phrase[0] if phrase else "", role)
        if line:
            self.ctl.say_as(word, line, force=True)
            self.ctl.log(f'{(word or "").title()}: "{line}"', "wake")
        else:
            self.ctl.log("This command is silent.", "dim")

    # =====================================================================
    # Setup tab
    # =====================================================================
    @staticmethod
    def _settings_title(page):
        from .crewboard import ED
        top = tk.Frame(page, bg=ED["bg"])
        top.pack(fill="x")
        tk.Label(top, text="SETTINGS", bg=ED["bg"], fg=ED["orange"], font=UF(18, True)).pack(
            side="left", padx=16, pady=(14, 4))
        from .helpwin import help_button
        help_button(top, "settings").pack(side="left", pady=(14, 4))
        tk.Label(top, text="Speech engine, listening, activation words, voices, privacy and updates. Changes save "
                           "as you go.",
                 bg=ED["bg"], fg=ED["mid"], font=UF(11)).pack(side="right", padx=16, pady=(14, 4))
        tk.Frame(page, bg=ED["orange"], height=2).pack(fill="x", padx=16)

    def _setup_tab(self):
        s = self.ctl.settings
        f = ttk.Frame(self.tab_setup, style="Panel.TFrame", padding=16)
        f.pack(fill="both", expand=True)
        f.columnconfigure(0, weight=3)
        f.columnconfigure(1, weight=2)
        f.rowconfigure(0, weight=1)
        left = ttk.Frame(f, style="Panel.TFrame")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        right = ttk.Frame(f, style="Panel.TFrame")
        right.grid(row=0, column=1, sticky="nsew")

        # --- speech engine
        from .engines import ENGINES
        from .engines.whisper_engine import SIZES
        ttk.Label(left, text="Speech engine", style="PanelH3.TLabel").pack(anchor="w")
        self.engine_var = tk.StringVar(value=s.get("engine", "vosk"))
        self.engine_status = {}
        self.engine_install = {}
        for eid, info in ENGINES.items():
            card = ttk.Frame(left, style="Card.TFrame", padding=(10, 6))
            card.pack(fill="x", pady=3)
            top = ttk.Frame(card, style="Card.TFrame")
            top.pack(fill="x")
            ttk.Radiobutton(top, text=info.name, value=eid, variable=self.engine_var, style="Card.TRadiobutton",
                            command=self.on_engine_change).pack(side="left")
            st = ttk.Label(top, text="", style="CardDim.TLabel")
            st.pack(side="left", padx=8)
            self.engine_status[eid] = st
            if info.packages:
                b = ttk.Button(top, text="Install", style="Small.TButton",
                               command=lambda e=eid: self.install_engine(e))
                b.pack(side="right")
                self.engine_install[eid] = b
            ttk.Label(card, text=info.summary + "  ✓ " + "  ✓ ".join(info.pros[:2]) + "   ✗ " + info.cons[0],
                      style="CardDim.TLabel", wraplength=640, justify="left").pack(anchor="w", padx=(24, 0))
            if eid == "windows":
                self.wdict_var = tk.BooleanVar(value=s.get("windows_dictation", False))
                ttk.Checkbutton(card, text="Also try free dictation for everything (less accurate; usually not "
                                           "needed: commands already accept natural phrasing, and station "
                                           "searches use their own dictation)",
                                variable=self.wdict_var, style="Card.TCheckbutton",
                                command=self.on_engine_change).pack(anchor="w", padx=(24, 0), pady=(4, 0))
            if eid == "whisper":
                wrow = ttk.Frame(card, style="Card.TFrame")
                wrow.pack(anchor="w", padx=(24, 0), pady=(4, 0))
                ttk.Label(wrow, text="Model", style="Card.TLabel").pack(side="left")
                self.wsize_box = ttk.Combobox(wrow, state="readonly", width=44, values=[x[1] for x in SIZES])
                ids = [x[0] for x in SIZES]
                self.wsize_box.current(ids.index(s.get("whisper_model")) if s.get("whisper_model") in ids else 1)
                self.wsize_box.pack(side="left", padx=6)
                self.wsize_box.bind("<<ComboboxSelected>>", lambda e: self.on_engine_change())
                ttk.Label(wrow, text="Run on", style="Card.TLabel").pack(side="left", padx=(8, 0))
                self.wdev_box = ttk.Combobox(wrow, state="readonly", width=12,
                                             values=["Auto", "CPU", "GPU (CUDA)"])
                self.wdev_box.current({"auto": 0, "cpu": 1, "cuda": 2}.get(s.get("whisper_device", "auto"), 0))
                self.wdev_box.pack(side="left", padx=6)
                self.wdev_box.bind("<<ComboboxSelected>>", lambda e: self.on_engine_change())
                self.gpu_btn = ttk.Button(wrow, text="Install GPU support", style="Small.TButton",
                                          command=self.install_gpu)
                self.gpu_btn.pack(side="left", padx=(8, 0))

        g = ttk.Frame(left, style="Panel.TFrame")
        g.pack(fill="x", pady=(10, 0))
        g.columnconfigure(1, weight=1)
        ttk.Label(g, text="Microphone", style="Panel.TLabel").grid(row=0, column=0, sticky="w", pady=4)
        mrow = ttk.Frame(g, style="Panel.TFrame")
        mrow.grid(row=0, column=1, sticky="ew")
        self.mic_var = tk.StringVar()
        self.mic_box = ttk.Combobox(mrow, textvariable=self.mic_var, state="readonly", width=50)
        self.mic_box.pack(side="left")
        self.mic_box.bind("<<ComboboxSelected>>", lambda e: self.on_mic_change())
        ttk.Button(mrow, text="Refresh", style="Small.TButton", command=self.refresh_mics).pack(side="left", padx=6)
        ttk.Label(g, text="Vosk model", style="Panel.TLabel").grid(row=1, column=0, sticky="w", pady=4)
        mo = ttk.Frame(g, style="Panel.TFrame")
        mo.grid(row=1, column=1, sticky="ew")
        self.model_lbl = ttk.Label(mo, text="", style="Panel.TLabel")
        self.model_lbl.pack(side="left")
        ttk.Button(mo, text="Choose folder…", style="Small.TButton", command=self.pick_model).pack(side="left", padx=6)
        ttk.Label(g, text="Reply voice speed", style="Panel.TLabel").grid(row=2, column=0, sticky="w", pady=4)
        self.rate_var = tk.IntVar(value=int(s.get("voice_rate", 190)))
        ttk.Scale(g, from_=120, to=280, variable=self.rate_var,
                  command=lambda v: self._debounce(self.on_rate_change)).grid(row=2, column=1, sticky="w", ipadx=100)
        self.launch_var = tk.BooleanVar(value=s.get("start_listening_on_launch", False))
        ttk.Checkbutton(g, text="Start listening when VoxPilot opens", variable=self.launch_var,
                        style="Panel.TCheckbutton", command=self.on_settings_change).grid(row=3, column=1, sticky="w", pady=4)
        ttk.Label(g, text="Virtual joystick", style="Panel.TLabel").grid(row=4, column=0, sticky="w", pady=4)
        vrow = ttk.Frame(g, style="Panel.TFrame")
        vrow.grid(row=4, column=1, sticky="ew")
        if not keys.IS_WINDOWS:
            vrow = ttk.Frame(vrow, style="Panel.TFrame")     # built but not shown: vJoy is Windows only
            ttk.Label(g, text="vJoy is Windows only. On the Steam Deck, give commands keyboard keys in Elite.",
                      style="PanelDim.TLabel").grid(row=4, column=1, sticky="w")
        self.vjoy_lbl = ttk.Label(vrow, text="", style="Panel.TLabel")
        self.vjoy_lbl.pack(side="left")
        ttk.Button(vrow, text="Install / set up vJoy…", style="Small.TButton",
                   command=self.setup_vjoy).pack(side="left", padx=6)
        ttk.Label(vrow, text="Device", style="PanelDim.TLabel").pack(side="left", padx=(8, 2))
        self.vjoy_dev = tk.IntVar(value=int(s.get("vjoy_device", 1) or 1))
        vsp = ttk.Spinbox(vrow, from_=1, to=16, width=3, textvariable=self.vjoy_dev, command=self.on_vjoy_device)
        vsp.pack(side="left")
        vsp.bind("<FocusOut>", lambda e: self.on_vjoy_device())
        self.vocab_lbl = ttk.Label(left, text="", style="Warn.TLabel", wraplength=700, justify="left",
                                   background=C["panel"])
        self.vocab_lbl.pack(anchor="w", pady=(6, 0))

        # --- Steam Deck
        if keys.IS_LINUX:
            from . import linux
            from .profiles import APP_DIR
            dk = ttk.Frame(right, style="Card.TFrame", padding=14)
            dk.pack(fill="x", pady=(0, 12))
            ttk.Label(dk, text="Steam Deck", style="CardH3.TLabel").pack(anchor="w")
            game_line = f"{APP_DIR / 'steamdeck' / 'voxpilot-game.sh'} %command%"
            ttk.Label(dk, text="To use VoxPilot in Game Mode, paste this into Elite's launch options (Steam > "
                               "Elite Dangerous > Properties > Launch options). It starts listening, without a "
                               "window, when the game starts, beeps when it's ready, and stops when you quit:",
                      style="CardDim.TLabel", wraplength=420, justify="left").pack(anchor="w", pady=(4, 0))
            ttk.Label(dk, text=game_line, style="Card.TLabel", wraplength=420, justify="left").pack(anchor="w", pady=(6, 0))

            def copy_line():
                self.root.clipboard_clear()
                self.root.clipboard_append(game_line)
                self.ctl.log("Launch options copied: paste them into Elite's Properties in Steam.", "good")
            ttk.Button(dk, text="Copy launch options", style="Small.TButton", command=copy_line).pack(anchor="w", pady=(6, 0))
            ok_keys = self.ctl.kb.prepare()
            user = linux.elite_user()
            ttk.Label(dk, text=("✓ VoxPilot can press keys in Elite." if ok_keys else "✗ " + linux.UINPUT_FIX) + "\n" +
                      (f"✓ Elite's journal: {linux.journal_dir()}" if user else
                       "• Elite's folders aren't there yet: run Elite once, then reopen VoxPilot."),
                      style="CardDim.TLabel", wraplength=420, justify="left").pack(anchor="w", pady=(6, 0))

        # --- updates
        from . import __version__
        up = ttk.Frame(right, style="Card.TFrame", padding=14)
        up.pack(fill="x")
        ttk.Label(up, text="Updates", style="CardH3.TLabel").pack(anchor="w")
        ttk.Label(up, text=f"You have VoxPilot {__version__}.", style="Card.TLabel").pack(anchor="w", pady=(4, 0))
        self.upd_auto_var = tk.BooleanVar(value=s.get("check_updates", True))
        ttk.Checkbutton(up, text="Check for updates when VoxPilot starts", variable=self.upd_auto_var,
                        style="Card.TCheckbutton", command=self.on_update_setting).pack(anchor="w", pady=(6, 0))
        urow = ttk.Frame(up, style="Card.TFrame")
        urow.pack(fill="x", pady=(8, 0))
        self.upd_btn = ttk.Button(urow, text="Check for updates", style="Accent.TButton",
                                  command=lambda: self.check_updates(manual=True))
        self.upd_btn.pack(side="left")
        self.upd_lbl = ttk.Label(up, text="", style="CardDim.TLabel", wraplength=420, justify="left")
        self.upd_lbl.pack(anchor="w", pady=(6, 0))
        ttk.Label(up, text="Updates come from github.com/crocomiredev/VoxPilot. Your profiles, settings, voice clips "
                           "and models are kept, and the old version is backed up first.",
                  style="CardDim.TLabel", wraplength=420, justify="left").pack(anchor="w", pady=(6, 0))
        ttk.Button(up, text="Uninstall VoxPilot…", style="Small.TButton",
                   command=self.uninstall_app).pack(anchor="w", pady=(10, 0))

        # --- colors
        col = ttk.Frame(right, style="Card.TFrame", padding=14)
        col.pack(fill="x", pady=(12, 0))
        ttk.Label(col, text="Colors", style="CardH3.TLabel").pack(anchor="w")
        self.match_hud_var = tk.BooleanVar(value=bool(s.get("match_hud", True)))
        ttk.Checkbutton(col, text="Match VoxPilot's colors to your ship's HUD", variable=self.match_hud_var,
                        style="Card.TCheckbutton", command=self._match_hud_changed).pack(anchor="w", pady=(4, 0))
        self.match_hud_lbl = ttk.Label(col, text="", style="CardDim.TLabel", wraplength=420, justify="left")
        self.match_hud_lbl.pack(anchor="w", pady=(4, 0))
        ttk.Label(col, text="Reads Elite's own HUD color setting (the Classic method) and the theme VoxPilot's HUD "
                            "mod uses for the ship you're flying, and changes as you switch ships. Green, yellow, "
                            "red and blue keep their meaning. The in-game overlay has its own switch on the "
                            "In-game overlay tab.", style="CardDim.TLabel", wraplength=420, justify="left").pack(
            anchor="w", pady=(4, 0))

        # --- privacy
        card = ttk.Frame(right, style="Card.TFrame", padding=14)
        card.pack(fill="both", expand=True, pady=(12, 0))
        ttk.Label(card, text="Privacy", style="CardH3.TLabel").pack(anchor="w")
        for line in (
            "• Every speech engine runs on this PC. Audio is held in memory only while it's recognized, then "
            "discarded. It's never recorded, saved or sent anywhere.",
            "• What you say is matched to a command in memory and thrown away. It's never logged or saved. "
            "If you turn on the option below, the last few words appear in the listener's ticker, on screen only.",
            "• The activity log is never written to a file.",
            "• ElevenLabs (optional) only receives reply text. The update check only contacts GitHub.",
        ):
            ttk.Label(card, text=line, style="Card.TLabel", wraplength=420, justify="left").pack(anchor="w", pady=2)
        self.echo_var = tk.BooleanVar(value=bool(self.ctl.settings.get("ignore_while_speaking", True)))
        ttk.Checkbutton(card, text="Ignore the mic while the crew is talking (stops them hearing themselves "
                                   "through speakers; untick if you use headphones and want to talk over them)",
                        variable=self.echo_var, style="Card.TCheckbutton",
                        command=self._echo_changed).pack(anchor="w", pady=(8, 0))
        self.show_words_var = tk.BooleanVar(value=bool(self.ctl.settings.get("show_words", True)))
        ttk.Checkbutton(card, text="Show the words I say in the listener (on screen only; never saved or logged)",
                        variable=self.show_words_var, style="Card.TCheckbutton",
                        command=lambda: self.ctl.set_show_words(self.show_words_var.get())).pack(anchor="w",
                                                                                                pady=(8, 0))
        self.refresh_mics()
        self.refresh_engines()
        self.refresh_vjoy()

    def _echo_changed(self):
        self.ctl.settings["ignore_while_speaking"] = bool(self.echo_var.get())
        self.ctl.save_settings()

    def refresh_vjoy(self):
        from .joystick import VJoy
        vj = VJoy(int(self.ctl.settings.get("vjoy_device", 1) or 1))
        ok = vj.ready() and vj.buttons() >= 32
        self.vjoy_lbl.configure(text=("✓ " if ok else "• ") + vj.describe())

    def on_vjoy_device(self):
        try:
            self.ctl.settings["vjoy_device"] = max(1, min(16, int(self.vjoy_dev.get())))
        except (tk.TclError, ValueError):
            return
        self.ctl.save_settings()
        self.refresh_vjoy()

    def setup_vjoy(self):
        script = Path(__file__).resolve().parent.parent / "tools" / "install_vjoy.py"
        if sys.platform != "win32":
            self.ctl.log("vJoy is Windows only.", "warn")
            return
        if not messagebox.askyesno(
                "vJoy virtual joystick",
                "Download and install vJoy (free, signed driver) and set up device 1 with 128 buttons?\n\n"
                "A setup window opens. Windows asks for permission to install the driver and to configure it.",
                parent=self.root):
            return
        py = sys.executable.replace("pythonw.exe", "python.exe")
        subprocess.Popen([py, str(script)], cwd=str(script.parent.parent), creationflags=0x00000010)  # new console
        self.ctl.log("vJoy setup started in a new window. Come back here when it says it's ready.", "info")
        self.root.after(15000, self._poll_vjoy)

    def _poll_vjoy(self, tries=40):
        self.refresh_vjoy()
        if tries > 0 and not self.vjoy_lbl.cget("text").startswith("✓"):
            self.root.after(15000, lambda: self._poll_vjoy(tries - 1))
        elif self.vjoy_lbl.cget("text").startswith("✓"):
            self.ctl.log("vJoy is ready. Use Import Elite keybinds and tick \"Give vJoy buttons…\".", "good")

    def refresh_engines(self):
        from .engines import is_installed
        cur = self.ctl.settings.get("engine", "vosk")
        for eid, lbl in self.engine_status.items():
            ok, why = is_installed(eid)
            if eid in ("vosk", "smart") and ok and not find_model(self.ctl.settings):
                ok, why = False, f"Model missing. Run {SETUP}"
            lbl.configure(text=("✓ " if ok else "• ") + why + ("  (in use)" if eid == cur else ""))
            if eid in self.engine_install:
                self.engine_install[eid].configure(text="Reinstall" if ok else "Install")

    def on_engine_change(self):
        from .engines.whisper_engine import SIZES
        s = self.ctl.settings
        s["engine"] = self.engine_var.get()
        i = self.wsize_box.current()
        if i >= 0:
            s["whisper_model"] = SIZES[i][0]
        s["whisper_device"] = ["auto", "cpu", "cuda"][max(0, self.wdev_box.current())]
        s["windows_dictation"] = bool(self.wdict_var.get())
        self.ctl.save_settings()
        self.refresh_engines()
        from .engines import ENGINES, is_installed
        ok, why = is_installed(s["engine"])
        if not ok and ENGINES[s["engine"]].packages:
            self.ctl.log(f"{ENGINES[s['engine']].name} needs installing first. Click Install next to it.", "warn")
        self._restart_if_listening()

    def install_engine(self, eid):
        from .engines import ENGINES, install_engine
        info = ENGINES[eid]
        if not messagebox.askyesno("Install speech engine",
                                   f"Download and install {info.name}?\n\nPackages: {', '.join(info.packages)}. "
                                   "This can take a few minutes. The speech model downloads the first time you "
                                   "start listening.", parent=self.root):
            return
        self.engine_install[eid].configure(state="disabled", text="Installing…")
        self.ctl.log(f"Installing {info.name}…")

        def work():
            ok = install_engine(eid, log=self.ctl.log)
            self.ctl.log(f"{info.name} installed." if ok else f"{info.name} didn't install.", "good" if ok else "error")
            self.ctl.ui_events.append(("engines", ok))
        import threading
        threading.Thread(target=work, daemon=True).start()

    def install_gpu(self):
        from .engines import install_gpu_support
        if not messagebox.askyesno(
                "GPU support for Whisper",
                "Download NVIDIA's CUDA libraries (cuBLAS and cuDNN, about 1 GB) so Whisper can run on your "
                "NVIDIA graphics card?\n\nYou need an NVIDIA GPU with a recent driver. Whisper works on the CPU "
                "without this, just a little slower.", parent=self.root):
            return
        self.gpu_btn.configure(state="disabled", text="Installing…")
        self.ctl.log("Installing GPU support for Whisper (about 1 GB)…")

        def work():
            ok = install_gpu_support(log=self.ctl.log)
            self.ctl.log("GPU support installed. Restart listening to use the GPU." if ok
                         else "GPU support didn't install.", "good" if ok else "error")
            self.ctl.ui_events.append(("gpu_done", ok))
        import threading
        threading.Thread(target=work, daemon=True).start()

    # --- updates
    def on_update_setting(self):
        self.ctl.settings["check_updates"] = bool(self.upd_auto_var.get())
        self.ctl.save_settings()

    def check_updates(self, manual=False):
        from . import updater
        if manual:
            self.upd_btn.configure(state="disabled", text="Checking…")
            self.upd_lbl.configure(text="Checking GitHub…")

        def work():
            try:
                info = updater.check()
                self.ctl.ui_events.append(("update", {"info": info, "manual": manual}))
            except Exception as e:
                from . import net
                err = net.problem(e, "GitHub", host="github.com") if net.is_certificate_error(e) else str(e)
                self.ctl.ui_events.append(("update", {"error": err, "manual": manual}))
        import threading
        threading.Thread(target=work, daemon=True).start()

    def _update_result(self, data):
        from . import __version__
        self.upd_btn.configure(state="normal", text="Check for updates")
        manual = data.get("manual")
        if data.get("error"):
            self.upd_lbl.configure(text=f"Couldn't check for updates: {data['error']}")
            if manual:
                messagebox.showwarning("Updates", f"Couldn't reach GitHub:\n{data['error']}", parent=self.root)
            return
        info = data.get("info")
        if not info:
            self.upd_lbl.configure(text=f"You're up to date ({__version__}).")
            if manual:
                messagebox.showinfo("Updates", f"You have the latest version ({__version__}).", parent=self.root)
            return
        self.upd_lbl.configure(text=f"Version {info.version} is available.")
        if not manual and self.ctl.settings.get("skip_version") == info.version:
            return
        notes = (info.notes.strip()[:600] + "…") if len(info.notes.strip()) > 600 else info.notes.strip()
        msg = f"VoxPilot {info.version} is available (you have {__version__})."
        if notes:
            msg += "\n\nWhat's new:\n" + notes
        msg += "\n\nUpdate now? Your profiles, settings and voice clips are kept, and VoxPilot restarts afterwards."
        ans = messagebox.askyesnocancel("Update available", msg + "\n\n(No = skip this version)", parent=self.root)
        if ans is None:
            return
        if ans is False:
            self.ctl.settings["skip_version"] = info.version
            self.ctl.save_settings()
            return
        self.run_update(info)

    def run_update(self, info):
        from . import updater
        self.upd_btn.configure(state="disabled", text="Updating…")
        was_listening = self.ctl.listening
        if was_listening:
            self.ctl.stop_listening()

        def progress(done, total):
            if total:
                self.ctl.ui_events.append(("update_progress", f"Downloading… {done * 100 // total}%"))

        def work():
            try:
                updater.update(info, log=self.ctl.log, progress=progress)
                self.ctl.ui_events.append(("update_done", {"ok": True}))
            except Exception as e:
                self.ctl.ui_events.append(("update_done", {"ok": False, "error": str(e)}))
        import threading
        threading.Thread(target=work, daemon=True).start()

    def _update_done(self, data):
        from . import updater
        self.upd_btn.configure(state="normal", text="Check for updates")
        if not data.get("ok"):
            self.upd_lbl.configure(text="Update failed: " + data.get("error", ""))
            messagebox.showerror("Update failed", f"The update didn't install:\n{data.get('error')}\n\n"
                                 "Your current version is unchanged.", parent=self.root)
            return
        self.upd_lbl.configure(text="Updated. Restarting…")
        self.save_now()
        self.ctl.shutdown()
        updater.restart()
        self._destroy_all()

    # =====================================================================
    # Log panel
    # =====================================================================
    def _log_panel(self):
        f = ttk.Frame(self.root, padding=(12, 8, 12, 12))
        f.pack(fill="x")
        top = ttk.Frame(f)
        top.pack(fill="x")
        ttk.Label(top, text="Activity", style="H3.TLabel").pack(side="left")
        ttk.Label(top, text="Try a phrase:", style="Dim.TLabel").pack(side="left", padx=(24, 6))
        self.try_var = tk.StringVar()
        te = ttk.Entry(top, textvariable=self.try_var, width=40)
        te.pack(side="left")
        te.bind("<Return>", self.try_phrase)
        ttk.Label(top, text="Type what you'd say and press Enter. Nothing is pressed, it's just a check.",
                  style="Dim.TLabel").pack(side="left", padx=6)
        ttk.Button(top, text="Clear", style="Small.TButton", command=self.clear_log).pack(side="right")
        self.log = tk.Text(f, height=7, bg=C["panel"], fg=C["text"], relief="flat", state="disabled",
                           font=("Consolas", 10), padx=8, pady=6, wrap="word")
        self.log.pack(fill="x", pady=(6, 0))
        for tag, col in (("info", C["text"]), ("good", C["good"]), ("warn", C["warn"]),
                         ("error", C["error"]), ("wake", C["wake"]), ("dim", C["dim"]), ("time", C["dim"])):
            self.log.tag_configure(tag, foreground=col)
        ttk.Label(f, text=PRIVACY_NOTE, style="Dim.TLabel", wraplength=1150, justify="left").pack(anchor="w", pady=(6, 0))

    def _append_log(self, line):
        ts, level, msg = line
        self.log.configure(state="normal")
        self.log.insert("end", ts + "  ", "time")
        self.log.insert("end", msg + "\n", level if level in ("good", "warn", "error", "wake", "dim") else "info")
        n = int(self.log.index("end-1c").split(".")[0])
        if n > 300:
            self.log.delete("1.0", f"{n - 300}.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def clear_log(self):
        self.ctl.log_lines.clear()
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def try_phrase(self, _e=None):
        t = self.try_var.get().strip()
        if not t:
            return
        im = self.ctl.intent().match(t)  # what the Smart/Whisper engines would make of it
        if im.phrase is None:
            if im.disabled:
                self.ctl.log(f'"{t}" matches "{im.disabled}", which is switched off or not set up (no keyboard '
                             "key in Elite yet), so nothing would be pressed.", "warn")
            elif im.unclear:
                c = [p for p, _ in im.candidates[:2]]
                msg = (f'could be "{c[0]}" or "{c[1]}"' if len(c) > 1 else f'is closest to "{c[0]}" but not close enough')
                self.ctl.log(f'"{t}" {msg}, so nothing would be pressed.', "warn")
            else:
                self.ctl.log(f'"{t}" doesn\'t match any command.', "dim")
            self.try_var.set("")
            return
        if normalize(im.phrase) != normalize(t):
            self.ctl.log(f'"{t}" is understood as "{im.phrase}" ({im.score:.0%} sure).', "info")
        r = self.ctl.matcher.handle(im.phrase)  # dry run: report only, no key presses
        if r.kind == "command":
            self.ctl.log(f'✓ "{r.text}" would run: {actions.summarize(r.command["actions"])}', "good")
        elif r.kind == "wake":
            self.ctl.log(f'Activation word "{r.wake_word}". Listening window is open, so type a command next.', "wake")
        elif r.kind == "asleep" and r.command:
            words = ", ".join(f'"{w}"' for w in self.ctl.matcher.allowed_words(r.command))
            self.ctl.log(f'"{r.text}" matches a command but needs an activation word first ({words}).', "warn")
        elif r.kind == "wrong_word":
            self.ctl.log(f'"{r.text}": wrong activation word ({r.detail}).', "warn")
        elif r.kind == "sleep":
            self.ctl.log("Stop phrase: listening window closed.", "info")
        else:
            self.ctl.log(f'"{r.text}" doesn\'t match any command.', "dim")
        self.try_var.set("")

    # =====================================================================
    # Profile handling
    # =====================================================================
    def load_profile_into_ui(self):
        p = self.ctl.profile
        self.profile_box["values"] = self.ctl.store.list_profiles()
        self.profile_var.set(p["name"])
        self.target_var.set(p.get("target_window", ""))
        self.refresh_words()
        self.refresh_roles()
        self.refresh_tree()
        self.select_command(None)
        self._update_misc()
        self.tab_lines.refresh()

    def _on_settings_tab(self, _e=None):
        """Opening Settings > Voice lines: show edits made on the other tabs since."""
        try:
            if self.nb.nametowidget(self.nb.select()) is self.tab_lines:
                self._flush_phrases()
                self.tab_lines.refresh()
        except (KeyError, tk.TclError):
            pass

    def on_profile_pick(self, _e=None):
        name = self.profile_var.get()
        if name and name != self.ctl.profile["name"]:
            self._flush_phrases()
            self.save_now()
            self.ctl.load_profile(name)
            self.load_profile_into_ui()

    def new_profile(self):
        name = TextPrompt(self.root, "New profile", "Profile name (e.g. the game it's for)").show()
        if name:
            self.save_now()
            self.ctl.new_profile(name)
            self.load_profile_into_ui()

    def dup_profile(self):
        self.save_now()
        p = copy.deepcopy(self.ctl.profile)
        p["name"] = self.ctl.store.unique_name(p["name"] + " copy")
        for c in p["commands"]:
            c["id"] = new_id()
        self.ctl.store.save(p)
        self.ctl.load_profile(p["name"])
        self.load_profile_into_ui()

    def rename_profile(self):
        old = self.ctl.profile["name"]
        name = TextPrompt(self.root, "Rename profile", "New name", old).show()
        if name and name != old:
            if name.lower() in (n.lower() for n in self.ctl.store.list_profiles()):
                messagebox.showerror("Rename", "A profile with that name already exists.", parent=self.root)
                return
            self.ctl.store.rename(self.ctl.profile, name)
            self.ctl.settings["last_profile"] = name
            self.ctl.save_settings()
            self.load_profile_into_ui()

    def delete_profile(self):
        names = self.ctl.store.list_profiles()
        if len(names) <= 1:
            messagebox.showinfo("Delete profile", "You need at least one profile.", parent=self.root)
            return
        name = self.ctl.profile["name"]
        if not messagebox.askyesno("Delete profile", f'Delete "{name}" and all its commands?\nThis can\'t be undone.',
                                   icon="warning", parent=self.root):
            return
        self.ctl.store.delete(name)
        self.ctl.load_profile([n for n in names if n != name][0])
        self.load_profile_into_ui()

    def open_profiles_folder(self):
        path = str(PROFILE_DIR)
        if sys.platform == "win32":
            os.startfile(path)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", path])

    def import_binds(self):
        from . import binds_import as bi
        from .dialogs import ImportDialog, ImportResults
        from .joystick import VJoy
        found, why = bi.find_active_binds()
        vj = VJoy(int(self.ctl.settings.get("vjoy_device", 1) or 1))
        opts = ImportDialog(self.root, self.ctl.settings, found, why, vj, on_teach=self.teach_vjoy).show()
        if not opts:
            return
        path = Path(opts["path"])
        s = self.ctl.settings
        s["binds_include_other"], s["binds_sync"] = opts["include_other"], opts["sync"]
        vjoy_result = None
        try:
            if opts["assign_vjoy"]:
                if bi.elite_running() and not messagebox.askyesno(
                        "Elite is running",
                        "Elite is running. It rewrites its controls file when you save controls or quit, which "
                        "would undo the new vJoy buttons.\n\nIt's safest to quit Elite first. Add the buttons anyway?",
                        icon="warning", parent=self.root):
                    return
                name, confirmed = bi.vjoy_device_name(bi.parse_binds_full(path))
                needed = bi.actions_needing_buttons(self.ctl.profile, path)
                vjoy_result = bi.assign_vjoy_buttons(path, needed, name, max_button=vj.buttons() or 32)
                vjoy_result["device"], vjoy_result["confirmed"] = name, confirmed
            rep = bi.import_into(self.ctl.profile, path, include_other=opts["include_other"])
        except Exception as e:
            messagebox.showerror("Import failed", f"Couldn't import {path.name}:\n{e}", parent=self.root)
            return
        s["binds_path"] = str(path)
        try:
            s["binds_mtime"] = path.stat().st_mtime
        except OSError:
            pass
        self.ctl.save_settings()
        self.ctl.rebuild()
        self.refresh_words()
        self.refresh_roles()
        self.refresh_tree()
        self.select_command(self.cur)
        self.save_now()
        self.ctl.log(f"Imported Elite controls from {path.name}: {bi.summary(rep)}.", "good")
        ImportResults(self.root, rep, vjoy_result).show()

    def teach_vjoy(self, parent=None):
        """Press a vJoy button while you bind it in Elite, so Elite learns how it names the vJoy device."""
        from .joystick import VJoy
        vj = VJoy(int(self.ctl.settings.get("vjoy_device", 1) or 1))
        if not vj.ready():
            messagebox.showwarning("vJoy", vj.describe(), parent=parent or self.root)
            return
        btn = vj.buttons() or 8
        if not messagebox.askokcancel(
                "Teach Elite your vJoy device",
                "1. In Elite, open Options → Controls and click the empty Secondary slot of any action you don't "
                "use.\n2. Click OK here, then switch back to Elite within 5 seconds.\n"
                f"3. VoxPilot presses vJoy button {btn} for one second and Elite records it.\n"
                "4. Save Elite's controls, quit Elite, and run Import Elite keybinds again.",
                parent=parent or self.root):
            return
        self.ctl.log(f"Pressing vJoy button {btn} in 5 seconds. Switch to Elite's controls screen now.", "wake")

        def go():
            import threading
            threading.Thread(target=lambda: vj.press(btn, 1000), daemon=True).start()
            self.ctl.log(f"Pressed vJoy button {btn}.", "good")
        self.root.after(5000, go)

    def _visible(self, c) -> bool:
        q = self.search_var.get().strip().lower()
        fw = self.filter_word.get()
        if fw not in ("All activation words", ""):
            if fw == "(no word needed)":
                if not c.get("no_activation"):
                    return False
            else:
                if c.get("no_activation") or normalize(fw) not in self.ctl.matcher.allowed_words(c):
                    return False
        if not q:
            return True
        hay = " ".join(c.get("phrases", [])) + " " + c.get("category", "") + " " + actions.summarize(c.get("actions", []))
        return q in hay.lower()

    def _word_text(self, c) -> str:
        if c.get("no_activation"):
            return "none needed"
        if self.ctl.settings["mode"] != "activation":
            return "—"
        chosen = [w for w in c.get("activation", []) if normalize(w) in self.ctl.matcher.words]
        return ", ".join(chosen) if chosen else "any"

    def refresh_tree(self):
        sel = self.cur["id"] if self.cur else None
        open_state = {iid: self.tree.item(iid, "open") for iid in self.tree.get_children("")}
        self.tree.delete(*self.tree.get_children(""))
        cmds = self.ctl.profile["commands"]
        cats: dict[str, list] = {}
        for c in cmds:
            if self._visible(c):
                cats.setdefault(c.get("category") or "General", []).append(c)
        missing = set(self.ctl.missing_words)
        for cat in sorted(cats, key=str.lower):
            cid = "cat::" + cat
            self.tree.insert("", "end", iid=cid, text=f"{cat}  ({len(cats[cat])})", tags=("cat",),
                             open=open_state.get(cid, True))
            for c in sorted(cats[cat], key=lambda c: (c.get("phrases") or [""])[0].lower()):
                tags = ()
                if not c.get("enabled", True):
                    tags = ("off",)
                elif not c.get("actions") or (missing and self._cmd_words(c) & missing):
                    tags = ("warn",)
                first = (c.get("phrases") or ["(no phrase)"])[0]
                self.tree.insert(cid, "end", iid=c["id"], text=first, tags=tags,
                                 values=(self._word_text(c), actions.summarize(c.get("actions", []))))
        if sel and self.tree.exists(sel):
            self.tree.selection_set(sel)
            self.tree.see(sel)
        en = sum(1 for c in cmds if c.get("enabled", True))
        self.count_var.set(f"{len(cmds)} commands · {en} enabled")
        cats_all = sorted({c.get("category") or "General" for c in cmds} | {"General"}, key=str.lower)
        self.cat_box["values"] = cats_all

    def _cmd_words(self, c) -> set:
        return {w for raw in c.get("phrases", []) for p in expand(raw) for w in p.split()}

    def _update_tree_row(self, c):
        if self.tree.exists(c["id"]):
            first = (c.get("phrases") or ["(no phrase)"])[0]
            self.tree.item(c["id"], text=first, values=(self._word_text(c), actions.summarize(c.get("actions", []))),
                           tags=(("off",) if not c.get("enabled", True) else ("warn",) if not c.get("actions") else ()))

    def on_tree_select(self, _e=None):
        sel = self.tree.selection()
        if not sel or sel[0].startswith("cat::"):
            return
        c = next((c for c in self.ctl.profile["commands"] if c["id"] == sel[0]), None)
        if c is not self.cur:
            self._flush_phrases()
            self.select_command(c)

    def add_command(self):
        cat = self.cur.get("category", "General") if self.cur else "General"
        c = new_command("", cat)
        c["phrases"] = []
        self.ctl.profile["commands"].append(c)
        self.cur = c
        self.search_var.set("")
        self.refresh_tree()
        self.select_command(c)
        self.phr.focus_set()
        self.schedule_save()

    def dup_command(self):
        if not self.cur:
            return
        c = copy.deepcopy(self.cur)
        c["id"] = new_id()
        c.pop("ed_bind", None)
        c.pop("ed_combo", None)
        c["phrases"] = list(c["phrases"])
        self.ctl.profile["commands"].append(c)
        self.cur = c
        self.rebuild_soon(now=True)
        self.refresh_tree()
        self.select_command(c)
        self.schedule_save()

    def delete_command(self):
        if not self.cur:
            return
        first = (self.cur.get("phrases") or ["this command"])[0]
        if not messagebox.askyesno("Delete command", f'Delete "{first}"?', parent=self.root):
            return
        self.ctl.profile["commands"].remove(self.cur)
        self.cur = None
        self.rebuild_soon(now=True)
        self.refresh_tree()
        self.select_command(None)
        self.schedule_save()

    # =====================================================================
    # Command editor
    # =====================================================================
    def select_command(self, c):
        self.cur = c
        if c is None:
            self.ed.pack_forget()
            self.empty_lbl.pack(anchor="center", expand=True)
            return
        self.empty_lbl.pack_forget()
        self.ed.pack(fill="both", expand=True)
        self._loading = True
        self.phr.delete("1.0", "end")
        self.phr.insert("1.0", "\n".join(c.get("phrases", [])))
        self.cat_var.set(c.get("category", "General"))
        self.enabled_var.set(c.get("enabled", True))
        self.no_act_var.set(c.get("no_activation", False))
        self._build_act_checks()
        self._fill_actions()
        self._load_reply()
        self._loading = False
        self._phrase_info()

    def _build_act_checks(self):
        for w in self.act_frame.winfo_children():
            w.destroy()
        self.act_vars = {}
        words = self.ctl.profile.get("activation_words", [])
        chosen = {normalize(w) for w in (self.cur or {}).get("activation", [])}
        if not words:
            ttk.Label(self.act_frame, text="This profile has no activation words. Add some in the "
                                           "Activation words tab.", style="CardDim.TLabel").pack(anchor="w")
        for w in words:
            v = tk.BooleanVar(value=normalize(w) in chosen)
            self.act_vars[w] = v
            ttk.Checkbutton(self.act_frame, text=w.title(), variable=v, style="Card.TCheckbutton",
                            command=self.on_meta_change).pack(side="left", padx=(0, 14))
        self._act_hint()

    def _act_hint(self):
        if not self.cur:
            return
        if self.ctl.settings["mode"] != "activation":
            self.act_hint.configure(text="Activation words are only used in Activation word mode "
                                         "(see the Activation words & listening tab).")
        elif self.cur.get("no_activation"):
            self.act_hint.configure(text="This command works any time, with or without a word.")
        elif not any(v.get() for v in self.act_vars.values()):
            self.act_hint.configure(text="None ticked, so any activation word works.")
        else:
            ex = next(w for w, v in self.act_vars.items() if v.get())
            first = (self.cur.get("phrases") or ["…"])[0]
            first = expand(first)[0] if expand(first) else first
            self.act_hint.configure(text=f'Say: "{ex.title()}, {first}"')

    def _fill_actions(self):
        self.act_list.delete(0, "end")
        for i, a in enumerate(self.cur.get("actions", []) if self.cur else []):
            self.act_list.insert("end", f"  {i + 1}.  {actions.describe(a)}")
        if self.cur and not self.cur.get("actions"):
            self.act_list.insert("end", "  No actions yet. Add a key press below.")
            self.act_list.itemconfigure(0, foreground=C["dim"])

    def _debounce_phrases(self):
        if self._loading:
            return
        if getattr(self, "_phr_job", None):
            self.root.after_cancel(self._phr_job)
        self._phr_job = self.root.after(350, self._flush_phrases)

    def _flush_phrases(self):
        if getattr(self, "_phr_job", None):
            self.root.after_cancel(self._phr_job)
            self._phr_job = None
        if not self.cur or self._loading:
            return
        lines = [l.strip() for l in self.phr.get("1.0", "end").splitlines() if l.strip()]
        if lines != self.cur.get("phrases"):
            self.cur["phrases"] = lines
            self.rebuild_soon(now=True)
            self._update_tree_row(self.cur)
            self._act_hint()
            self._phrase_info()
            self.schedule_save()

    def _phrase_info(self):
        if not self.cur:
            return
        all_p = [p for raw in self.cur.get("phrases", []) for p in expand(raw)]
        bits = []
        if all_p:
            shown = ", ".join(f'"{p}"' for p in all_p[:4])
            more = f" and {len(all_p) - 4} more" if len(all_p) > 4 else ""
            bits.append(f"Understands {len(all_p)} phrasing{'s' if len(all_p) != 1 else ''}: {shown}{more}")
        else:
            bits.append("Type at least one phrase.")
        pm = self.ctl.matcher.phrase_map
        dups = [p for p in all_p if pm.get(p) is not None and pm.get(p) is not self.cur]
        if dups:
            bits.append(f'⚠ Already used by another command: "{dups[0]}"')
        if self.ctl.missing_words:
            miss = sorted(self._cmd_words(self.cur) & set(self.ctl.missing_words))
            if miss:
                bits.append("⚠ Not in the speech model's vocabulary (try other words): " + ", ".join(miss))
        clash = [w for w in self.ctl.matcher.words if any(p.split()[:1] == [w] for p in all_p)]
        if clash and self.ctl.settings["mode"] == "activation":
            bits.append(f'⚠ Starts with the activation word "{clash[0]}". Leave that off the phrase.')
        self.phr_info.configure(text="\n".join(bits),
                                style="Warn.TLabel" if len(bits) > 1 else "CardDim.TLabel")
        self.phr_info.configure(background=C["panel2"])

    def on_meta_change(self):
        if self._loading or not self.cur:
            return
        self.cur["category"] = self.cat_var.get().strip() or "General"
        self.cur["enabled"] = bool(self.enabled_var.get())
        self.cur["no_activation"] = bool(self.no_act_var.get())
        self.cur["activation"] = [w for w, v in self.act_vars.items() if v.get()]
        self._act_hint()
        self.rebuild_soon(now=True)
        self.refresh_tree()
        self.schedule_save()

    # --- actions
    def _sel_action(self):
        s = self.act_list.curselection()
        if not s or not self.cur or not self.cur.get("actions"):
            return None
        return s[0]

    def _dialog_for(self, kind, action=None):
        if kind == "key":
            return KeyActionDialog(self.root, action).show()
        if kind == "joy":
            return JoyActionDialog(self.root, action).show()
        if kind == "wait":
            return WaitDialog(self.root, action).show()
        if kind == "say":
            return SayDialog(self.root, action, self.ctl.speaker).show()
        if kind == "sound":
            return SoundDialog(self.root, action).show()
        if kind == "app":
            return AppActionDialog(self.root, action).show()
        return None

    def add_action(self, kind):
        if not self.cur:
            return
        a = self._dialog_for(kind)
        if a:
            i = self._sel_action()
            acts = self.cur.setdefault("actions", [])
            pos = len(acts) if i is None else i + 1
            acts.insert(pos, a)
            self._after_action_change(pos)

    def edit_action(self):
        i = self._sel_action()
        if i is None:
            return
        old = self.cur["actions"][i]
        a = self._dialog_for(old.get("type"), old)
        if a:
            self.cur["actions"][i] = a
            self._after_action_change(i)

    def remove_action(self):
        i = self._sel_action()
        if i is None:
            return
        del self.cur["actions"][i]
        self._after_action_change(min(i, len(self.cur["actions"]) - 1))

    def move_action(self, d):
        i = self._sel_action()
        if i is None:
            return
        j = i + d
        acts = self.cur["actions"]
        if 0 <= j < len(acts):
            acts[i], acts[j] = acts[j], acts[i]
            self._after_action_change(j)

    def _after_action_change(self, sel):
        self._fill_actions()
        if sel is not None and sel >= 0 and self.cur.get("actions"):
            self.act_list.selection_set(sel)
        self._update_tree_row(self.cur)
        self.schedule_save()

    def test_command(self, delay):
        if not self.cur:
            return
        if not self.cur.get("actions"):
            self.ctl.log("This command has no actions yet.", "warn")
            return
        cmd = self.cur
        first = (cmd.get("phrases") or ["command"])[0]
        if delay:
            self.ctl.log(f'Testing "{first}" in {delay} seconds. Switch to your game now.', "wake")
        self.root.after(int(delay * 1000), lambda: (self.ctl.executor.run(cmd),
                                                    self.ctl.log(f'Ran "{first}" (test).', "good")))

    # =====================================================================
    # Activation words
    # =====================================================================
    def refresh_words(self):
        words = self.ctl.profile.get("activation_words", [])
        self.word_list.delete(0, "end")
        for w in words:
            n = sum(1 for c in self.ctl.profile["commands"]
                    if normalize(w) in [normalize(x) for x in c.get("activation", [])])
            self.word_list.insert("end", f"  {w.title()}    ·  {n} command{'s' if n != 1 else ''}")
        self.filter_box["values"] = ["All activation words"] + [w.title() for w in words] + ["(no word needed)"]
        if self.filter_word.get() not in self.filter_box["values"]:
            self.filter_word.set("All activation words")
        if self.cur:
            self._build_act_checks()

    def _valid_word(self, w, ignore=None):
        n = normalize(w)
        if not n:
            messagebox.showerror("Activation word", "Use letters only, e.g. \"computer\".", parent=self.root)
            return None
        existing = [normalize(x) for x in self.ctl.profile.get("activation_words", []) if normalize(x) != ignore]
        if n in existing:
            messagebox.showerror("Activation word", f'"{n}" is already an activation word.', parent=self.root)
            return None
        if n in self.ctl.matcher.phrase_map:
            messagebox.showerror("Activation word", f'"{n}" is already a command phrase.', parent=self.root)
            return None
        return n

    def add_word(self):
        w = TextPrompt(self.root, "Add activation word", "Activation word (e.g. Navigator)").show()
        if w and (n := self._valid_word(w)):
            self.ctl.profile.setdefault("activation_words", []).append(n)
            self.ctl.profile.setdefault("roles", {})[n] = new_role(n)
            self._words_changed()

    def rename_word(self):
        s = self.word_list.curselection()
        if not s:
            return
        words = self.ctl.profile["activation_words"]
        old = words[s[0]]
        w = TextPrompt(self.root, "Rename activation word", "New word", old).show()
        if not w:
            return
        n = self._valid_word(w, ignore=normalize(old))
        if not n:
            return
        words[s[0]] = n
        roles = self.ctl.profile.setdefault("roles", {})
        roles[n] = roles.pop(old, None) or new_role(n)
        for c in self.ctl.profile["commands"]:
            c["activation"] = [n if normalize(x) == normalize(old) else x for x in c.get("activation", [])]
        self._words_changed()

    def remove_word(self):
        s = self.word_list.curselection()
        if not s:
            return
        words = self.ctl.profile["activation_words"]
        old = words[s[0]]
        used = [c for c in self.ctl.profile["commands"] if normalize(old) in [normalize(x) for x in c.get("activation", [])]]
        if used and not messagebox.askyesno(
                "Remove activation word",
                f'{len(used)} commands use "{old}". After removing it, they\'ll respond to any activation word '
                "(unless they have another one ticked). Remove it?", parent=self.root):
            return
        del words[s[0]]
        for c in used:
            c["activation"] = [x for x in c["activation"] if normalize(x) != normalize(old)]
        self._words_changed()

    def _words_changed(self):
        self.ctl.ensure_roles()
        self.refresh_roles()
        self.rebuild_soon(now=True)
        self.refresh_words()
        self.refresh_tree()
        self.schedule_save()

    def on_target_change(self):
        self.ctl.profile["target_window"] = self.target_var.get().strip()
        self.schedule_save()

    def pick_window(self):
        self.ctl.log("Switch to the game window. Its title will be captured in 5 seconds.", "wake")

        def grab():
            title = keys.foreground_window_title()
            if title and "VoxPilot" not in title:
                self.target_var.set(title.split(" (")[0] if "Elite - Dangerous" in title else title)
                self.on_target_change()
                self.ctl.log(f'Keys will only be pressed while "{self.target_var.get()}" is active.', "good")
            else:
                self.ctl.log("Couldn't read another window's title. Type it in instead.", "warn")
        self.root.after(5000, grab)

    # =====================================================================
    # Settings
    # =====================================================================
    def _debounce(self, fn, ms=300):
        if not getattr(self, "_ready", False):
            return  # ignore widget callbacks fired while the window is being built
        jobs = self.__dict__.setdefault("_deb_jobs", {})
        key = fn.__name__
        if jobs.get(key):
            self.root.after_cancel(jobs[key])
        jobs[key] = self.root.after(ms, fn)

    def on_settings_change(self):
        s = self.ctl.settings
        s["mode"] = self.mode_var.get()
        s["window_seconds"] = round(float(self.win_var.get()))
        s["continuous"] = bool(self.cont_var.get())
        s["sleep_phrase"] = self.sleep_var.get().strip()
        s["ack"] = self.ack_var.get()
        try:
            s["prompt_after"] = max(0.0, float(self.prompt_var.get()))
        except (tk.TclError, ValueError):
            pass
        s["say_timeout"] = bool(self.say_timeout_var.get())
        s["min_confidence"] = round(float(self.conf_var.get())) / 100
        s["start_listening_on_launch"] = bool(self.launch_var.get())
        self.ctl.save_settings()
        self.rebuild_soon(now=True)
        self.refresh_tree()
        if self.cur:
            self._act_hint()
        self._update_misc()

    def on_rate_change(self):
        self.ctl.settings["voice_rate"] = int(self.rate_var.get())
        self.ctl.speaker.rate = int(self.rate_var.get())
        self.ctl.save_settings()

    # =====================================================================
    # Hotkeys tab
    # =====================================================================
    def _hotkeys_tab(self):
        from . import hotkeys
        from .dialogs import KeyCapture
        f = ttk.Frame(self.tab_keys, style="Panel.TFrame", padding=16)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Hotkeys", style="PanelH3.TLabel").pack(anchor="w")
        ttk.Label(f, text="These work wherever you are, Elite included. The key still reaches the game too, so "
                          "pick a combination you haven't bound in Elite.",
                  style="PanelDim.TLabel", wraplength=900, justify="left").pack(anchor="w", pady=(2, 8))
        self.hotkey_caps = {}
        for name, (title, what, _default) in hotkeys.HOTKEYS.items():
            card = ttk.Frame(f, style="Card.TFrame", padding=(12, 8))
            card.pack(fill="x", pady=4)
            head = ttk.Frame(card, style="Card.TFrame")
            head.pack(fill="x")
            ttk.Label(head, text=title, style="Card.TLabel", font=UF(11, True)).pack(side="left")
            ttk.Label(head, text=what, style="CardDim.TLabel").pack(side="left", padx=10)
            row = ttk.Frame(card, style="Card.TFrame")
            row.pack(fill="x", pady=(6, 0))
            c = hotkeys.combo(self.ctl.settings, name)
            cap = KeyCapture(row, c["key"] if c else None, c["mods"] if c else [], allow_mouse=False,
                             allow_mods=True, on_change=lambda k, m, n=name: self._set_hotkey(n, k, m))
            cap.pack(side="left")
            # while you're choosing a key, the hotkey itself does nothing
            cap.box.bind("<FocusIn>", lambda e: setattr(self.ctl.hotkeys, "paused", True), add="+")
            cap.box.bind("<FocusOut>", lambda e: setattr(self.ctl.hotkeys, "paused", False), add="+")
            ttk.Button(row, text="Turn off", style="Small.TButton",
                       command=lambda n=name: self._set_hotkey(n, None, [], refresh=True)).pack(side="left",
                                                                                              padx=10, anchor="n")
            ttk.Button(row, text="Default", style="Small.TButton",
                       command=lambda n=name: self._set_hotkey(n, hotkeys.HOTKEYS[n][2]["key"],
                                                               hotkeys.HOTKEYS[n][2]["mods"], refresh=True)
                       ).pack(side="left", anchor="n")
            self.hotkey_caps[name] = cap

        card = ttk.Frame(f, style="Card.TFrame", padding=(12, 8))
        card.pack(fill="x", pady=4)
        head = ttk.Frame(card, style="Card.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="Push-to-talk", style="Card.TLabel", font=UF(11, True)).pack(side="left")
        ttk.Label(head, text="Hold it while you speak (when listening is set to Push-to-talk).",
                  style="CardDim.TLabel").pack(side="left", padx=10)
        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill="x", pady=(6, 0))
        self.ptt_keys_lbl = ttk.Label(row, text="Key: " + keys.label(self.ctl.settings.get("ptt_key", "Mouse4")),
                                      style="Card.TLabel")
        self.ptt_keys_lbl.pack(side="left")
        ttk.Button(row, text="Change key…", style="Small.TButton", command=self.pick_ptt).pack(side="left", padx=8)

        for title, rows in (("In VoxPilot's window", hotkeys.APP_SHORTCUTS),
                            ("Keys VoxPilot presses itself (leave them unbound in Elite)", hotkeys.SENT_KEYS)):
            ttk.Label(f, text=title, style="PanelH3.TLabel").pack(anchor="w", pady=(12, 2))
            for k, what in rows:
                r = ttk.Frame(f, style="Panel.TFrame")
                r.pack(fill="x")
                ttk.Label(r, text=k, style="Panel.TLabel", width=18).pack(side="left")
                ttk.Label(r, text=what, style="PanelDim.TLabel").pack(side="left")

    # =====================================================================
    # Community data tab (EDDN)
    # =====================================================================
    def _eddn_tab(self):
        f = ttk.Frame(self.tab_eddn, style="Panel.TFrame", padding=16)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Community data (EDDN)", style="PanelH3.TLabel").pack(anchor="w")
        self.eddn_var = tk.BooleanVar(value=bool(self.ctl.settings.get("eddn", True)))
        ttk.Checkbutton(f, text="Send exploration and station data to EDDN while VoxPilot is running",
                        variable=self.eddn_var, style="Panel.TCheckbutton",
                        command=self._eddn_changed).pack(anchor="w", pady=(6, 4))
        ttk.Label(f, text="EDDN is the relay Spansh, EDSM, Inara and the other community sites get their data from "
                          "(ED Market Connector sends to it too). VoxPilot sends what Elite writes in its journal "
                          "while you play: jumps, FSS and probe scans, body signals, Codex entries, settlements and "
                          "dockings, with what EDDN's rules forbid taken out (fines, fuel, where you are on a planet). "
                          "Your commander name goes as the uploader (EDDN hides it before passing anything on). Your "
                          "voice and what you say are never sent. Only new lines are sent, nothing from before "
                          "VoxPilot started. If you also run ED Market Connector or EDDiscovery with EDDN on, turn one "
                          "of them off so nothing is sent twice.",
                  style="PanelDim.TLabel", wraplength=900, justify="left").pack(anchor="w")
        self.eddn_status = ttk.Label(f, text="", style="Panel.TLabel")
        self.eddn_status.pack(anchor="w", pady=(10, 0))

    def toggle_helpers(self):
        """Ctrl+F11: VoxPilot (every tool) as a panel over the game, or back to its own window."""
        from .overlay import HelpersMode
        if getattr(self, "helpers", None) is None:
            root = self.root.winfo_toplevel()
            before = getattr(self.shell, "nav", None) if self.shell is not None else None
            self.helpers = HelpersMode(root, self.ctl, before=before)
        self.helpers.toggle()
        self.ctl.log("In-game overlay: " + ("helpers up. Ctrl+F11 to go back to the game." if self.helpers.active
                                            else "back to the game."), "dim")

    # =====================================================================
    # In-game overlay tab
    # =====================================================================
    def _overlay_tab(self):
        from . import overlay as ov
        o = ov.settings(self.ctl.settings)
        f = ttk.Frame(self.tab_overlay, style="Panel.TFrame", padding=16)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="In-game overlay", style="PanelH3.TLabel").pack(anchor="w")
        ttk.Label(f, text="See-through HUD text over Elite: whether VoxPilot is listening (and who's awake, or your "
                          "push-to-talk key), the command it just ran and what the crew said back, fading after a "
                          "few seconds. Clicks go straight through it to the game. Elite has to be in Borderless or "
                          "Windowed mode (Options > Graphics > Display): exclusive Fullscreen draws over it.",
                  style="PanelDim.TLabel", wraplength=900, justify="left").pack(anchor="w", pady=(2, 8))
        self.ov_vars = {}

        def save(*_):
            new = {}
            for k, var in self.ov_vars.items():
                v = var.get()
                if k in ("size", "seconds", "offset_x", "offset_y"):
                    try:
                        v = int(float(v))
                    except (TypeError, ValueError):
                        v = ov.DEFAULTS[k]
                elif k in ("opacity", "panel_opacity"):
                    try:
                        v = max(0.2 if k == "opacity" else 0.5, min(1.0, float(v)))
                    except (TypeError, ValueError):
                        v = ov.DEFAULTS[k]
                new[k] = v
            keep = dict(self.ctl.settings.get("overlay") or {})
            keep.update(new)                               # keeps where the helpers panel is, the live info…
            self.ctl.settings["overlay"] = keep
            if getattr(self, "overlay", None) is not None:
                self.overlay._last = None                  # redraw (its color may have changed)
            self.ctl.save_settings()

        def check(key, text, parent):
            v = tk.BooleanVar(value=bool(o[key]))
            self.ov_vars[key] = v
            ttk.Checkbutton(parent, text=text, variable=v, style="Panel.TCheckbutton",
                            command=save).pack(anchor="w", pady=1)
        check("on", "Show the HUD text over the game", f)
        check("elite_only", "Only while Elite is the window in front", f)
        ttk.Label(f, text="Show", style="PanelH3.TLabel").pack(anchor="w", pady=(10, 2))
        check("status", "Listening status (who's awake, push-to-talk)", f)
        check("commands", "Commands as they run", f)
        check("replies", "What the crew says", f)
        check("match_hud", "Color it like your ship's HUD (Elite's own color setting and your ship's HUD theme)", f)
        ttk.Label(f, text="Live information (exobiology sample distance, net profit, fuel, route…): pick it on the "
                          "Overlay info tab.", style="PanelDim.TLabel").pack(anchor="w", pady=(2, 0))
        ttk.Label(f, text="Look", style="PanelH3.TLabel").pack(anchor="w", pady=(10, 2))
        row = ttk.Frame(f, style="Panel.TFrame")
        row.pack(anchor="w")
        ttk.Label(row, text="Where", style="Panel.TLabel").pack(side="left")
        cv = tk.StringVar(value=o["corner"] if o["corner"] in ov.CORNERS else ov.DEFAULTS["corner"])
        self.ov_vars["corner"] = cv
        cb = ttk.Combobox(row, textvariable=cv, values=ov.CORNERS, state="readonly", width=14)
        cb.pack(side="left", padx=(6, 16))
        cb.bind("<<ComboboxSelected>>", save)
        for key, label, lo, hi, inc, w in (("size", "Text size", 8, 28, 1, 4), ("opacity", "Opacity", 0.2, 1.0, 0.1, 4),
                                          ("seconds", "Fade after (s)", 2, 30, 1, 4),
                                          ("offset_x", "From the side (px)", 0, 2000, 10, 5),
                                          ("offset_y", "From the top/bottom (px)", 0, 2000, 10, 5)):
            ttk.Label(row, text=label, style="Panel.TLabel").pack(side="left")
            var = tk.StringVar(value=str(o[key]))
            self.ov_vars[key] = var
            sp = ttk.Spinbox(row, from_=lo, to=hi, increment=inc, textvariable=var, width=w, command=save)
            sp.pack(side="left", padx=(6, 14))
            sp.bind("<FocusOut>", save)
            sp.bind("<Return>", save)
        ttk.Label(f, text="Ctrl+F11 (from anywhere, Elite included) puts VoxPilot over the game with all its helpers, "
                          "ready for the mouse; drag its orange bar to move it and the bottom-right corner to resize "
                          "it. While it's up you can also drag the HUD text where you want it. Ctrl+F11 again puts "
                          "it away and hands the game back the controls. (Change the key on the Hotkeys tab.)",
                  style="PanelDim.TLabel", wraplength=900, justify="left").pack(anchor="w", pady=(10, 0))
        row2 = ttk.Frame(f, style="Panel.TFrame")
        row2.pack(anchor="w", pady=(6, 0))
        ttk.Label(row2, text="Helpers panel opacity", style="Panel.TLabel").pack(side="left")
        pv = tk.StringVar(value=str(o["panel_opacity"]))
        self.ov_vars["panel_opacity"] = pv
        sp = ttk.Spinbox(row2, from_=0.5, to=1.0, increment=0.02, textvariable=pv, width=5, command=save)
        sp.pack(side="left", padx=(6, 14))
        sp.bind("<FocusOut>", save)
        ttk.Button(row2, text="Open the overlay now", style="Small.TButton",
                   command=self.toggle_helpers).pack(side="left")
        self._vr_section(f)

    def _vr_section(self, f):
        """The overlay as a floating screen in VR (SteamVR)."""
        from . import vroverlay as vro
        v = vro.settings(self.ctl.settings)
        ttk.Label(f, text="In VR", style="PanelH3.TLabel").pack(anchor="w", pady=(16, 0))
        ttk.Label(f, text="Playing Elite in VR through SteamVR? The same HUD text and Overlay info float on a "
                          "screen you place in the cockpit. Look where you want it and hold still, and it stays "
                          "there (in Elite's seated space, so it moves with the cockpit when you re-center). By "
                          "voice: \"Computer, move the screen\", \"…screen closer / further / bigger / smaller\", "
                          "\"…hide / show the screen\", \"…reset the screen\". VoxPilot never starts SteamVR; "
                          "if Elite runs on the Oculus/Meta runtime instead, the screen can't show.",
                  style="PanelDim.TLabel", wraplength=900, justify="left").pack(anchor="w", pady=(2, 6))
        row = ttk.Frame(f, style="Panel.TFrame")
        row.pack(anchor="w")
        self.vr_on = tk.BooleanVar(value=bool(v["on"]))

        def toggle():
            vro.update_setting(self.ctl, on=bool(self.vr_on.get()))
        ttk.Checkbutton(row, text="Show the overlay in VR", variable=self.vr_on, command=toggle,
                        style="Panel.TCheckbutton").pack(side="left")
        self.vr_elite_only = tk.BooleanVar(value=bool(v["elite_only"]))
        ttk.Checkbutton(row, text="Only while Elite is the VR game", variable=self.vr_elite_only,
                        command=lambda: vro.update_setting(self.ctl, elite_only=bool(self.vr_elite_only.get())),
                        style="Panel.TCheckbutton").pack(side="left", padx=(14, 0))
        row = ttk.Frame(f, style="Panel.TFrame")
        row.pack(anchor="w", pady=(6, 0))
        for text, cmd in (("Place it where I'm looking", "place"), ("Closer", "closer"), ("Further", "further"),
                          ("Bigger", "bigger"), ("Smaller", "smaller"), ("Reset", "reset")):
            ttk.Button(row, text=text, style="Small.TButton",
                       command=lambda c=cmd: self.ctl.vr.command(c)).pack(side="left", padx=(0, 6))
        ttk.Label(row, text="Backdrop", style="Panel.TLabel").pack(side="left", padx=(8, 4))
        bv = tk.StringVar(value=str(v["backdrop"]))

        def backdrop(*_):
            try:
                vro.update_setting(self.ctl, backdrop=max(0.0, min(1.0, float(bv.get()))))
            except (TypeError, ValueError):
                pass
        sp = ttk.Spinbox(row, from_=0.0, to=1.0, increment=0.05, textvariable=bv, width=5, command=backdrop)
        sp.pack(side="left")
        sp.bind("<FocusOut>", backdrop)
        sp.bind("<Return>", backdrop)
        self.vr_status = ttk.Label(f, text="", style="PanelDim.TLabel")
        self.vr_status.pack(anchor="w", pady=(6, 0))

        def tick():
            try:
                if not self.vr_status.winfo_exists():
                    return
                self.vr_status.configure(text="Status: " + self.ctl.vr.status())
                self.vr_on.set(bool(vro.settings(self.ctl.settings)["on"]))
            except Exception:
                return
            self.vr_status.after(1000, tick)
        tick()

    def _match_hud_changed(self):
        self.ctl.settings["match_hud"] = bool(self.match_hud_var.get())
        self.ctl.save_settings()
        self._ship_colours(force=True)

    def _ship_colours(self, force: bool = False):
        """Keep VoxPilot (and the in-game overlay) in your ship's HUD color: checked every couple of seconds,
        worked out again when the ship, the HUD themes or Elite's color file change."""
        from . import overlay as ov
        from . import shipcolours as sc
        s = self.ctl.settings
        app = bool(s.get("match_hud", True))
        hud = bool(ov.settings(s).get("match_hud", True))
        before = sc.CURRENT["primary"]
        try:
            if app or hud:
                sc.detect(self.ctl.current_ship(), force=force)
        except Exception as e:
            if not getattr(self, "_colour_err", False):
                self._colour_err = True
                self.ctl.log(f"Couldn't read your HUD color: {e}", "dim")
            return
        if sc.CURRENT["primary"] != before and getattr(self, "overlay", None) is not None:
            self.overlay._last = None                     # redraw the HUD text in the new color
        if hasattr(self, "match_hud_lbl"):
            self.match_hud_lbl.configure(text=sc.summary() if app else "Off: VoxPilot stays HUD orange.")
        if sc.RECOLOURER.set_primary(sc.CURRENT["primary"] if app else None):
            self._restyle()
            if getattr(self, "overlay", None) is not None:
                self.overlay._last = None

    def _restyle(self):
        """Put the new palette on everything already on screen."""
        from . import shipcolours as sc
        from .theme import C
        root = self.root if isinstance(self.root, tk.Tk) else self.root._root()
        style = ttk.Style(root)
        sc.RECOLOURER.restyle(style)
        try:
            root.option_add("*TCombobox*Listbox.background", C["field"])
            root.option_add("*TCombobox*Listbox.foreground", C["text"])
            root.option_add("*TCombobox*Listbox.selectBackground", C["select"])
        except tk.TclError:
            pass
        sc.RECOLOURER.walk(root)

    def _overlay_info_tab(self):
        """Settings > Overlay info: which live information the in-game overlay keeps on show (any number)."""
        from . import overlay as ov
        f = ttk.Frame(self.tab_ovinfo, style="Panel.TFrame", padding=16)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Overlay info", style="PanelH3.TLabel").pack(anchor="w")
        ttk.Label(f, text="Live information to keep on show in the in-game overlay, under the listening status. Tick as "
                          "many as you like; each line only shows when there's something to say (the sample "
                          "distance while you're sampling, the route while you have one plotted, and so on). The "
                          "overlay itself is switched on and placed on the In-game overlay tab.",
                  style="PanelDim.TLabel", wraplength=900, justify="left").pack(anchor="w", pady=(2, 8))
        picked = set(ov.info_keys(ov.settings(self.ctl.settings)))
        self.ovinfo_vars = {}

        def save(*_):
            o = dict(self.ctl.settings.get("overlay") or {})
            o["info"] = [k for k in ov.INFO_KEYS if self.ovinfo_vars[k].get()]
            o["samples"] = "samples" in o["info"]
            self.ctl.settings["overlay"] = o
            self.ctl.save_settings()
            preview()
        cols = ttk.Frame(f, style="Panel.TFrame")
        cols.pack(anchor="w", fill="x")
        groups = []
        for key, group, name, what in ov.INFO:
            if not groups or groups[-1][0] != group:
                groups.append((group, []))
            groups[-1][1].append((key, name, what))
        columns = [ttk.Frame(cols, style="Panel.TFrame") for _ in range(2)]
        for i, c in enumerate(columns):
            c.pack(side="left", anchor="n", fill="x", expand=True, padx=(0, 24 if i == 0 else 0))
        half = (len(ov.INFO) + 1) // 2
        n = 0
        for group, items in groups:
            col = columns[0 if n < half else 1]
            n += len(items)
            ttk.Label(col, text=group, style="PanelH3.TLabel").pack(anchor="w", pady=(8, 2))
            for key, name, what in items:
                v = tk.BooleanVar(value=key in picked)
                self.ovinfo_vars[key] = v
                ttk.Checkbutton(col, text=name, variable=v, style="Panel.TCheckbutton", command=save).pack(anchor="w")
                ttk.Label(col, text=what, style="PanelDim.TLabel", wraplength=420, justify="left").pack(
                    anchor="w", padx=(24, 0))
        row = ttk.Frame(f, style="Panel.TFrame")
        row.pack(anchor="w", pady=(12, 0))
        ttk.Button(row, text="Tick all", style="Small.TButton",
                   command=lambda: ([v.set(True) for v in self.ovinfo_vars.values()], save())).pack(side="left")
        ttk.Button(row, text="Untick all", style="Small.TButton",
                   command=lambda: ([v.set(False) for v in self.ovinfo_vars.values()], save())).pack(
            side="left", padx=6)
        ttk.Label(f, text="Showing now", style="PanelH3.TLabel").pack(anchor="w", pady=(12, 2))
        self.ovinfo_preview = ttk.Label(f, text="", style="Panel.TLabel", justify="left")
        self.ovinfo_preview.pack(anchor="w")

        def preview():
            o = dict(ov.settings(self.ctl.settings))
            o["info"] = [k for k in ov.INFO_KEYS if self.ovinfo_vars[k].get()]
            rows = ov.info_lines(self.ctl, o)
            if rows:
                txt = "\n".join(t for _k, t in rows)
            elif o["info"]:
                txt = "Nothing to show right now: lines appear as soon as there's something to say."
            else:
                txt = "Nothing ticked."
            self.ovinfo_preview.configure(text=txt)

        def tick():
            try:
                if self.tab_ovinfo.winfo_ismapped():
                    preview()
            except tk.TclError:
                return
            self.tab_ovinfo.after(2000, tick)
        preview()
        self.tab_ovinfo.after(2000, tick)

    def _eddn_changed(self):
        self.ctl.settings["eddn"] = bool(self.eddn_var.get())
        self.ctl.save_settings()
        self.ctl.log("Community data: " + ("sending to EDDN." if self.eddn_var.get() else "not sending to EDDN."),
                     "dim")

    def _eddn_refresh(self):
        lbl = getattr(self, "eddn_status", None)
        snd = getattr(self.ctl, "eddn", None)
        if lbl is None:
            return
        if not self.ctl.settings.get("eddn", True):
            txt = "Off."
        elif snd is None:
            txt = "Waiting for Elite's journal."
        else:
            st = snd.state
            if not st.cmdr or not st.gameversion:
                txt = "Waiting for Elite to start a game."
            elif not st.live:
                txt = f"Not sending: game version {st.gameversion} is the legacy galaxy."
            else:
                txt = f"Sent this session: {snd.sent} message{'s' if snd.sent != 1 else ''}."
                if snd.dropped:
                    txt += f" Not accepted: {snd.dropped}."
                if snd.last_error:
                    txt += f" Last problem: {snd.last_error}."
        lbl.configure(text=txt)

    def _set_hotkey(self, name, key, mods, refresh=False):
        from . import hotkeys
        hotkeys.set_combo(self.ctl.settings, name, key, mods)
        self.ctl.save_settings()
        if refresh and name in self.hotkey_caps:
            cap = self.hotkey_caps[name]
            cap.key, cap.mods = key, list(mods)
            cap._render()
        self.ctl.log(f"Hotkey for {hotkeys.HOTKEYS[name][0].lower()}: "
                     f"{hotkeys.describe(hotkeys.combo(self.ctl.settings, name))}.", "dim")

    def _hotkey(self, name):
        from . import hotkeys
        if name == "overlay":
            self.toggle_helpers()
            return
        if name == "vr_place":
            self.ctl.vr.command("place")
            self.ctl.log("VR screen: look where you want it and hold still.", "dim")
            return
        if name == "listen":
            self.ctl.log(f"{hotkeys.describe(hotkeys.combo(self.ctl.settings, name))}: "
                         + ("stop listening." if self.ctl.listening else "start listening."), "dim")
            self.toggle_listening()

    def pick_ptt(self):
        k = PttDialog(self.root, self.ctl.settings.get("ptt_key")).show()
        if k:
            self.ctl.settings["ptt_key"] = k
            self.mode_var.set("ptt")
            self.on_settings_change()

    def refresh_mics(self):
        self.mics = [(None, "System default microphone")] + list_microphones()
        self.mic_box["values"] = [m[1] for m in self.mics]
        cur = self.ctl.settings.get("device")
        idx = next((i for i, m in enumerate(self.mics) if m[0] == cur), 0)
        self.mic_box.current(idx)

    def on_mic_change(self):
        i = self.mic_box.current()
        if i < 0:
            return
        self.ctl.settings["device"] = self.mics[i][0]
        self.ctl.save_settings()
        self._restart_if_listening()

    def pick_model(self):
        d = filedialog.askdirectory(parent=self.root, title="Choose a Vosk model folder")
        if d:
            self.ctl.settings["model_path"] = d
            self.ctl.save_settings()
            self._update_misc()
            self._restart_if_listening()

    def _restart_if_listening(self):
        if self.ctl.listening:
            self.ctl.stop_listening()
            self.root.after(300, self.ctl.start_listening)

    def _update_misc(self):
        m = find_model(self.ctl.settings)
        self.model_lbl.configure(text=m.name if m else f"Not installed. Run {SETUP}")
        self.ptt_lbl.configure(text="Key: " + keys.label(self.ctl.settings.get("ptt_key", "Mouse4")))
        if getattr(self, "ptt_keys_lbl", None) is not None:
            self.ptt_keys_lbl.configure(text="Key: " + keys.label(self.ctl.settings.get("ptt_key", "Mouse4")))
        if self.ctl.missing_words:
            self.vocab_lbl.configure(text="⚠ These words aren't in the speech model's vocabulary, so phrases using "
                                          "them are skipped: " + ", ".join(self.ctl.missing_words))
        else:
            self.vocab_lbl.configure(text="")

    # =====================================================================
    # Saving / rebuilding
    # =====================================================================
    def rebuild_soon(self, now=False):
        if self._rebuild_job:
            self.root.after_cancel(self._rebuild_job)
            self._rebuild_job = None
        if now:
            self.ctl.rebuild()
        else:
            self._rebuild_job = self.root.after(300, self.ctl.rebuild)

    def schedule_save(self):
        if self._save_job:
            self.root.after_cancel(self._save_job)
        self._save_job = self.root.after(800, self.save_now)

    def save_now(self):
        if self._save_job:
            self.root.after_cancel(self._save_job)
            self._save_job = None
        self.ctl.save_profile()

    # =====================================================================
    # Listening + timer
    # =====================================================================
    def toggle_listening(self):
        self._flush_phrases()
        if self.ctl.listening:
            self.ctl.stop_listening()
        else:
            self.ctl.start_listening()
        self._refresh_status()

    def _refresh_status(self):
        label, kind = self.ctl.status()
        colors = {"off": (C["panel2"], C["dim"]), "idle": ("#2a3348", C["wake"]),
                  "awake": (C["good"], "#06140c")}
        bg, fg = colors[kind]
        self.pill.configure(text=label, bg=bg, fg=fg)
        if self.ctl.listening:
            self.listen_btn.configure(text="■  Stop listening", style="Stop.TButton")
        else:
            self.listen_btn.configure(text="▶  Start listening", style="Big.TButton")
            self.meter.coords(self.meter_bar, 0, 0, 0, 10)

    def tick(self):
        missing_before = list(self.ctl.missing_words)
        try:
            if getattr(self, "overlay", None) is None:
                from .overlay import Overlay
                self.overlay = Overlay(self.root, self.ctl, self.ctl.overlay_notes)
            self.overlay.update()
        except Exception as e:                       # the overlay must never stop the app
            if not getattr(self, "_overlay_err", False):
                self._overlay_err = True
                self.ctl.log(f"In-game overlay error: {e}", "dim")
        self._tick_n = getattr(self, "_tick_n", 0) + 1
        if self._tick_n % 20 == 0:
            self._eddn_refresh()
        if self._tick_n % 25 == 1:
            self._ship_colours()
        for kind, data in self.ctl.poll():
            if self.shell is not None:
                try:
                    self.shell.on_event(kind, data)
                except Exception as e:
                    self.ctl.log(f"Display error: {e}", "dim")
            if kind == "log":
                self._append_log(data)
            elif kind == "level":
                w = int(120 * data)
                self.meter.coords(self.meter_bar, 0, 0, w, 10)
                self.meter.itemconfigure(self.meter_bar, fill=C["good"] if data < 0.85 else C["warn"])
            elif kind == "voicegen":
                done, total, msg = data if isinstance(data, tuple) else (0, 0, "")
                self.gen_lbl.configure(text=(f"{done}/{total}  {msg}" if total and done < total else msg))
                if not self.ctl.generating:
                    self.gen_btn.configure(state="normal")
                    self._update_voice_stats()
            elif kind == "voices":
                self._voices_loaded(data)
            elif kind == "free_voices":
                self._free_voices_loaded(data)
            elif kind == "app":
                self.do_app_action(data)
            elif kind == "crew":
                self._crew_event(data)
            elif kind == "hotkey":
                self._hotkey(data)
            elif kind == "overlay_moved" and getattr(self, "ov_vars", None):
                from .overlay import settings as ov_settings
                o = ov_settings(self.ctl.settings)
                for k in ("corner", "offset_x", "offset_y"):
                    self.ov_vars[k].set(str(o[k]))
            elif kind == "engines":
                self.refresh_engines()
            elif kind == "gpu_done":
                self.gpu_btn.configure(state="normal", text="Reinstall GPU support" if data else "Install GPU support")
                if data:
                    self._restart_if_listening()
            elif kind == "update":
                self._update_result(data)
            elif kind == "update_progress":
                self.upd_lbl.configure(text=data)
            elif kind == "update_done":
                self._update_done(data)
            elif kind == "partial":
                self.heard_var.set("hearing: " + data)
                if self._partial_clear:
                    self.root.after_cancel(self._partial_clear)
                self._partial_clear = self.root.after(1500, lambda: self.heard_var.set(""))
        if self.ctl.missing_words != missing_before:
            self._update_misc()
            self.refresh_tree()
            self._phrase_info()
        self._refresh_status()
        if getattr(self, "test_var", None) is not None and self.test_var.get() != self.ctl.test_mode:
            self.test_var.set(self.ctl.test_mode)
        now = __import__("time").monotonic()
        if now - getattr(self, "_last_sync", 0) > 10:
            self._last_sync = now
            if self.ctl.check_binds_sync():
                self.refresh_words()
                self.refresh_tree()
                self.select_command(self.cur)
        for b in (self.board, self.board_view):
            if b is not None:
                b.tick(self.ctl.matcher.seconds_left(), self.ctl.matcher.window_seconds)
        self.root.after(80, self.tick)

    # =====================================================================
    # Crew board
    # =====================================================================
    def toggle_board(self):
        from .crewboard import CrewBoard
        if self.board is not None:
            self.board.close()
            return
        self.board = CrewBoard(self._toplevel_master(), self.ctl, on_close=self._board_closed)
        self.board.set_listening(self.ctl.listening)
        self.ctl.settings["crew_open"] = True
        self.ctl.save_settings()
        self.board_btn.configure(text="▣ Close crew board window" if self.shell else "▣ Hide crew board")

    def _board_closed(self):
        self.board = None
        if getattr(self, "_closing", False):
            return
        self.ctl.settings["crew_open"] = False
        self.ctl.save_settings()
        self.board_btn.configure(text="▣ Pop out crew board" if self.shell else "▣ Crew board")

    def _crew_event(self, data):
        kind = data[0]
        for b in (self.board, self.board_view):
            if b is None:
                continue
            if kind == "wake":
                b.on_wake(data[1])
            elif kind == "prompt":
                b.on_prompt(data[1])
            elif kind == "command":
                b.on_command(data[1], data[2])
            elif kind == "idle":
                b.on_idle()
            elif kind == "listening":
                b.set_listening(data[1])

    # =====================================================================
    # Station finder & HUD color
    # =====================================================================
    def open_finder(self):
        if self.shell is not None:
            self.shell.show("finder")

    def open_hud_editor(self):
        if self.shell is not None:
            self.shell.show("hud")
            return
        from .hudeditor import HudPage
        win = tk.Toplevel(self.root)
        win.title("VoxPilot · Ship HUD color")
        win.configure(bg=C["bg"])
        from .popups import popup
        popup(win, self.root, 1120, 680)
        HudPage(win, log=self.ctl.log, current_ship=self.ctl.current_ship).pack(fill="both", expand=True)

    def do_app_action(self, name: str):
        """VoxPilot actions from voice commands."""
        if name == "crew_board_open":
            if self.shell is not None:            # switch to the Crew board tab
                self.shell.show("board", bring_up=True)
            elif self.board is None:              # classic window: the board's own window
                self.toggle_board()
        elif name == "crew_board_close":
            if self.shell is not None and self.shell.current == "board":
                self.shell.back()
            if self.board is not None:            # and the pop-out window, if it's open
                self.board.close()
        elif name == "finder_open":
            if self.shell is not None:
                self.shell.show("finder", bring_up=True)
        elif name == "riches_open":
            if self.shell is not None:
                self.shell.show("riches", bring_up=True)

    def _toplevel_master(self):
        return self.shell.root if self.shell is not None else self.root

    def show(self):
        if self.shell is not None:
            self.shell.show("voice")

    def _destroy_all(self):
        (self.shell.root if self.shell is not None else self.root).destroy()

    def on_close(self):
        self.quit_all()

    def uninstall_app(self):
        """Open the uninstaller in its own window (it asks before each step), then close VoxPilot so its files
        can be removed. Windows: uninstall.bat. Steam Deck / Linux: steamdeck/uninstall.sh in a terminal."""
        from .profiles import APP_DIR
        if not messagebox.askyesno(
                "Uninstall VoxPilot",
                "This removes VoxPilot completely: the program, its downloaded packages and speech models, your "
                "profiles, settings and voice clips, and everything it changed in Elite (its HUD mod, HUD color "
                "and the vJoy buttons it added).\n\nVoxPilot closes and the uninstaller opens, asking before each "
                "step. Continue?", icon="warning", parent=self.root):
            return
        try:
            if sys.platform == "win32":
                subprocess.Popen(["cmd", "/c", "start", "Uninstall VoxPilot", "cmd", "/c",
                                  str(APP_DIR / "uninstall.bat")], cwd=os.environ.get("TEMP", str(APP_DIR)),
                                 creationflags=0x08000000)
            else:
                import shutil
                script = str(APP_DIR / "steamdeck" / "uninstall.sh")
                term = next((t for t in ("konsole", "x-terminal-emulator", "gnome-terminal", "xfce4-terminal",
                                         "xterm") if shutil.which(t)), None)
                if not term:
                    messagebox.showinfo("Uninstall VoxPilot", f"Open a terminal and run:\n\nbash {script}",
                                        parent=self.root)
                    return
                args = [term, "--", "bash", script] if term == "gnome-terminal" else [term, "-e", "bash", script]
                subprocess.Popen(args, cwd="/tmp", start_new_session=True)
        except Exception as e:
            messagebox.showerror("Uninstall VoxPilot", f"Couldn't start the uninstaller: {e}", parent=self.root)
            return
        self.quit_all()

    def quit_all(self):
        self._closing = True
        if self.board is not None:
            self.board.close()  # remembers its position; stays "open" for next launch
        self._flush_phrases()
        self.on_target_change()
        self.save_now()
        self.ctl.shutdown()
        self._destroy_all()


def set_app_identity() -> str:
    """On Windows, show VoxPilot (not Python) on the taskbar, with VoxPilot's icon. Call before any window."""
    if sys.platform != "win32":
        return ""
    try:
        import ctypes
        hr = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("VoxPilot.VoxPilot")
        return "" if hr == 0 else f"taskbar identity not set (code {hr})"
    except Exception as e:
        return f"taskbar identity not set ({e})"


def _win_window_icon(root, ico) -> None:
    """Give the real Windows window VoxPilot's icon in both sizes (the taskbar uses the big one, which Tk
    doesn't always set)."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                  wintypes.UINT]
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.GetParent.restype = wintypes.HWND
    root.update_idletasks()
    hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
    IMAGE_ICON, LR_LOADFROMFILE, WM_SETICON = 1, 0x10, 0x80
    big_px = max(48, user32.GetSystemMetrics(11) * 2)        # SM_CXICON, doubled so it stays sharp when scaled
    small_px = user32.GetSystemMetrics(49) or 16              # SM_CXSMICON
    big = user32.LoadImageW(None, str(ico), IMAGE_ICON, big_px, big_px, LR_LOADFROMFILE)
    small = user32.LoadImageW(None, str(ico), IMAGE_ICON, small_px, small_px, LR_LOADFROMFILE)
    if not big:
        raise OSError(f"Windows couldn't load {ico.name}")
    user32.SendMessageW(hwnd, WM_SETICON, 1, big)            # ICON_BIG: taskbar, Alt+Tab
    user32.SendMessageW(hwnd, WM_SETICON, 0, small or big)   # ICON_SMALL: title bar
    root._vp_hicons = (big, small)                           # keep the handles alive


def set_icon(root) -> list[str]:
    """VoxPilot's icon on every window and the taskbar. Returns problems (empty when all went well)."""
    from .profiles import APP_DIR
    ico, png = APP_DIR / "assets" / "voxpilot.ico", APP_DIR / "assets" / "voxpilot.png"
    problems = []
    if not ico.exists() and not png.exists():
        return [f"icon files missing from {ico.parent}"]
    if sys.platform == "win32" and ico.exists():
        try:
            root.iconbitmap(str(ico))                       # this window
            root.iconbitmap(default=str(ico))               # and every window opened later
        except Exception as e:
            problems.append(f"Tk couldn't use voxpilot.ico ({e})")
        try:
            _win_window_icon(root, ico)
            root.after(400, lambda: _quiet(_win_window_icon, root, ico))   # again once the window is mapped
        except Exception as e:
            problems.append(f"Windows taskbar icon not set ({e})")
    if png.exists():
        try:
            root._vp_icon = tk.PhotoImage(file=str(png), master=root)
            root.iconphoto(True, root._vp_icon)
        except Exception as e:
            problems.append(f"voxpilot.png not usable ({e})")
    return problems


def _quiet(fn, *a):
    try:
        fn(*a)
    except Exception:
        pass


def main():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    ident = set_app_identity()
    root = tk.Tk()
    problems = set_icon(root)
    try:
        ctl = Controller()
    except Exception as e:
        messagebox.showerror("VoxPilot", f"Couldn't start:\n{e}")
        raise
    for p in ([ident] if ident else []) + problems:
        ctl.log(f"Icon: {p}", "warn")
    from . import headless
    headless.mark_running(headless.GUI_PID)     # so the Steam Deck's Game Mode listener doesn't start twice
    try:
        if "--classic" in sys.argv:       # the old single window, without the navigation bar
            App(root, ctl)
        else:
            from .hub import Shell
            Shell(root, ctl)
        root.mainloop()
    finally:
        headless.clear_mark(headless.GUI_PID)
