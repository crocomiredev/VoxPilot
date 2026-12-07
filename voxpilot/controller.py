"""Glue between the recogniser, the matcher, the action executor and the GUI.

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
from .replies import ReplyPicker, new_role, reply_texts, role_for
from .starter import upgrade_profile
from .voicegen import VoiceBank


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
        self.listener = None
        self.listening = False
        self.profile = None
        self.matcher = Matcher()
        self.missing_words: list[str] = []
        self.ptt_active = False
        self._ensure_profile()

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
                self.log("No speech model found. Run setup.bat (it downloads the free model).", "error")
                return False
        self.save_profile()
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
        if binds:  # Elite profile: also recognise Elite commands that aren't set up yet, to explain why
            from .starter import TEMPLATES
            opts["disabled"] += [x for t in TEMPLATES if t[0] not in binds for raw in t[3] for x in expand(raw)]
        opts["windows_dictation"] = bool(s.get("windows_dictation", True))
        return opts

    def intent(self):
        """Intent matcher for the current profile (used by the Try-a-phrase box)."""
        from .intent import IntentMatcher
        o = self._engine_options()
        return IntentMatcher.from_grammar(self.matcher.grammar(), o["activation_words"], o["groups"], o["disabled"])

    def stop_listening(self):
        if self.listener:
            self.listener.stop()
            self.listener = None
        self.listening = False
        self.matcher.sleep()
        self.ui_events.append(("crew", ("listening", False)))
        self.ui_events.append(("state", None))

    # ---- event pump (call often from the GUI thread) ---------------------
    def poll(self) -> list:
        while True:
            try:
                ev = self.events.get_nowait()
            except queue.Empty:
                break
            kind = ev[0]
            if kind == "final":
                self.heard(ev[1], ev[2])
            elif kind == "level":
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
        if r.kind == "command":
            target = (self.profile.get("target_window") or "").strip()
            if target and not simulated:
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
            self.log(f'✓ "{r.text}" → {actions.summarize(r.command["actions"])}{said}{tag}', "good")
        elif r.kind == "wake":
            self.ui_events.append(("crew", ("wake", r.wake_word)))
            self.log(f'Activation word "{r.wake_word}". Listening for '
                     f'{self.matcher.window_seconds:g}s…{tag}', "wake")
            ack = self.settings.get("ack", "voice")
            if ack == "beep":
                actions.beep()
            elif ack == "voice":
                self.role_line(r.wake_word, "wake")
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

    def say_as(self, word: str | None, line: str, force: bool = False):
        self.speaker.say(line, self.voice_ids(self.role(word)), force=force)

    def role_line(self, word: str | None, kind: str) -> str | None:
        line = self.replies.for_role(self.role(word), kind)
        if line:
            self.say_as(word, line)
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
        """(label, colour key) for the status pill."""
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

    def shutdown(self):
        self.stop_listening()
        self.save_profile()
        self.save_settings()
        self.speaker.stop()
        self.joystick.close()
