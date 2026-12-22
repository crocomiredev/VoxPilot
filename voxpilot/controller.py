"""Glue between the recognizer, the matcher, the action executor and the GUI.

The activity log is kept in memory only (last 300 lines) and is never saved.
"""
from __future__ import annotations

import collections
import queue
import time

import threading

from . import actions, keys
from .matcher import Matcher
from .profiles import Store, find_model, new_profile
from . import voicelines
from .replies import ReplyPicker, new_role, reply_texts, role_for
from .starter import upgrade_profile
from .voicegen import VoiceBank
from .profiles import SETUP


# journal lines that change what's in your hold (Elite rewrites Cargo.json for each)
HOLD_EVENTS = {"Cargo", "MarketBuy", "MarketSell", "ColonisationContribution", "EjectCargo", "CollectCargo",
               "MiningRefined", "BuyDrones", "SellDrones", "LaunchDrone", "CargoTransfer", "CargoDepot",
               "MissionCompleted", "MissionAccepted", "TechnologyBroker", "EngineerContribution", "Died"}


class Controller:
    def __init__(self, store: Store | None = None):
        self.store = store or Store()
        self.settings = self.store.load_settings()
        self.log_lines: collections.deque = collections.deque(maxlen=300)  # memory only
        self.ui_events: collections.deque = collections.deque()
        self.events: queue.Queue = queue.Queue()
        self.kb = keys.KeyboardBackend(log=self.log)
        self.bank = VoiceBank(self.settings, log=self.log)
        self.speaker = actions.Speaker(rate=int(self.settings.get("voice_rate", 190)), log=self.log,
                                       bank=self.bank)
        self.replies = ReplyPicker()
        self.generating = False
        from .joystick import JoystickBackend
        self.joystick = JoystickBackend(self.settings, log=self.log)
        self.executor = actions.Executor(self.kb, self.speaker, log=self.log, joystick=self.joystick)
        self.executor.on_app = self._app_action
        self.listener = None
        self.listening = False
        self.profile = None
        self.matcher = Matcher()
        self.missing_words: list[str] = []
        self.ptt_active = False
        from .overlay import Notes
        self.overlay_notes = Notes()     # what the in-game overlay shows for a few seconds (memory only)
        self.last_command = ""           # shown on the hub's listener panel (memory only)
        self.finder_result = None        # last station search (restored from data/finder_last.json)
        self.finder_text = ""            # what you asked for, as shown in the search box (memory only)
        self.finder_busy = False
        self.finder_pending = None       # an unfinished spoken search waiting for the rest
        self.finder_window = 0.0         # until when "the second one" etc. means a result (after a search)
        self._last_voice = 0.0           # last time the mic heard you speaking (to never talk over you)
        self._pending_wake = None        # (word, time): wake line held back in case the command follows at once
        self.test_mode = False           # fire commands without pressing anything (not saved: off at each start)
        self.said_words = collections.deque(maxlen=4)   # last few things you said: screen only, never saved
        self.said_partial = ""
        self.said_at = 0.0
        self.journal = None              # journal.JournalWatcher, made on first poll
        from .commander import Commander
        self.commander = Commander()     # materials, mining, earnings, carrier, colonization (from the journal)
        self._journal_next = 0.0
        self.riches = None               # road to riches route (restored from data/riches_route.json)
        self.riches_busy = False
        from . import hotkeys
        self.hotkeys = hotkeys.Watcher(lambda: self.settings, lambda name: self.ui_events.append(("hotkey", name)))
        self.hotkeys.start()
        from .vroverlay import VROverlay
        self.vr = VROverlay(self)        # the overlay as a floating screen in VR (only while SteamVR runs)
        self.vr.start()
        self._ensure_profile()
        self._load_last_search()
        self._load_riches()

    # ---- logging (memory only) ------------------------------------------
    def log(self, msg: str, level: str = "info"):
        line = (time.strftime("%H:%M:%S"), level, msg)
        self.log_lines.append(line)
        self.ui_events.append(("log", line))

    # ---- profiles --------------------------------------------------------
    def _ensure_profile(self):
        names = self.store.list_profiles()
        if not names:
            from .starter import elite_profile
            self.store.save(elite_profile())
            names = self.store.list_profiles()
        want = self.settings.get("last_profile")
        self.load_profile(want if want in names else names[0])

    def load_profile(self, name: str):
        self.profile = self.store.load(name)
        if upgrade_profile(self.profile):
            self.store.save(self.profile)
        self.settings["last_profile"] = self.profile["name"]
        self.save_settings()
        self.rebuild()

    def new_profile(self, name: str):
        p = new_profile(self.store.unique_name(name))
        self.store.save(p)
        self.load_profile(p["name"])

    def save_profile(self):
        if self.profile:
            self.store.save(self.profile)

    def save_settings(self):
        self.store.save_settings(self.settings)

    # ---- matcher / grammar ----------------------------------------------
    def rebuild(self):
        s = self.settings
        self.matcher = Matcher(
            commands=self.profile["commands"],
            activation_words=self.profile.get("activation_words", []),
            mode=s["mode"], window_seconds=float(s["window_seconds"]),
            continuous=bool(s["continuous"]), sleep_phrase=s.get("sleep_phrase", ""),
            min_confidence=float(s["min_confidence"]))
        if self.listener:
            self.listener.options.update(self._engine_options())
            self.listener.set_grammar(self.matcher.grammar())
            self.listener.set_ptt(s["ptt_key"] if s["mode"] == "ptt" else None)
        self.ui_events.append(("state", None))

    # ---- listening -------------------------------------------------------
    def start_listening(self) -> bool:
        if self.listening:
            return True
        from .engines import ENGINES, is_installed, make_listener
        s = self.settings
        eng = s.get("engine", "vosk")
        if eng not in ENGINES:
            eng = s["engine"] = "vosk"
        ok, why = is_installed(eng)
        if not ok:
            self.log(f"{ENGINES[eng].name} isn't available ({why}). Install it or pick another engine in Settings.", "error")
            return False
        model = None
        if eng in ("vosk", "smart"):
            model = find_model(s)
            if not model:
                self.log(f"No speech model found. Run {SETUP} (it downloads the free model).", "error")
                return False
        self.save_profile()
        if s["mode"] == "ptt" and not keys.IS_WINDOWS:
            s["mode"] = "activation"
            self.rebuild()
            self.log("Push-to-talk is Windows only, so VoxPilot listens for your activation words instead.", "warn")
        if keys.IS_LINUX:
            self.kb.prepare()          # the Steam Deck's virtual keyboard: says now if it can't press keys
        self.listener = make_listener(
            eng, self.events, device=s.get("device"), grammar=self.matcher.grammar(),
            ptt_key=s["ptt_key"] if s["mode"] == "ptt" else None, model_path=str(model) if model else None,
            options=self._engine_options())
        self.listener.start()
        self.listening = True
        self.ui_events.append(("crew", ("listening", True)))
        self.log(f"Speech engine: {ENGINES[eng].name}", "info")
        self.ui_events.append(("state", None))
        return True

    def _engine_options(self) -> dict:
        s = self.settings
        opts = {k: s.get(k) for k in ("whisper_model", "whisper_device")}
        opts["activation_words"] = list(self.profile.get("activation_words", []))
        groups = {p: c["id"] for p, c in self.matcher.phrase_map.items()}
        groups.update({p: "__stop__" for p in self.matcher.sleep_norms})
        opts["groups"] = groups
        from .matcher import expand
        opts["disabled"] = [x for c in self.profile["commands"] if not c.get("enabled", True)
                            for raw in c.get("phrases", []) for x in expand(raw)]
        binds = {c.get("ed_bind") for c in self.profile["commands"] if c.get("ed_bind")}
        if binds:  # Elite profile: also recognize Elite commands that aren't set up yet, to explain why
            from .starter import TEMPLATES
            opts["disabled"] += [x for t in TEMPLATES if t[0] not in binds for raw in t[3] for x in expand(raw)]
        opts["windows_dictation"] = bool(s.get("windows_dictation", False))
        opts["finder"] = bool(s.get("finder_voice", True))
        opts["show_words"] = bool(s.get("show_words", True))
        return opts

    def intent(self):
        """Intent matcher for the current profile (used by the Try-a-phrase box)."""
        from .intent import IntentMatcher
        o = self._engine_options()
        return IntentMatcher.from_grammar(self.matcher.grammar(), o["activation_words"], o["groups"], o["disabled"])

    def _app_action(self, name: str):
        """A VoxPilot action from a command (runs on the executor thread; the GUI does the work)."""
        if name.startswith("vr_"):
            self.vr.command(name[3:])
        elif name == "finder_clear":
            self.clear_search()
        elif name == "riches_plot":
            self.riches_plan(spoken=True)
        elif name == "riches_next":
            self.riches_next(spoken=True)
        elif name == "riches_clear":
            self.clear_riches()
        elif name == "test_mode_on":
            self.set_test_mode(True)
        elif name == "test_mode_off":
            self.set_test_mode(False)
        else:
            self.ui_events.append(("app", name))

    def set_test_mode(self, on: bool):
        """Test mode: commands, replies, the crew board and searches all work, but no key, mouse or joystick
        presses are sent, and Elite doesn't have to be the active window (or open at all)."""
        self.test_mode = bool(on)
        self.executor.test_mode = bool(on)
        self.log("🧪 Test mode on: commands fire, but nothing is pressed. Elite doesn't need to be open."
                 if on else "Test mode off: commands press keys again.", "wake" if on else "info")
        self.ui_events.append(("state", None))

    def said_text(self) -> str:
        """The last few things you said, oldest first, for the listener's ticker (memory only)."""
        parts = list(self.said_words) + ([self.said_partial] if self.said_partial else [])
        return "   ·   ".join(p for p in parts if p)

    def set_show_words(self, on: bool):
        self.settings["show_words"] = bool(on)
        self.save_settings()
        if self.listener is not None:
            self.listener.options["show_words"] = bool(on)
        if not on:
            self.said_words.clear()
            self.said_partial = ""

    def stop_listening(self):
        self.said_words.clear()
        self.said_partial = ""
        if self.listener:
            self.listener.stop()
            self.listener = None
        self.listening = False
        self.matcher.sleep()
        self.ui_events.append(("crew", ("listening", False)))
        self.ui_events.append(("state", None))

    # ---- event pump (call often from the GUI thread) ---------------------
    # the crew mustn't hear itself: while a line plays (and briefly after), what the mic picks up is ignored
    CREW_ECHO_TAIL = 0.7
    _HEARD_KINDS = ("final", "query", "query_plot", "plot", "followup", "said", "said_partial", "partial",
                    "disabled", "unclear", "nomatch")

    def crew_talking(self) -> bool:
        if not self.settings.get("ignore_while_speaking", True) or self.settings.get("mode") == "ptt":
            return False
        sp = self.speaker
        return bool(getattr(sp, "speaking", False)) or \
            time.monotonic() - float(getattr(sp, "quiet_since", 0.0)) < self.CREW_ECHO_TAIL

    def poll(self) -> list:
        talking = self.crew_talking()
        if self.listener is not None:          # engines drop the audio itself while the crew talks
            self.listener.options["mute_until"] = time.monotonic() + 0.35 if talking else 0.0
        while True:
            try:
                ev = self.events.get_nowait()
            except queue.Empty:
                break
            kind = ev[0]
            if talking and kind in self._HEARD_KINDS:
                continue                         # most likely the crew's own voice through your speakers
            if talking and kind == "level":
                self.ui_events.append(("level", ev[1]))
                continue
            if kind == "final":
                self.heard(ev[1], ev[2])
            elif kind == "level":
                if ev[1] > 0.12:
                    self._last_voice = time.monotonic()
                self.ui_events.append(("level", ev[1]))
            elif kind == "partial":
                self.ui_events.append(("partial", ev[1]))
            elif kind == "ptt":
                self.ptt_active = ev[1]
                self.ui_events.append(("state", None))
            elif kind == "ready":
                self.log(f"Listening on {ev[1]}", "good")
            elif kind == "status":
                self.log(ev[1])
            elif kind == "warn":
                self.log(ev[1], "warn")
            elif kind == "disabled":
                self.log(f'"{ev[1]}" is a command that\'s switched off or not set up (usually because it has no '
                         "keyboard key in Elite), so nothing was pressed. Give it a keyboard key in Elite's controls and "
                         "re-import your keybinds, or add a key press to it in the Commands tab.", "warn")
            elif kind == "nomatch":
                self.log("Heard an activation word, but what followed didn't match any of your commands.", "dim")
            elif kind == "unclear":
                c = ev[1] or []
                if len(c) >= 2:
                    msg = f'Not sure whether you meant "{c[0]}" or "{c[1]}", so nothing was pressed.'
                elif c:
                    msg = f'That didn\'t clearly match a command (closest: "{c[0]}"), so nothing was pressed.'
                else:
                    msg = "Not sure which command you meant, so nothing was pressed."
                self.log(msg + " Try saying it more like one of the command's phrases.", "warn")
            elif kind == "grammar":
                self.missing_words = ev[2]
                if ev[2]:
                    self.log("The speech model doesn't know these words, so phrases using them "
                             "were skipped: " + ", ".join(ev[2]), "warn")
                self.ui_events.append(("state", None))
            elif kind == "error":
                self.log(ev[1], "error")
                self.ui_events.append(("crew", ("listening", False)))
                self.listening = False
                self.listener = None
                self.ui_events.append(("state", None))
            elif kind == "stopped":
                pass
            elif kind == "query":
                self.voice_search(ev[1], ev[2])
            elif kind == "query_plot":
                self.voice_search(ev[1], ev[2], plot=True)
            elif kind == "plot":
                self.voice_plot(ev[1], ev[2])
            elif kind == "followup":
                self.voice_followup(ev[1], ev[2])
            elif kind == "said":
                if ev[1]:
                    self.said_words.append(ev[1])
                self.said_partial = ""
                self.said_at = time.monotonic()
            elif kind == "said_partial":
                self.said_partial = ev[1]
                self.said_at = time.monotonic()
        self._finder_tick()
        self._wake_tick()
        for i, e in enumerate(list(self.ui_events)):
            if e[0] == "finder_plot":
                st, w = e[1]
                try:
                    self.ui_events.remove(e)
                except ValueError:
                    pass
                self.ui_events.append(("finder_pick", 0))
                self.finder_window = 0.0
                self._set_followup()
                self.open_galaxy_map(st, word=w, line=("search.nearest_map", dict(station=st.name, system=st.system)))
                # (if it's in your current system, open_galaxy_map says so instead)
                break
        if time.monotonic() >= self._journal_next:
            self._journal_next = time.monotonic() + 3.0
            self.poll_journal()
        if self.listening:
            ev = self.matcher.tick(prompt_after=float(self.settings.get("prompt_after", 3.0) or 0))
            if ev:
                kind, word = ev
                if kind == "prompt":
                    self.ui_events.append(("crew", ("prompt", word)))
                    line = self.role_line(word, "prompt")
                    self.log(f'Waiting for a command for "{word}"…' + (f'  🗣 "{line}"' if line else ""), "wake")
                elif kind == "timeout":
                    self.ui_events.append(("crew", ("idle",)))
                    line = self.role_line(word, "timeout") if self.settings.get("say_timeout", True) else None
                    self.log(f'Listening window for "{word}" closed.' + (f'  🗣 "{line}"' if line else ""), "dim")
                self.ui_events.append(("state", None))
        out = []
        while self.ui_events:  # popleft is thread-safe; executor threads may log meanwhile
            out.append(self.ui_events.popleft())
        return out

    def heard(self, text: str, confidence: float = 1.0, simulated: bool = False):
        r = self.matcher.handle(text, confidence)
        tag = " (typed test)" if simulated else ""
        if r.kind in ("command", "sleep"):
            self._pending_wake = None
        if r.kind == "command":
            target = (self.profile.get("target_window") or "").strip()
            if target and not simulated and not self.test_mode:
                title = keys.foreground_window_title()
                if keys.IS_WINDOWS and target.lower() not in title.lower():
                    self.log(f'"{r.text}" ignored, because "{target}" isn\'t the active window', "warn")
                    return r
            self.executor.run(r.command)
            board_word = r.wake_word or (role_for(self.profile, r.command, None)[0])
            self.ui_events.append(("crew", ("command", board_word, r.command["id"])))
            line = None
            if self.settings.get("replies", True):
                word, role = role_for(self.profile, r.command, r.wake_word)
                line = self.replies.for_command(r.command, r.text, role)
                if line:
                    self.say_as(word, line)
            said = f'  🗣 "{line}"' if line else ""
            if self.test_mode:
                tag += " (test mode: nothing pressed)"
            self.last_command = r.text
            self.log(f'✓ "{r.text}" → {actions.summarize(r.command["actions"])}{said}{tag}', "good")
        elif r.kind == "wake":
            self.ui_events.append(("crew", ("wake", r.wake_word)))
            self.log(f'Activation word "{r.wake_word}". Listening for '
                     f'{self.matcher.window_seconds:g}s…{tag}', "wake")
            # Don't answer straight away: people say "Computer, deploy landing gear" with a small pause after
            # the word, and the recognizer often splits it there. The crew only says its "listening" line if
            # you actually stop; if the command follows, you just hear the command's reply.
            self._pending_wake = (r.wake_word, time.monotonic())
            if float(self.settings.get("wake_ack_delay", 0.9) or 0) <= 0 or simulated:
                self._wake_ack(r.wake_word)
        elif r.kind == "sleep":
            self.ui_events.append(("crew", ("idle",)))
            self.log("Stopped listening for commands until the next activation word.", "info")
            if self.settings.get("say_timeout", True):
                self.role_line(r.wake_word, "timeout")
        elif r.kind == "asleep":
            if r.command:
                words = ", ".join(f'"{w}"' for w in self.matcher.allowed_words(r.command))
                self.log(f'Heard "{r.text}". Say an activation word first ({words}).{tag}', "dim")
        elif r.kind == "wrong_word":
            self.log(f'"{r.text}" doesn\'t use activation word "{r.wake_word}" ({r.detail}).{tag}', "warn")
        elif r.kind == "low_confidence":
            self.log(f'Not sure I heard "{r.text}" ({r.detail} confident), so it was ignored.', "dim")
        elif r.kind == "unknown" and simulated:
            self.log(f'"{r.text}" doesn\'t match any command.', "dim")
        self.ui_events.append(("state", None))
        return r

    # ---- voices ------------------------------------------------------------
    def role(self, word: str | None) -> dict | None:
        if not word:
            return None
        return self.profile.get("roles", {}).get(word) or next(
            (r for k, r in self.profile.get("roles", {}).items() if k.lower() == word.lower()), None)

    @staticmethod
    def voice_ids(role: dict | None) -> list[str]:
        role = role or {}
        return [v for v in (role.get("voice_id"), role.get("fallback_voice_id")) if v]

    @property
    def last_command(self) -> str:
        return self._last_command

    @last_command.setter
    def last_command(self, text: str):
        self._last_command = text
        if getattr(self, "overlay_notes", None) is not None:
            self.overlay_notes.add("command", text)

    def say_as(self, word: str | None, line: str, force: bool = False, generate: bool | None = None,
               live: bool = False):
        """Speak as a crew member. live: a one-off line (station finder, courses): always the role's free
        voice, never ElevenLabs."""
        self.overlay_notes.add("reply", line, who=word or "")
        role = self.role(word) or {}
        self.speaker.say(line, self.voice_ids(role), force=force, generate=generate,
                         stale_after=30 if (generate or live) else None, tts_voice=role.get("tts_voice", ""),
                         free_only=live or bool(role.get("free_voice_all")))

    def role_line(self, word: str | None, kind: str) -> str | None:
        line = self.replies.for_role(self.role(word), kind)
        if line:
            self.say_as(word, line)
        return line

    def say_line(self, word: str | None, key: str, voiced: bool = True, **values) -> str | None:
        """Say one of VoxPilot's own lines (Settings > Voice lines) as a crew member, in the free voice.
        voiced: the action came from something you said. Lines for clicks and game events are skipped while
        "speak for actions that aren't voice commands" is off. Returns what was said (None = nothing)."""
        line = voicelines.pick(self.settings, self.replies, key, voiced, **values)
        if line:
            self.say_as(word, line, live=True)
        return line

    def ensure_roles(self):
        roles = self.profile.setdefault("roles", {})
        for w in self.profile.get("activation_words", []):
            roles.setdefault(w, new_role(w))
        for w in list(roles):
            if w not in self.profile.get("activation_words", []):
                del roles[w]

    def all_voice_lines(self) -> list[tuple[str, list, str]]:
        """Every (role word, [voice ids], text) the profile can say, for pre-generating clips."""
        out, seen = [], set()
        roles = self.profile.get("roles", {})
        words = self.profile.get("activation_words", [])

        def add(w, text):
            ids = self.voice_ids(roles.get(w))
            if ids and (ids[0], text) not in seen:
                seen.add((ids[0], text))
                out.append((w, ids, text))
        for w in words:
            for kind in ("acks", "wake", "prompt", "timeout"):
                for t in (roles.get(w) or {}).get(kind, []):
                    add(w, t)
        for c in self.profile["commands"]:
            if not c.get("enabled", True):
                continue
            texts = reply_texts(c)
            who = [w for w in c.get("activation", []) if w in roles] or list(roles)
            for w in who:
                for t in texts:
                    add(w, t)
        return out

    def missing_voice_lines(self):
        return [x for x in self.all_voice_lines() if not self.bank.cached(x[2], x[1])]

    def generate_all(self):
        """Make every missing clip in the background. Progress arrives as ("voicegen", done, total, msg)."""
        if self.generating:
            return
        todo = self.missing_voice_lines()
        if not todo:
            self.ui_events.append(("voicegen", (0, 0, "All voice lines are already generated.")))
            return
        self.generating = True

        def work():
            done, failed = 0, 0
            for i, (word, ids, text) in enumerate(todo, 1):
                if not self.generating:
                    break
                if self.bank.clip(text, ids, generate=True):
                    done += 1
                else:
                    failed += 1
                    if failed >= 5 and done == 0:
                        self.log("Stopped: ElevenLabs isn't accepting requests (check the key and your quota).", "error")
                        break
                self.ui_events.append(("voicegen", (i, len(todo), f"{word}: {text}")))
            self.generating = False
            msg = f"Generated {done} voice line{'s' if done != 1 else ''}" + (f", {failed} failed" if failed else "") + "."
            self.log(msg, "good" if not failed else "warn")
            self.ui_events.append(("voicegen", (len(todo), len(todo), msg)))
        threading.Thread(target=work, daemon=True, name="voicegen").start()

    def status(self) -> tuple[str, str]:
        """(label, color key) for the status pill."""
        if not self.listening:
            return "OFF", "off"
        mode = self.settings["mode"]
        if mode == "ptt":
            return ("TALK", "awake") if self.ptt_active else (f"HOLD {keys.label(self.settings['ptt_key'])}", "idle")
        if mode == "always" or not self.matcher.needs_activation():
            return "LISTENING", "awake"
        if self.matcher.is_awake():
            return f"{self.matcher.awake_word.upper()} · {self.matcher.seconds_left():.0f}s", "awake"
        return "WAITING FOR ACTIVATION WORD", "idle"

    def check_binds_sync(self) -> bool:
        """Re-import Elite controls if the file changed since the last import. Returns True if it did."""
        s = self.settings
        if not (s.get("binds_sync", True) and s.get("binds_path")):
            return False
        from pathlib import Path
        from . import binds_import as bi
        path = Path(s["binds_path"])
        try:
            active, _ = bi.find_active_binds(path.parent)
            if active and active != path and active.stat().st_mtime > (path.stat().st_mtime if path.exists() else 0):
                path = active            # Elite saved a newer version of your preset (e.g. after a game update)
            mtime = path.stat().st_mtime
        except OSError:
            return False
        if mtime == s.get("binds_mtime") and str(path) == s.get("binds_path"):
            return False
        try:
            rep = bi.import_into(self.profile, path, include_other=bool(s.get("binds_include_other")))
        except Exception as e:
            self.log(f"Couldn't re-read your Elite controls: {e}", "warn")
            s["binds_mtime"] = mtime
            return False
        s["binds_path"], s["binds_mtime"] = str(path), mtime
        self.save_settings()
        self.save_profile()
        self.rebuild()
        self.log(f"Your Elite controls changed, so VoxPilot updated its keys: {bi.summary(rep)}.", "good")
        return True

    # ---- journal: ship changes (HUD themes) and where you are (station finder) ---------
    def poll_journal(self):
        try:
            if self.journal is None:
                from .journal import JournalWatcher
                self.journal = JournalWatcher()
                self._start_eddn()
                self._start_commander()
                if self.journal.current:
                    self.ui_events.append(("ship", self.journal.current))
                    from .binds_import import elite_running
                    if not elite_running():
                        self.apply_ship_hud(self.journal.current, startup=True)
                        self._finish_hud_check()
                        self._reset_classic_once()
                return
            self._poll_status()
            for kind, data in self.journal.poll():
                if kind == "ship":
                    self.ui_events.append(("ship", data))
                    self.apply_ship_hud(data)
                elif kind == "shutdown":
                    self._hud_after_exit()
                elif kind == "location":
                    self.ui_events.append(("location", data))
                    self._riches_arrived(data)
                elif kind in ("body_scanned", "body_mapped"):
                    if self.riches is not None and self.riches.mark_body(data, kind == "body_mapped"):
                        self._save_riches()
                        self.ui_events.append(("riches_progress", None))
            self._poll_cargo()                    # after the journal lines, so the file has the last word
        except Exception as e:     # the journal is a nice-to-have; never break listening
            self.log(f"Couldn't read Elite's journal: {e}", "dim")

    def _poll_status(self):
        """Status.json changes several times a second while you move; read it only when it has changed."""
        from .journal import read_status
        try:
            p = self.journal.dir / "Status.json"
            m = p.stat().st_mtime
        except (OSError, AttributeError, TypeError):
            return
        if m == getattr(self, "_status_mtime", None):
            return
        self._status_mtime = m
        st = read_status(self.journal.dir)
        if st:
            self.commander.status(st)
            if getattr(self, "eddn", None) is not None:
                self.eddn.status(st)

    def _start_commander(self):
        """Materials, mining, earnings, carrier and colonization, rebuilt from your recent journals in the
        background, then kept up to date as new journal lines arrive."""
        from .commander import Commander
        self.commander = Commander()
        self.journal.on_event = self._journal_event

        def work():
            from .commander import colony_history
            from .journal import journals, read_cargo
            try:
                files = journals(self.journal.dir)
                c = Commander()
                c.prime(files[-12:])
                # colonies and construction sites from all your journals (claims can be months old)
                try:
                    col = colony_history(getattr(self, "store", None), files)
                    col.docked_mid = c.colony.docked_mid
                    c.colony = col
                except Exception as e:
                    self.log(f"Couldn't read your older journals for the Colonization page: {e}", "dim")
                c.cargo_file(read_cargo(self.journal.dir))       # the hold as it is now
                self.commander = c
                self.ui_events.append(("commander", None))
            except Exception as e:
                self.log(f"Couldn't read your journals for the commander pages: {e}", "dim")
        threading.Thread(target=work, daemon=True, name="commander").start()

    def _journal_event(self, ev):
        """Every new journal line: the commander pages, and EDDN (community data) when it's switched on."""
        try:
            self.commander.feed(ev)
            if ev.get("event") in HOLD_EVENTS:
                # the hold changed: read Cargo.json again after this batch of journal lines, even if Elite
                # wrote it a moment before the line (so a purchase is never counted twice)
                self._cargo_mtime = None
        finally:
            if getattr(self, "eddn", None) is not None:
                self.eddn.feed(ev)

    def _poll_cargo(self):
        """Elite rewrites Cargo.json whenever the hold changes (its journal lines don't list the hold after the
        game loads): read it when it changes."""
        from .journal import read_cargo
        try:
            p = self.journal.dir / "Cargo.json"
            m = p.stat().st_mtime
        except (OSError, AttributeError, TypeError):
            return
        if m == getattr(self, "_cargo_mtime", None):
            return
        c = read_cargo(self.journal.dir)
        if c is None:
            return                                 # mid-write: try again next time
        self._cargo_mtime = m
        self.commander.cargo_file(c)

    def _start_eddn(self):
        """Community data: send exploration and station data from the journal to EDDN, like ED Market Connector.
        Only lines Elite writes from now on; the session so far just tells it where you are."""
        from . import __version__, eddn
        self.eddn = eddn.Sender(__version__, enabled=lambda: bool(self.settings.get("eddn", True)),
                                log=self.log)
        self.eddn.prime(self.journal.session)

    def current_ship(self):
        return self.journal.current if self.journal else None

    def whereabouts(self):
        if self.journal is None:
            self.poll_journal()
        if self.journal is not None:
            return self.journal.where
        from .finder import Whereabouts
        return Whereabouts()

    def _reset_classic_once(self):
        """Once (1.19.2): put Elite's own HUD color setting back to standard orange. Earlier versions changed it
        per ship, and it mixes with the mod's colors. Backed up first; the Classic tab can still set it."""
        from . import hudcolor as hc
        try:
            store = hc.ThemeStore()
            if store.data.get("classic_reset_1192"):
                return
            if hc.preset_name(hc.read_matrix()) != hc.DEFAULT_THEME:
                hc.write_matrix(hc.IDENTITY)
                self.log("Elite's own HUD color setting is back to standard orange (it was set by the Classic "
                         "method and mixes with the mod's colors). The old one is backed up.", "good")
            store.data["classic_reset_1192"] = True
            store.save()
        except Exception:
            pass

    def _finish_hud_check(self):
        """A shader check runs for one game session: once Elite has closed, keep its results and turn the
        shader export off again (it slows loading and can cause stutters)."""
        from . import hudcolor as hc
        from . import hudmod
        try:
            res = hudmod.finish_check(hc.ThemeStore().data.get("game_dir"))
        except Exception:
            return
        if res:
            self.log(f"HUD mod shader check finished ({res['total']} shaders seen) and switched off so the "
                     "game loads at full speed. See the results under Ship HUD color > Shader check.", "good")

    def _hud_after_exit(self):
        """Elite has quit. Once its process is gone, save the HUD theme again, in case the game wrote its own
        settings back on the way out. Then the theme for the ship you were flying shows next launch."""
        ship = self.current_ship()
        if not ship:
            return

        def work():
            from .binds_import import elite_running
            for _ in range(45):                      # up to 90 s for the game to close
                time.sleep(2)
                if not elite_running():
                    self.apply_ship_hud(ship, startup=True)
                    self._finish_hud_check()
                    self._reset_classic_once()
                    return
        threading.Thread(target=work, daemon=True, name="hud-after-exit").start()

    def apply_ship_hud(self, ship, startup: bool = False):
        """Apply the HUD theme for this ship through VoxPilot's HUD mod (fades in straight away). Without the
        mod nothing happens: the Classic method has one color for every ship."""
        from . import hudmod
        from . import hudcolor as hc
        store = hc.ThemeStore()
        if not (store.data.get("auto", True) and self.settings.get("hud_auto_apply", True)):
            return
        name = store.theme_for(ship)
        if not name:
            return
        before = store.data.get("game_dir")
        game = hudmod.use_mod(store.data)
        if store.data.get("game_dir") != before:
            store.save()
        if game is not None:
            self._apply_ship_hud_mod(store, game, ship, name, startup)
        # per-ship themes only work through the mod: the Classic method (Elite's own color file) keeps one
        # color for every ship and is never changed on a ship switch

    def _apply_ship_hud_mod(self, store, game, ship, name, startup):
        """Per-ship theme through VoxPilot's HUD mod: a preset key fades it in with no reload; anything else
        is written to the mod's settings and reloaded (a quick settings reload, not a shader rebuild)."""
        from . import hudmod
        m = store.theme(name)
        if not m:
            return
        try:
            res = hudmod.apply_theme(store.data, game, m, name, store.theme)
        except Exception as e:
            self.log(f"Couldn't apply the HUD theme for your {ship.type_name}: {e}", "warn")
            return
        store.data["applied_mod"] = name
        store.save()
        if not res["key"]:
            return
        from .binds_import import elite_running
        if not elite_running():
            return                                   # d3dx.ini already starts with it
        hudmod.press(res["key"], self.kb)
        if startup:
            return
        self.log(f'🎨 HUD theme "{name}" for your {ship.label}.', "good")
        self.ui_events.append(("hud_live", {"theme": name, "ship": ship.label}))

    # ---- station finder ------------------------------------------------------------
    def _finder_word(self, word):
        """Which crew member answers: the one you called, else the one awake, else the finder role."""
        if word:
            return word
        if self.matcher.awake_word:
            return self.matcher.awake_word
        want = self.settings.get("finder_role") or "navigator"
        return want if self.role(want) else None

    # spoken searches can arrive in pieces: people pause mid-sentence ("find the nearest station with ...
    # five slot gatling guns") and the recognizer ends the utterance at the pause. An unfinished search is
    # held, the next thing you say is joined on, and the crew only asks once you've actually gone quiet.
    PENDING_PROMPT_AFTER = 2.2   # seconds of quiet before "What should I look for, sir?"
    PENDING_GIVE_UP = 10.0       # seconds after the prompt
    RESULTS_WINDOW = 15.0        # seconds after results when "the second one" opens the galaxy map for it

    def _set_followup(self):
        until = max(self.finder_window, self.finder_pending["until"] if self.finder_pending else 0.0)
        if self.listener is not None:
            self.listener.options["finder_followup"] = until

    def voice_search(self, word, text, plot=False):
        if self.settings.get("mode") == "activation" and not word and not self.matcher.is_awake():
            self.log("Heard a search, but no activation word. Say e.g. \"navigator, find ...\".", "dim")
            return
        from . import finder
        word = self._finder_word(word)
        self.matcher.sleep()
        self._pending_wake = None
        self.ui_events.append(("crew", ("idle",)))
        if finder.incomplete(text):
            now = time.monotonic()
            self.finder_pending = {"text": text, "word": word, "plot": plot, "t0": now, "prompted": False,
                                   "until": now + self.PENDING_PROMPT_AFTER + self.PENDING_GIVE_UP}
            self._set_followup()
            self.log(f'🔎 "{text}"… waiting for what to look for.', "wake")
            self.ui_events.append(("crew", ("prompt", word)))
            return
        self._run_voice_search(word, text, plot)

    def _run_voice_search(self, word, text, plot):
        self.finder_pending = None
        self._set_followup()
        self.last_command = ("take me to " if plot else "find ") + text
        self.find(text, word=word, spoken=True, plot=plot)

    def voice_followup(self, word, text):
        """Something said while the crew is waiting on you (no activation word needed)."""
        from . import finder
        p = self.finder_pending
        if p is not None:
            joined = (p["text"] + " " + text).strip()
            if finder.incomplete(joined) and not p["prompted"]:
                p["text"], p["t0"] = joined, time.monotonic()      # still going: keep waiting
                return
            if finder.incomplete(joined):
                self.say_line(p["word"], "search.no_item")
                self.log(f'Station finder: nothing to look for in "{joined}".', "warn")
                self.finder_pending = None
                self._set_followup()
                return
            self._run_voice_search(word or p["word"], joined, p["plot"])
            return
        if time.monotonic() < self.finder_window:
            n = finder.bare_plot(text)
            if n is not None:
                self.voice_plot(word or self._finder_word(None), n, need_word=False)
            elif not finder.incomplete(text):          # "now look for gold" / "what about a python"
                self._run_voice_search(word or self._finder_word(None), text, False)

    def _wake_ack(self, word):
        self._pending_wake = None
        ack = self.settings.get("ack", "voice")
        if ack == "beep":
            actions.beep()
        elif ack == "voice":
            self.role_line(word, "wake")

    def _wake_tick(self):
        """Say the held-back wake line once you've paused after the activation word (and haven't
        carried straight on with a command)."""
        if self._pending_wake is None:
            return
        word, t0 = self._pending_wake
        if not self.matcher.is_awake() or self.matcher.awake_word != word:
            self._pending_wake = None        # a command, search or stop phrase came first
            return
        now = time.monotonic()
        delay = float(self.settings.get("wake_ack_delay", 0.9) or 0)
        quiet = now - self._last_voice >= 0.45
        if (now - t0 >= delay and quiet) or now - t0 >= delay + 1.6:
            self._wake_ack(word)

    def _finder_tick(self):
        p = self.finder_pending
        if p is None:
            return
        now = time.monotonic()
        if not p["prompted"]:
            # only ask once you've stopped talking
            if now - p["t0"] > self.PENDING_PROMPT_AFTER and now - self._last_voice > 1.2:
                p["prompted"] = True
                p["until"] = now + self.PENDING_GIVE_UP
                self._set_followup()
                line = self.say_line(p["word"], "search.what") if self.settings.get("finder_speak", True) else None
                self.log((f'🗣 "{line}" ' if line else "") + "(say what to look for, no activation word needed)",
                         "wake")
        elif now > p["until"] and now - self._last_voice > 1.5:
            self.finder_pending = None
            self._set_followup()
            self.ui_events.append(("crew", ("idle",)))
            self.log("Station search canceled (nothing said).", "dim")

    def find(self, text, word=None, spoken=False, on_done=None, plot=False, query=None, searcher=None):
        """Run a station search in the background. Results arrive as a ("finder", SearchResult) UI event.
        query: a ready-made finder.Query (e.g. from the mining or colonization pages). searcher(ref, coords,
        need_pad) -> SearchResult replaces the normal search (where to buy a loadout)."""
        from . import finder
        q = query or finder.parse(text)
        if q.empty() and not searcher:
            msg = "I didn't catch what to look for. Try a module, ship, commodity or service."
            self.log(f'Station finder: {msg} (heard "{text}")', "warn")
            if spoken and self.settings.get("finder_speak", True):
                self.say_line(word, "search.empty")
            return None
        where = self.whereabouts()
        ref = where.system or "Sol"
        need = finder.pad_for_ship(where.ship_kind)
        self.log(f"🔎 Searching for {q.describe()} near {ref}"
                 + (f" (your ship needs a {dict(S='small', M='medium', L='large')[need]} pad)" if need else "")
                 + "…", "info")
        if spoken and self.settings.get("finder_speak", True):
            self.say_line(word, "search.searching")
        self.finder_busy = True
        self.finder_text = " ".join((text or "").split())
        self.ui_events.append(("finder_busy", (q, self.finder_text, spoken)))

        def work():
            try:
                res = searcher(ref, where.coords, need) if searcher else \
                    finder.search(q, ref_system=ref, ref_coords=where.coords, need_pad=need)
            except Exception as e:
                res = finder.SearchResult(q, [], ref, f"Search failed: {e}")
            res.word = word
            self.finder_result = res
            if not res.error:
                try:
                    self.store.save_finder_last(finder.result_to_dict(res))
                except OSError:
                    pass
            self.finder_busy = False
            if res.error:
                self.log(f"Station finder: {res.error}", "warn")
            elif res.stations:
                s = res.stations[0]
                self.log(f"🔎 {len(res.stations)} stations. Nearest: {s.name}, {s.system} ({s.distance:.1f} ly).",
                         "good")
            else:
                self.log(f"🔎 No stations found with {q.describe()}.", "warn")
            for n in q.notes:
                self.log(n, "dim")
            if spoken and self.settings.get("finder_speak", True) and not (plot and res.stations):
                line = voicelines.search_summary(self.settings, self.replies, res)
                if line:
                    self.say_as(word, line, live=True)
            if spoken:
                self.finder_window = time.monotonic() + self.RESULTS_WINDOW
                self._set_followup()
            self.ui_events.append(("finder", (res, spoken)))
            if plot and res.stations:
                self.ui_events.append(("finder_plot", (res.stations[0], word)))
            if on_done:
                on_done(res)
        threading.Thread(target=work, daemon=True, name="finder").start()
        return q

    def find_build(self, lo):
        """Where to buy a loadout: nearest outfitters ranked by how much of it they stock."""
        from . import finder, loadout as L
        items, seen = [], set()
        for key, f in lo.fitted.items():
            m = L.module(f.id) if f else None
            if not m or not m.get("cost") or not m.get("symbol") or m["symbol"] in seen:
                continue
            seen.add(m["symbol"])
            items.append((m["symbol"], L.module_name(m)))
        label = f"the modules for {lo.name}" if lo.name != lo.info["name"] else f"the modules for this {lo.info['name']}"
        need = lo.info.get("pad")
        q = finder.Query(services=["Outfitting"], label=label)
        return self.find(label, query=q, searcher=lambda ref, coords, _need: finder.search_build(
            items, label, ref_system=ref, ref_coords=coords, need_pad=need))

    def _load_last_search(self):
        from . import finder
        d = self.store.load_finder_last()
        if d:
            self.finder_result = finder.result_from_dict(d)

    def clear_search(self):
        """Forget the last search results (also the saved copy)."""
        self.finder_result = None
        self.finder_text = ""
        self.finder_window = 0.0
        self.finder_pending = None
        self._set_followup()
        self.store.clear_finder_last()
        self.ui_events.append(("finder_cleared", None))
        self.log("Station search results cleared.", "info")

    # ---- road to riches ------------------------------------------------------------------
    def _load_riches(self):
        from . import riches
        d = self.store.load_data("riches_route")
        self.riches = riches.from_dict(d) if d else None

    def _save_riches(self):
        from . import riches
        if self.riches is not None:
            try:
                self.store.save_data("riches_route", riches.to_dict(self.riches))
            except OSError:
                pass

    def riches_settings(self):
        """Your planner choices, with the start and jump range filled in from the journal."""
        from . import riches
        st = riches.Settings(**{k: v for k, v in (self.settings.get("riches") or {}).items()
                                if k in riches.Settings.__dataclass_fields__})
        w = self.whereabouts()
        if not st.start and w.system:
            st.start = w.system
        if w.jump_range and not (self.settings.get("riches") or {}).get("jump_range_set"):
            st.jump_range = w.jump_range
        return st

    def riches_plan(self, st=None, spoken=False, word=None):
        """Plan a route in the background. Arrives as a ("riches", Route) UI event."""
        from . import riches
        if self.riches_busy:
            return
        st = st or self.riches_settings()
        word = word or ("navigator" if self.role("navigator") else self._finder_word(None))
        if not st.start:
            msg = "I don't know where we are, sir. Start Elite, or type a start system."
            self.log("Road to Riches: " + msg.replace(", sir", ""), "warn")
            if spoken:
                self.say_line(word, "riches.no_start")
            return
        self.riches_busy = True
        self.ui_events.append(("riches_busy", st))
        self.log(f"💰 Planning a Road to Riches route from {st.start} ({st.jump_range:g} ly jumps, "
                 f"{st.radius:g} ly radius, {st.max_systems} systems)…", "info")
        if spoken:
            self.say_line(word, "riches.planning")

        def work():
            try:
                route = riches.plan(st)
            except Exception as e:
                route = riches.Route(st, [], f"Planning failed: {e}")
            self.riches_busy = False
            if not route.error:
                self.riches = route
                self._save_riches()
                n = len([s for s in route.systems if s.bodies])
                self.log(f"💰 Road to Riches: {n} systems, {route.total_jumps} jumps, about "
                         f"{riches.credits(route.total_value)} credits.", "good")
                nxt = route.next_system()
                if spoken and nxt:
                    self.say_line(word, "riches.ready", systems=n, value=riches.spoken_credits(route.total_value),
                                  first=nxt.name)
            else:
                self.log("Road to Riches: " + route.error, "warn")
                if spoken:
                    self.say_line(word, "riches.failed", error=route.error)
            self.ui_events.append(("riches", route))
        threading.Thread(target=work, daemon=True, name="riches").start()

    def riches_next(self, spoken=False, word=None, system=None):
        """Open the galaxy map for the next stop (or a chosen one), its name copied."""
        from . import riches
        word = word or ("navigator" if self.role("navigator") else self._finder_word(None))
        r = self.riches
        if r is None or not r.systems:
            if spoken:
                self.say_line(word, "riches.no_route")
            self.log("Road to Riches: plan a route first.", "warn")
            return False
        nxt = next((s for s in r.systems if s.name == system), None) if system else r.next_system()
        if nxt is None:
            if spoken:
                self.say_line(word, "riches.done")
            self.log("Road to Riches: every stop reached.", "good")
            return False
        idx = r.systems.index(nxt) + 1
        worth = riches.spoken_credits(nxt.value(r.settings.use_mapping))
        line = ("riches.next", dict(system=nxt.name, stop=idx, stops=len(r.systems), bodies=len(nxt.bodies),
                                    value=worth))
        self.last_command = f"road to riches: {nxt.name}"
        self.ui_events.append(("riches_pick", nxt.name))
        return self.open_galaxy_map(nxt.name, word=word, from_click=not spoken, line=line if spoken else None)

    def _riches_arrived(self, system):
        from . import riches
        r = self.riches
        if r is None or not r.mark_arrived(system):
            return
        self._save_riches()
        self.ui_events.append(("riches_progress", None))
        here = next((s for s in r.systems if s.name.lower() == (system or "").lower()), None)
        if here and here.bodies and self.settings.get("riches_announce", True):
            kinds = ", ".join(sorted({b.kind.lower() for b in here.bodies}))
            word = "navigator" if self.role("navigator") else None
            n = len(here.bodies)
            self.say_line(word, "riches.arrived", voiced=False, stop=r.systems.index(here) + 1, bodies=n,
                          bodies_text=f"{n} {'body' if n == 1 else 'bodies'}",
                          task="map" if r.settings.use_mapping else "scan", kinds=kinds,
                          value=riches.spoken_credits(here.value(r.settings.use_mapping)))

    def clear_riches(self):
        self.riches = None
        self.store.clear_data("riches_route")
        self.ui_events.append(("riches_cleared", None))
        self.log("Road to Riches route cleared.", "info")

    def voice_plot(self, word, target, need_word=True):
        """"Navigator, plot a course to the nearest station / the second one / Jameson Memorial": opens the galaxy
        map with that system copied (VoxPilot no longer plots the route itself)."""
        if need_word and self.settings.get("mode") == "activation" and not word and not self.matcher.is_awake() \
                and time.monotonic() > self.finder_window:
            return
        from . import finder
        word = self._finder_word(word)
        self.matcher.sleep()
        self.ui_events.append(("crew", ("idle",)))
        res = self.finder_result
        if not res or not res.stations:
            self.say_line(word, "search.nothing_to_plot")
            self.log("Galaxy map: search for a station first.", "warn")
            return
        st = finder.pick_station(res.stations, target)
        if st is None:
            if isinstance(target, int):
                self.say_line(word, "search.only_n", count=len(res.stations))
                self.log(f"Galaxy map: there are only {len(res.stations)} results.", "warn")
            else:
                self.say_line(word, "search.not_found", target=target)
                self.log(f'Galaxy map: "{target}" isn\'t in the last results.', "warn")
            return
        self.finder_window = 0.0
        self._set_followup()
        self.last_command = f"galaxy map: {st.name}"
        self.ui_events.append(("finder_pick", res.stations.index(st)))
        self.open_galaxy_map(st, word=word)

    def elite_binds(self) -> dict:
        """{EliteBind: action} from your active Elite controls file, plus the profile's own keys."""
        out = {}
        self._binds_other = {}
        for c in self.profile.get("commands", []):
            if c.get("ed_bind") and c.get("actions"):
                a = c["actions"][0]
                if a.get("type") in ("key", "joy"):
                    out[c["ed_bind"]] = dict(a, times=1)
        try:
            from . import binds_import as bi
            path = self.settings.get("binds_path") or bi.find_active_binds()[0]
            if path:
                parsed = bi.parse_binds_full(path)
                for name, b in parsed.usable.items():
                    out.setdefault(name, b.action())
                self._binds_other = {k: v for k, v in parsed.other_device.items() if k not in out}
        except Exception:
            pass
        return out

    def open_galaxy_map(self, station, word=None, from_click=False, line=None):
        """Open Elite's galaxy map with the station's system name on the clipboard (Ctrl+V in the map's search),
        so you can find it and plot the route yourself. If you're already docked there, say so instead.
        from_click: you clicked a button (not a voice command), so the spoken lines follow "speak for actions
        that aren't voice commands". line: (voice line key, values) to say instead of "Galaxy map open"."""
        voiced = not from_click
        from . import finder
        system = station.system if hasattr(station, "system") else str(station)
        name = getattr(station, "name", "") or ""
        where = self.whereabouts()
        here = finder.same_system(where.system, system)
        if here and name and where.docked_at and finder.same_system(where.docked_at, name):
            if self.settings.get("finder_speak", True):
                self.say_line(word or self._finder_word(None), "map.docked", voiced, station=name)
            self.log(f"🧭 You're already docked at {name}.", "good")
            return True
        copied = keys.set_clipboard(system)
        status = self._read_status()
        focus = status.get("GuiFocus") if status else None
        acts, problems = finder.map_actions(self.elite_binds(), focus=focus,
                                            vehicle=finder.vehicle_from_status(status),
                                            other_device=getattr(self, "_binds_other", {}))
        for pr in problems:
            self.log(pr, "warn")
        if self.test_mode:
            pass                       # nothing is pressed, so Elite doesn't need to be open
        elif from_click and keys.IS_WINDOWS:
            if not keys.focus_elite():
                self.log(f"Elite isn't running. {system} is copied: paste it into the galaxy map search.", "warn")
                return False
        elif keys.IS_WINDOWS and not keys.elite_is_active():
            self.log(f"Elite isn't the active window, so I didn't open the galaxy map. {system} is copied "
                     "(Ctrl+V in the galaxy map search).", "warn")
            return False
        if acts:
            self.executor.run({"id": "__galaxy_map__", "actions": [{"type": "wait", "ms": 300}] + acts})
        if here and name:
            line = ("map.in_system", dict(system=system, station=name))
            note = (f"🧭 {name} is in {system}, the system you're in: pick it in your navigation panel. "
                    "Galaxy map " + ("already open" if focus == finder.GALAXY_MAP else "opened") + ".")
        else:
            line = line or ("map.opened", dict(system=system))
            note = ("🧭 Galaxy map " + ("already open" if focus == finder.GALAXY_MAP else "opened")
                    + (f": {system} is copied, paste it into the search with Ctrl+V and plot the route."
                       if copied else f" for {system}."))
        if self.settings.get("finder_speak", True):
            self.say_line(word or self._finder_word(None), line[0], voiced, **line[1])
        self.log(note + (" (test mode: key presses only listed)" if self.test_mode else ""), "good")
        return True

    def _read_status(self) -> dict | None:
        """Elite's Status.json, retrying briefly if it was caught mid-write. None if there isn't one."""
        from . import journal as jr
        d = self.journal.dir if self.journal else jr.journal_dir()
        if not (d / "Status.json").is_file():
            return None
        for _ in range(4):
            st = jr.read_status(d)
            if st:
                return st
            time.sleep(0.03)
        return None

    def _gui_focus(self):
        """Which screen has focus in Elite right now (Status.json GuiFocus), or None if unknown."""
        st = self._read_status()
        return int(st.get("GuiFocus", 0) or 0) if st else None

    def shutdown(self):
        self.hotkeys.stop()
        try:
            self.vr.stop()
        except Exception:
            pass
        self.stop_listening()
        self.save_profile()
        self.save_settings()
        self.speaker.stop()
        self.joystick.close()
        try:
            from . import systemvoice
            systemvoice._win.close()
        except Exception:
            pass
