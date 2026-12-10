"""Settings > Voice lines: every line VoxPilot can say, in one place.

The list on the left has each crew role's own lines (acknowledgements, when woken, ...), each command's reply,
and VoxPilot's own lines for station searches, plotting a course and Road to Riches (voicelines.py). Pick one
to edit its words on the right. The same role and command lines are also on the Voices & replies and
Commands tabs; edits show on both.
"""
from __future__ import annotations

import random
import tkinter as tk
from tkinter import ttk

from . import voicelines as VL
from .matcher import expand
from .replies import GENERIC_ACKS, ROLE_LINE_KINDS, parse_lines, role_for
from .theme import C, UF

ROLE_WHEN = {
    "acks": ("After a voice command whose reply is set to \"Random acknowledgement\".", "voice"),
    "wake": ("When you say the activation word and pause (Activation words & listening > When woken: "
             "Role answers).", "voice"),
    "prompt": ("You said the activation word, then stayed quiet (Activation words & listening > If I pause).",
               "voice"),
    "timeout": ("The listening window closes without a command (Activation words & listening > Sign off when the "
                "listening window ends).", "voice"),
}
REPLY_MODES = {"ack": "Random acknowledgement", "custom": "Custom lines", "none": "Silent"}


class VoiceLinesEditor(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, style="Panel.TFrame", padding=16)
        self.app, self.ctl = app, app.ctl
        self.sel: str | None = None          # selected tree item id
        self._loading = False
        self._save_job = None
        self._items: dict[str, tuple] = {}   # tree id -> ("role", word, kind) | ("cmd", cmd) | ("vl", key)

        ttk.Label(self, text="Voice lines", style="PanelH3.TLabel").pack(anchor="w")
        ttk.Label(self, text="Every line VoxPilot can say. Pick one on the left to change its words: one line per "
                             "row, and one is picked at random each time. Words in {braces} are filled in by "
                             "VoxPilot (the system, station, number of jumps ...).",
                  style="PanelDim.TLabel", wraplength=900, justify="left").pack(anchor="w", pady=(2, 8))

        sw = ttk.Frame(self, style="Panel.TFrame")
        sw.pack(fill="x", pady=(0, 10))
        s = self.ctl.settings
        self.replies_var = getattr(app, "replies_var", None) or tk.BooleanVar(value=s.get("replies", True))
        ttk.Checkbutton(sw, text="Spoken replies after voice commands", variable=self.replies_var,
                        style="Panel.TCheckbutton", command=self.on_replies).pack(anchor="w")
        self.unprompted_var = tk.BooleanVar(value=bool(s.get("speak_unprompted", True)))
        ttk.Checkbutton(sw, text="Also speak for actions that aren't voice commands", variable=self.unprompted_var,
                        style="Panel.TCheckbutton", command=self.on_unprompted).pack(anchor="w", pady=(4, 0))
        ttk.Label(sw, text="For example clicking Plot course in the Station finder, Commander or Road to Riches "
                           "pages (\"Plotting a course…\", \"Course plotted\"), or arriving at a Road to Riches stop. "
                           "Lines you ask for by voice are still spoken when this is off.",
                  style="PanelDim.TLabel", wraplength=900, justify="left").pack(anchor="w", padx=(24, 0))

        body = ttk.Frame(self, style="Panel.TFrame")
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        # --- list of every line
        left = ttk.Frame(body, style="Panel.TFrame")
        left.grid(row=0, column=0, sticky="nsw", padx=(0, 12))
        frow = ttk.Frame(left, style="Panel.TFrame")
        frow.pack(fill="x", pady=(0, 6))
        ttk.Label(frow, text="Search", style="Panel.TLabel").pack(side="left")
        self.filter_var = tk.StringVar()
        fe = ttk.Entry(frow, textvariable=self.filter_var)
        fe.pack(side="left", fill="x", expand=True, padx=(6, 0))
        self.filter_var.trace_add("write", lambda *_: self.after_idle(self.refresh))
        tf = ttk.Frame(left, style="Panel.TFrame")
        tf.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tf, show="tree", selectmode="browse", height=20)
        self.tree.column("#0", width=330)
        self.tree.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        sb.pack(side="left", fill="y")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.on_select())

        # --- editor
        ed = ttk.Frame(body, style="Card.TFrame", padding=14)
        ed.grid(row=0, column=1, sticky="nsew")
        self.ed = ed
        self.title_lbl = ttk.Label(ed, text="", style="CardH3.TLabel")
        self.title_lbl.pack(anchor="w")
        self.when_lbl = ttk.Label(ed, text="", style="CardDim.TLabel", wraplength=560, justify="left")
        self.when_lbl.pack(anchor="w", pady=(2, 0))
        self.trigger_lbl = ttk.Label(ed, text="", style="Card.TLabel", wraplength=560, justify="left")
        self.trigger_lbl.pack(anchor="w", pady=(6, 0))
        self.voice_lbl = ttk.Label(ed, text="", style="CardDim.TLabel", wraplength=560, justify="left")
        self.voice_lbl.pack(anchor="w")

        self.opt = ttk.Frame(ed, style="Card.TFrame")
        self.opt.pack(fill="x", pady=(10, 0))
        self.enabled_var = tk.BooleanVar(value=True)
        self.enabled_chk = ttk.Checkbutton(self.opt, text="Say this line", variable=self.enabled_var,
                                           style="Card.TCheckbutton", command=self.on_enabled)
        self.mode_row = ttk.Frame(self.opt, style="Card.TFrame")
        ttk.Label(self.mode_row, text="Reply", style="Card.TLabel").pack(side="left")
        self.mode_var = tk.StringVar()
        self.mode_box = ttk.Combobox(self.mode_row, textvariable=self.mode_var, state="readonly", width=26,
                                     values=list(REPLY_MODES.values()))
        self.mode_box.pack(side="left", padx=8)
        self.mode_box.bind("<<ComboboxSelected>>", lambda e: self.on_mode())

        self.txt = tk.Text(ed, height=9, bg=C["field"], fg=C["text"], insertbackground=C["text"], relief="flat",
                           wrap="word", font=UF(10), padx=6, pady=4, highlightthickness=1,
                           highlightbackground=C["border"], highlightcolor=C["accent"], undo=True)
        self.txt.pack(fill="both", expand=True, pady=(8, 0))
        self.txt.bind("<KeyRelease>", lambda e: self._debounce_save())
        self.txt.bind("<FocusOut>", lambda e: self.save_text())
        self.fields_lbl = ttk.Label(ed, text="", style="CardDim.TLabel", wraplength=560, justify="left")
        self.fields_lbl.pack(anchor="w", pady=(6, 0))
        self.hint_lbl = ttk.Label(ed, text="", style="CardDim.TLabel", wraplength=560, justify="left")
        self.hint_lbl.pack(anchor="w", pady=(2, 0))
        br = ttk.Frame(ed, style="Card.TFrame")
        br.pack(fill="x", pady=(10, 0))
        ttk.Button(br, text="▶ Preview", style="Small.TButton", command=self.preview).pack(side="left")
        self.reset_btn = ttk.Button(br, text="Reset to default", style="Small.TButton", command=self.reset)
        self.reset_btn.pack(side="left", padx=8)
        self.status_lbl = ttk.Label(br, text="", style="CardDim.TLabel")
        self.status_lbl.pack(side="left", padx=8)
        self.empty_lbl = ttk.Label(body, text="Pick a line on the left.", style="PanelDim.TLabel")
        self.refresh()

    # ---- the list --------------------------------------------------------------------------
    def _matches(self, label: str, texts) -> bool:
        f = self.filter_var.get().strip().lower()
        return not f or f in label.lower() or any(f in (t or "").lower() for t in texts)

    def refresh(self):
        """Rebuild the list (after a profile switch, or edits on other tabs). Typing here is already saved (on
        each pause and when the box loses focus), so the box isn't saved again: it may be stale."""
        keep = self.sel
        open_groups = {i for i in self._group_ids() if self.tree.item(i, "open")} if self._items else None
        self.tree.delete(*self.tree.get_children())
        self._items = {}
        filtering = bool(self.filter_var.get().strip())
        p = self.ctl.profile

        def group(gid, label):
            return self.tree.insert("", "end", iid=gid, text=label,
                                    open=filtering or (open_groups is None and gid == "g:search")
                                    or bool(open_groups and gid in open_groups))

        # crew roles
        roles = p.get("roles", {})
        words = [w for w in p.get("activation_words", []) if w in roles]
        if words:
            g = group("g:roles", "Crew roles")
            for w in words:
                rows = []
                for kind, (label, _d) in ROLE_LINE_KINDS.items():
                    if self._matches(f"{w} {label}", roles[w].get(kind, [])):
                        rows.append((kind, label))
                if not rows:
                    continue
                rid = self.tree.insert(g, "end", iid=f"g:role:{w}", text=w.title(), open=filtering or bool(
                    open_groups and f"g:role:{w}" in open_groups))
                for kind, label in rows:
                    iid = f"role:{w}:{kind}"
                    self.tree.insert(rid, "end", iid=iid, text=label)
                    self._items[iid] = ("role", w, kind)
            if not self.tree.get_children(g):
                self.tree.delete(g)
        # command replies, by category
        cmds = [c for c in p.get("commands", []) if c.get("phrases")]
        if cmds:
            g = group("g:cmds", "Command replies")
            cats: dict[str, str] = {}
            for c in sorted(cmds, key=lambda c: (c.get("category", "General"), self._cmd_label(c).lower())):
                label = self._cmd_label(c)
                r = c.get("reply") or {}
                if not self._matches(label + " " + c.get("category", ""), r.get("lines", [])):
                    continue
                cat = c.get("category", "General") or "General"
                if cat not in cats:
                    cats[cat] = self.tree.insert(g, "end", iid=f"g:cat:{cat}", text=cat, open=filtering or bool(
                        open_groups and f"g:cat:{cat}" in open_groups))
                mode = r.get("mode", "ack")
                tag = {"none": "  (silent)", "ack": ""}.get(mode, "")
                if not c.get("enabled", True):
                    tag += "  (off)"
                iid = f"cmd:{c.get('id')}"
                self.tree.insert(cats[cat], "end", iid=iid, text=label + tag)
                self._items[iid] = ("cmd", c)
            if not self.tree.get_children(g):
                self.tree.delete(g)
        # VoxPilot's own lines
        for name in VL.GROUPS:
            gid = "g:" + {"Station search": "search", "Plotting a course": "course",
                          "Road to Riches": "riches"}.get(name, name)
            rows = [d for d in VL.CATALOGUE if d.group == name
                    and self._matches(d.label + " " + d.when, VL.lines(self.ctl.settings, d.key))]
            if not rows:
                continue
            g = group(gid, name)
            for d in rows:
                tag = "  (off)" if not VL.enabled(self.ctl.settings, d.key) or not VL.lines(self.ctl.settings, d.key) \
                    else "  (edited)" if VL.is_custom(self.ctl.settings, d.key) else ""
                iid = "vl:" + d.key
                self.tree.insert(g, "end", iid=iid, text=d.label + tag)
                self._items[iid] = ("vl", d.key)
        if keep in self._items:
            self.tree.selection_set(keep)
            self.tree.see(keep)
        else:
            self.sel = None
        self.on_select(force=True, save=False)   # the box may be stale (changed on another tab)

    def _group_ids(self):
        out, stack = [], list(self.tree.get_children())
        while stack:
            i = stack.pop()
            if i.startswith("g:"):
                out.append(i)
                stack.extend(self.tree.get_children(i))
        return out

    @staticmethod
    def _cmd_label(c) -> str:
        first = expand((c.get("phrases") or [""])[0])
        return (first[0] if first else (c.get("phrases") or ["?"])[0]).capitalize()

    def _relabel(self):
        """Update the selected row's (edited) / (off) tag without rebuilding the list."""
        it = self._items.get(self.sel or "")
        if not it:
            return
        if it[0] == "vl":
            d = VL.BY_KEY[it[1]]
            tag = "  (off)" if not VL.enabled(self.ctl.settings, d.key) or not VL.lines(self.ctl.settings, d.key) \
                else "  (edited)" if VL.is_custom(self.ctl.settings, d.key) else ""
            self.tree.item(self.sel, text=d.label + tag)
        elif it[0] == "cmd":
            c = it[1]
            mode = (c.get("reply") or {}).get("mode", "ack")
            tag = {"none": "  (silent)"}.get(mode, "") + ("" if c.get("enabled", True) else "  (off)")
            self.tree.item(self.sel, text=self._cmd_label(c) + tag)

    # ---- editing ---------------------------------------------------------------------------
    def on_select(self, force=False, save=True):
        cur = (self.tree.selection() or [None])[0]
        if cur == self.sel and not force:
            return
        if save:
            self.save_text()
        self.sel = cur if cur in self._items else None
        it = self._items.get(self.sel or "")
        if not it:
            self.ed.grid_remove()
            self.empty_lbl.grid(row=0, column=1, sticky="n", pady=40)
            return
        self.empty_lbl.grid_remove()
        self.ed.grid()
        self._loading = True
        self.enabled_chk.pack_forget()
        self.mode_row.pack_forget()
        s = self.ctl.settings
        if it[0] == "vl":
            d = VL.BY_KEY[it[1]]
            self.title_lbl.configure(text=f"{d.group} · {d.label}")
            self.when_lbl.configure(text="Said when: " + d.when)
            self.trigger_lbl.configure(text=self._trigger_text(d.trigger))
            self.voice_lbl.configure(text="Spoken in the crew member's free voice (never ElevenLabs).")
            self.enabled_var.set(VL.enabled(s, d.key))
            self.enabled_chk.pack(anchor="w")
            self._set_text(VL.lines(s, d.key), editable=True)
            self.fields_lbl.configure(text=("You can use: " + "  ".join("{" + f + "}" for f in d.fields))
                                      if d.fields else "")
            self.hint_lbl.configure(text="Leave the box empty, or untick Say this line, for silence.")
            self.reset_btn.configure(state="normal" if VL.is_custom(s, d.key) or not VL.enabled(s, d.key)
                                     else "disabled")
        elif it[0] == "role":
            _t, w, kind = it
            role = self.ctl.profile.get("roles", {}).get(w) or {}
            label = ROLE_LINE_KINDS[kind][0]
            when, trig = ROLE_WHEN[kind]
            self.title_lbl.configure(text=f"{w.title()} · {label}")
            self.when_lbl.configure(text="Said when: " + when)
            self.trigger_lbl.configure(text=self._trigger_text(trig))
            self.voice_lbl.configure(text=self._voice_text(role))
            self._set_text(role.get(kind, []), editable=True)
            self.fields_lbl.configure(text="")
            self.hint_lbl.configure(text="Leave the box empty for silence. The same lines are on Voices & replies.")
            self.reset_btn.configure(state="normal")
        else:
            c = it[1]
            word, role = role_for(self.ctl.profile, c, None)
            r = c.get("reply") or {"mode": "ack"}
            mode = r.get("mode", "ack")
            self.title_lbl.configure(text=f"Command · {self._cmd_label(c)}")
            phrases = ", ".join(f'"{p}"' for p in (c.get("phrases") or [])[:3])
            self.when_lbl.configure(text=f"Said when: you say {phrases}" + ("" if c.get("enabled", True) else
                                                                            " (this command is switched off)"))
            self.trigger_lbl.configure(text=self._trigger_text("voice"))
            self.voice_lbl.configure(text=(f"Spoken by {word.title()}. " if word else "") + self._voice_text(role))
            self.mode_var.set(REPLY_MODES.get(mode, REPLY_MODES["ack"]))
            self.mode_row.pack(anchor="w")
            if mode == "custom":
                self._set_text(r.get("lines", []), editable=True)
                self.hint_lbl.configure(text="To match what you said, start a line with words and =>, e.g.  "
                                             "retract|raise => Retracting landing gear, sir.  The same lines are "
                                             "on the Commands tab.")
            elif mode == "ack":
                self._set_text((role or {}).get("acks") or GENERIC_ACKS, editable=False)
                self.hint_lbl.configure(text=f"Says one of {word.title() if word else 'the role'}'s acknowledgements "
                                             "(edit them under Crew roles), or pick Custom lines.")
            else:
                self._set_text([], editable=False)
                self.hint_lbl.configure(text="No spoken reply. Pick Custom lines to give it some.")
            self.fields_lbl.configure(text="")
            self.reset_btn.configure(state="disabled")
        self.status_lbl.configure(text="")
        self._loading = False

    @staticmethod
    def _trigger_text(trigger: str) -> str:
        t = VL.TRIGGERS.get(trigger, "")
        if trigger == "both":
            t += " (the click part follows \"Also speak for actions that aren't voice commands\")"
        elif trigger == "auto":
            t += " (only while \"Also speak for actions that aren't voice commands\" is on)"
        return "⏵ " + t

    @staticmethod
    def _voice_text(role) -> str:
        role = role or {}
        if role.get("free_voice_all") or not role.get("voice_id"):
            return "Spoken in the free voice."
        return (f"Spoken in {role.get('voice_name') or 'its ElevenLabs voice'}. A new or changed line is made "
                "once with ElevenLabs, then replayed from this PC.")

    def _set_text(self, lines, editable: bool):
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", "\n".join(lines))
        self.txt.edit_reset()
        self.txt.configure(state="normal" if editable else "disabled", fg=C["text"] if editable else C["dim"])

    def _lines(self) -> list[str]:
        return [l.strip() for l in self.txt.get("1.0", "end").splitlines() if l.strip()]

    def _debounce_save(self):
        if self._save_job:
            self.after_cancel(self._save_job)
        self._save_job = self.after(700, self.save_text)

    def save_text(self):
        if self._save_job:
            self.after_cancel(self._save_job)
            self._save_job = None
        it = self._items.get(self.sel or "")
        if self._loading or not it or str(self.txt.cget("state")) != "normal":
            return
        new = self._lines()
        if it[0] == "vl":
            if new != VL.lines(self.ctl.settings, it[1]) or (not new and not VL.is_custom(self.ctl.settings, it[1])):
                VL.set_lines(self.ctl.settings, it[1], new)
                self.ctl.save_settings()
                self.reset_btn.configure(state="normal" if VL.is_custom(self.ctl.settings, it[1]) else "disabled")
                self._saved()
        elif it[0] == "role":
            role = self.ctl.profile.get("roles", {}).get(it[1])
            if role is not None and new != role.get(it[2]):
                role[it[2]] = new
                self._profile_changed()
        else:
            c = it[1]
            r = c.setdefault("reply", {"mode": "custom", "lines": []})
            if r.get("mode") == "custom" and new != r.get("lines"):
                bad = [l for l in new if "=>" in l and not parse_lines([l])]
                r["lines"] = new
                self._profile_changed()
                if bad:
                    self.status_lbl.configure(text=f'⚠ "=>" with nothing after it: {bad[0]}')
        self._relabel()

    def _saved(self):
        self.status_lbl.configure(text="Saved")
        self.after(1500, lambda: self.status_lbl.configure(text=""))

    def _profile_changed(self):
        """A role's or command's lines changed here: save, and keep the other tabs in step."""
        app = self.app
        app.schedule_save()
        try:
            it = self._items.get(self.sel or "")
            if it and it[0] == "role" and app.role_var.get().lower() == it[1]:
                app.load_role()
            if it and it[0] == "cmd" and app.cur is it[1]:
                app._load_reply()
            app._update_voice_stats()
        except (AttributeError, tk.TclError):
            pass
        self._saved()

    def on_enabled(self):
        it = self._items.get(self.sel or "")
        if self._loading or not it or it[0] != "vl":
            return
        VL.set_enabled(self.ctl.settings, it[1], bool(self.enabled_var.get()))
        self.ctl.save_settings()
        self.reset_btn.configure(state="normal" if VL.is_custom(self.ctl.settings, it[1])
                                 or not VL.enabled(self.ctl.settings, it[1]) else "disabled")
        self._relabel()
        self._saved()

    def on_mode(self):
        it = self._items.get(self.sel or "")
        if self._loading or not it or it[0] != "cmd":
            return
        self.save_text()                      # keep what was typed before switching
        c = it[1]
        inv = {v: k for k, v in REPLY_MODES.items()}
        mode = inv.get(self.mode_var.get(), "ack")
        r = c.setdefault("reply", {"mode": "ack", "lines": []})
        if mode == "custom" and not r.get("lines"):
            first = expand((c.get("phrases") or [""])[0])
            r["lines"] = [f"{first[0].capitalize()}, sir." if first else "Done, sir."]
        r["mode"] = mode
        self._profile_changed()
        self.on_select(force=True, save=False)
        self._relabel()

    def reset(self):
        it = self._items.get(self.sel or "")
        if not it:
            return
        if it[0] == "vl":
            VL.reset(self.ctl.settings, it[1])
            self.ctl.save_settings()
            self._saved()
        elif it[0] == "role":
            role = self.ctl.profile.get("roles", {}).get(it[1])
            if role is not None:
                role[it[2]] = list(ROLE_LINE_KINDS[it[2]][1])
                self._profile_changed()
        self.on_select(force=True, save=False)
        self._relabel()

    def preview(self):
        self.save_text()
        it = self._items.get(self.sel or "")
        if not it:
            return
        lines = self._lines()
        if it[0] == "vl":
            if not lines:
                self.status_lbl.configure(text="Silent: nothing to say.")
                return
            word = self.ctl._finder_word(None)
            if it[1].startswith("riches.") and self.ctl.role("navigator"):
                word = "navigator"
            self.ctl.say_as(word, VL.example(it[1], random.choice(lines)), force=True, live=True)
        elif it[0] == "role":
            if not lines:
                self.status_lbl.configure(text="Silent: nothing to say.")
                return
            self.ctl.say_as(it[1], random.choice(lines), force=True)
        else:
            c = it[1]
            word, role = role_for(self.ctl.profile, c, None)
            phrase = expand((c.get("phrases") or [""])[0])
            line = self.ctl.replies.for_command(c, phrase[0] if phrase else "", role)
            if line:
                self.ctl.say_as(word, line, force=True)
            else:
                self.status_lbl.configure(text="Silent: nothing to say.")

    # ---- switches --------------------------------------------------------------------------
    def on_replies(self):
        if hasattr(self.app, "on_voice_settings") and getattr(self.app, "replies_var", None) is self.replies_var:
            self.app.on_voice_settings()
        else:
            self.ctl.settings["replies"] = bool(self.replies_var.get())
            self.ctl.save_settings()

    def on_unprompted(self):
        self.ctl.settings["speak_unprompted"] = bool(self.unprompted_var.get())
        self.ctl.save_settings()
        self.ctl.log("Speaking for clicks and game events: " + ("on." if self.unprompted_var.get() else
                                                               "off (only lines you ask for by voice)."), "dim")
