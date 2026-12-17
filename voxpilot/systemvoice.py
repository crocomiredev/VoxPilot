"""Free, offline, non-AI voices: Windows' built-in voices and (optionally) eSpeak NG. On Linux / the Steam
Deck the free voice is eSpeak NG, bundled with VoxPilot (see linux.py), and "" means its US voice.

Used for everything the station finder says (search results, "galaxy map's open…"), so those lines never
go to ElevenLabs, and for any crew role you set to "use the free voice for all lines".

Voice ids:
    ""                          Windows' default voice
    "win:Microsoft David Desktop"   a Windows (SAPI) voice by name
    "espeak:en-us+robosoft"     an eSpeak NG voice/variant (free, open source, classic robotic sound)
Nothing is sent anywhere: both run on this PC.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass

IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
NO_WINDOW = 0x08000000

ESPEAK_PRESETS = [
    ("espeak:en-us", "eSpeak NG · US male"),
    ("espeak:en-gb", "eSpeak NG · UK male"),
    ("espeak:en-us+f3", "eSpeak NG · US female"),
    ("espeak:en-us+robosoft", "eSpeak NG · robot (old-school computer)"),
    ("espeak:en-gb+m7", "eSpeak NG · deep UK"),
]


@dataclass
class SysVoice:
    id: str
    label: str


def find_espeak() -> str | None:
    exe = shutil.which("espeak-ng") or shutil.which("espeak")
    if exe:
        return exe
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
        p = os.path.join(base, "eSpeak NG", "espeak-ng.exe")
        if os.path.isfile(p):
            return p
    return None


# One long-lived PowerShell helper speaks with Windows' voices (System.Speech). It runs in its own process,
# so nothing else in VoxPilot can upset it, and it stays loaded so each line starts at once.
_WIN_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
try {
  Add-Type -AssemblyName System.Speech
  $s = New-Object System.Speech.Synthesis.SpeechSynthesizer
  $s.SetOutputToDefaultAudioDevice()
  $default = $s.Voice.Name
  [Console]::Out.WriteLine("READY`t" + $default)
  [Console]::Out.Flush()
  while ($true) {
    $l = [Console]::In.ReadLine()
    if ($l -eq $null) { break }
    $p = $l.Split("`t")
    try {
      if ($p[0] -eq 'LIST') {
        $names = @($s.GetInstalledVoices() | Where-Object { $_.Enabled } | ForEach-Object { $_.VoiceInfo.Name })
        [Console]::Out.WriteLine("VOICES`t" + ($names -join '|'))
      } elseif ($p[0] -eq 'SAY') {
        $voice = $p[1]
        try { if ($voice) { $s.SelectVoice($voice) } else { $s.SelectVoice($default) } } catch { $s.SelectVoice($default) }
        $s.Rate = [int]$p[2]
        $s.Speak([System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($p[3])))
        [Console]::Out.WriteLine("DONE")
      }
    } catch {
      [Console]::Out.WriteLine("ERR`t" + $_.Exception.Message)
    }
    [Console]::Out.Flush()
  }
} catch {
  [Console]::Out.WriteLine("FATAL`t" + $_.Exception.Message)
  [Console]::Out.Flush()
}
"""


class _WinHelper:
    def __init__(self):
        import threading
        self.proc = None
        self.lines = None
        self.lock = threading.Lock()
        self.default = ""
        self.error = ""

    def _start(self) -> bool:
        import base64
        import queue
        import threading
        if self.proc is not None and self.proc.poll() is None:
            return True
        enc = base64.b64encode(_WIN_SCRIPT.encode("utf-16-le")).decode()
        try:
            self.proc = subprocess.Popen(
                ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", enc],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                encoding="utf-8", creationflags=NO_WINDOW)
        except OSError as e:
            self.error = str(e)
            return False
        self.lines = queue.Queue()
        proc, q = self.proc, self.lines

        def reader():
            for line in proc.stdout:
                q.put(line.rstrip("\r\n"))
            q.put(None)
        threading.Thread(target=reader, daemon=True, name="windows-voice").start()
        kind, rest = self._read(20)
        if kind != "READY":
            self.error = rest or "Windows speech didn't start"
            self.close()
            return False
        self.default = rest
        return True

    def _read(self, timeout: float):
        import queue
        try:
            line = self.lines.get(timeout=timeout)
        except queue.Empty:
            return "TIMEOUT", ""
        if line is None:
            return "EOF", ""
        kind, _, rest = line.partition("\t")
        return kind, rest

    def _ask(self, line: str, want: tuple, timeout: float):
        with self.lock:
            for attempt in (1, 2):          # restart once if the helper died
                if not self._start():
                    return "FAIL", self.error
                try:
                    self.proc.stdin.write(line + "\n")
                    self.proc.stdin.flush()
                except OSError:
                    self.close()
                    continue
                while True:
                    kind, rest = self._read(timeout)
                    if kind in want or kind in ("ERR",):
                        return kind, rest
                    if kind in ("EOF", "TIMEOUT", "FATAL"):
                        self.close()
                        if kind == "TIMEOUT":
                            return kind, "Windows speech didn't answer"
                        break
            return "FAIL", self.error or "Windows speech isn't available"

    def say(self, text: str, voice: str, rate: int) -> tuple[bool, str]:
        import base64
        b64 = base64.b64encode(text.encode("utf-8")).decode()
        sapi_rate = max(-10, min(10, (int(rate) - 190) // 12))
        kind, rest = self._ask(f"SAY\t{voice}\t{sapi_rate}\t{b64}", ("DONE",), timeout=max(20, len(text) / 5))
        return kind == "DONE", rest

    def voices(self) -> list[str]:
        kind, rest = self._ask("LIST", ("VOICES",), timeout=15)
        return [v for v in rest.split("|") if v] if kind == "VOICES" else []

    def close(self):
        if self.proc is not None:
            try:
                self.proc.kill()
            except Exception:
                pass
        self.proc = None


_win = _WinHelper()


def windows_voices() -> list[str]:
    """Names of the Windows voices installed on this PC."""
    if not IS_WINDOWS:
        return []
    return _win.voices()


def _bundled_espeak() -> bool:
    if not IS_LINUX:
        return False
    from . import linux
    return linux.has_espeak()


def list_voices() -> list[SysVoice]:
    """Every free voice available here (slow-ish on Windows: call it off the GUI thread)."""
    if IS_LINUX:
        return [SysVoice("", "Default voice (eSpeak NG · US)")] + [SysVoice(i, label) for i, label in ESPEAK_PRESETS
                                                                   if i != "espeak:en-us"]
    out = [SysVoice("", "Windows default voice")]
    out += [SysVoice("win:" + n, f"Windows · {n.replace('Microsoft ', '').replace(' Desktop', '')}")
            for n in windows_voices()]
    if find_espeak():
        out += [SysVoice(i, label) for i, label in ESPEAK_PRESETS]
    return out


def label_for(voice_id: str) -> str:
    if not voice_id:
        return "Default voice (eSpeak NG · US)" if IS_LINUX else "Windows default voice"
    if voice_id.startswith("win:"):
        return "Windows · " + voice_id[4:].replace("Microsoft ", "").replace(" Desktop", "")
    return next((label for i, label in ESPEAK_PRESETS if i == voice_id), voice_id.replace("espeak:", "eSpeak NG · "))


def _wpm(rate: int) -> int:
    """VoxPilot's rate setting (words per minute, ~190 = normal) for eSpeak."""
    return max(80, min(400, int(rate * 0.9)))


def speak(text: str, voice_id: str = "", rate: int = 190, engine=None, log=None) -> bool:
    """Say text with a free voice, waiting until it's finished. Returns False if that voice isn't available
    (the caller can fall back to Windows' default voice). engine: unused (kept for compatibility)."""
    if not text:
        return True
    if IS_LINUX and (not voice_id or voice_id.startswith("espeak:") or voice_id.startswith("win:")):
        from . import linux
        v = voice_id[7:] if voice_id.startswith("espeak:") else "en-us"     # a Windows voice: the default here
        if linux.has_espeak():
            ok = linux.espeak.speak(text, v or "en-us", _wpm(rate))
            if not ok and log:
                log(f"Free voice couldn't speak ({linux.espeak.err or 'no audio player'}).", "warn")
            return ok
        exe = find_espeak()
        if exe:
            subprocess.run([exe, "-v", v or "en-us", "-s", str(_wpm(rate)), text], timeout=60,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        if log:
            log(f"[speech] {text}  (the free voice isn't installed: run steamdeck/install.sh again)", "warn")
        return False
    if voice_id.startswith("espeak:"):
        exe = find_espeak()
        if not exe:
            return False
        args = [exe, "-v", voice_id[7:] or "en-us", "-s", str(_wpm(rate)), text]
        subprocess.run(args, timeout=60, creationflags=NO_WINDOW if IS_WINDOWS else 0,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    name = voice_id[4:] if voice_id.startswith("win:") else ""
    if IS_WINDOWS:
        ok, why = _win.say(text, name, rate)
        if not ok and log:
            log(f"Windows voice couldn't speak ({why}).", "warn")
        return ok
    if log:
        log(f"[speech · {label_for(voice_id)}] {text}")
    return True
