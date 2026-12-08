"""Windows Speech Recognition engine (System.Speech), built into Windows.

This is the same desktop recogniser VoiceAttack uses. It runs offline and needs
no download. It runs in a small PowerShell helper process that prints what it
recognised. The microphone is whatever Windows has set as its default recording
device.

Two grammars are loaded:
  * your command phrases (preferred), and
  * Windows' built-in offline dictation (optional, on by default), so speech that
    isn't an exact phrase ("navigator open the galaxy map") goes through VoxPilot's
    intent matcher instead of being forced onto the nearest phrase.
It also waits longer at pauses, so "navigator open…" isn't cut off after "open".

PRIVACY: Windows' desktop recogniser runs locally. VoxPilot never receives audio
from it. Dictated text is matched to a command in memory and discarded right
away: it's never shown, logged or saved.
"""
from __future__ import annotations

import base64
import subprocess
import sys
import threading
import time

from .. import keys
from ..intent import IntentMatcher
from .common import finder_event
from .common import BaseListener

PS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
try {
  Add-Type -AssemblyName System.Speech
  $phrases = New-Object System.Collections.Generic.List[string]
  $useDictation = ([Console]::In.ReadLine() -eq 'DICTATION 1')
  while ($true) {
    $l = [Console]::In.ReadLine()
    if ($l -eq $null -or $l -eq '__END__') { break }
    if ($l.Trim().Length -gt 0) { $phrases.Add($l) }
  }
  $rec = $null
  try {
    $ci = [System.Globalization.CultureInfo]::GetCultureInfo('en-US')
    $rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine($ci)
  } catch {
    $rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine
  }
  $rec.SetInputToDefaultAudioDevice()
  $choices = New-Object System.Speech.Recognition.Choices
  $choices.Add([string[]]$phrases.ToArray())
  $gb = New-Object System.Speech.Recognition.GrammarBuilder
  $gb.Culture = $rec.RecognizerInfo.Culture
  $gb.Append($choices)
  $cmd = New-Object System.Speech.Recognition.Grammar($gb)
  $cmd.Name = 'cmd'
  $cmd.Weight = 1.0
  $cmd.Priority = 10
  $rec.LoadGrammar($cmd)
  if ($useDictation) {
    $dict = New-Object System.Speech.Recognition.DictationGrammar
    $dict.Name = 'dict'
    $dict.Weight = 0.6
    $dict.Priority = 0
    $rec.LoadGrammar($dict)
  }
  # wait for the end of the whole command; longer when what you've said could be the start of a longer phrase
  $rec.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(550)
  $rec.EndSilenceTimeoutAmbiguous = [TimeSpan]::FromMilliseconds(1100)
  Register-ObjectEvent -InputObject $rec -EventName SpeechRecognized -SourceIdentifier vp_rec | Out-Null
  $rec.RecognizeAsync([System.Speech.Recognition.RecognizeMode]::Multiple)
  [Console]::Out.WriteLine("READY`t" + $rec.RecognizerInfo.Name)
  [Console]::Out.Flush()
  while ($true) {
    $e = Wait-Event -SourceIdentifier vp_rec -Timeout 0.1
    if ($e) {
      $r = $e.SourceEventArgs.Result
      Remove-Event -EventIdentifier $e.EventIdentifier
      $inv = [System.Globalization.CultureInfo]::InvariantCulture
      $alt = ''; $altc = '0'
      foreach ($a in $r.Alternates) {
        if ($a.Text -ne $r.Text -and $a.Grammar -ne $null -and $a.Grammar.Name -eq 'cmd') { $alt = $a.Text; $altc = $a.Confidence.ToString($inv); break }
      }
      $gname = 'cmd'; if ($r.Grammar -ne $null -and $r.Grammar.Name) { $gname = $r.Grammar.Name }
      [Console]::Out.WriteLine("R`t" + $gname + "`t" + $r.Confidence.ToString($inv) + "`t" + $r.Text + "`t" + $alt + "`t" + $altc)
    }
    [Console]::Out.WriteLine("L`t" + $rec.AudioLevel)
    [Console]::Out.Flush()
  }
} catch {
  [Console]::Out.WriteLine("ERR`t" + $_.Exception.Message)
  [Console]::Out.Flush()
}
"""


def available() -> tuple[bool, str]:
    if sys.platform != "win32":
        return False, "Windows only"
    return True, "Built into Windows"


class WindowsSpeechListener(BaseListener):
    def run(self):
        if sys.platform != "win32":
            self._emit("error", "Windows Speech Recognition only works on Windows.")
            return
        self._last_ptt = 0.0
        if self.ptt_key:
            threading.Thread(target=self._watch_ptt, daemon=True).start()
        grammar = self._take_grammar() or ["[unk]"]
        while not self._stop.is_set():
            proc = self._spawn(grammar)
            if proc is None:
                return
            restart = self._pump(proc)
            try:
                proc.kill()
            except Exception:
                pass
            if not restart:
                break
            grammar = self._take_grammar() or grammar
        self._emit("stopped")

    def _spawn(self, grammar):
        phrases = [p for p in grammar if p != "[unk]"]
        if not phrases:
            phrases = ["voxpilot idle"]
        enc = base64.b64encode(PS_SCRIPT.encode("utf-16-le")).decode()
        try:
            proc = subprocess.Popen(
                ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-EncodedCommand", enc],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, encoding="utf-8", creationflags=0x08000000)
            dictation = "DICTATION 1" if self.options.get("windows_dictation", True) else "DICTATION 0"
            proc.stdin.write(dictation + "\n" + "\n".join(phrases) + "\n__END__\n")
            proc.stdin.flush()
        except Exception as e:
            self._emit("error", f"Couldn't start Windows Speech Recognition: {e}")
            return None
        self._intent = IntentMatcher.from_grammar(grammar, self.options.get("activation_words", []),
                                                  self.options.get("groups", {}), self.options.get("disabled", []))
        self._emit("status", "Starting Windows Speech Recognition…")
        return proc

    def _pump(self, proc) -> bool:
        """Read results until stopped. Returns True if the grammar changed (restart needed)."""
        stop_reader = threading.Event()
        lines: list[str] = []
        lock = threading.Lock()

        def reader():
            for line in proc.stdout:
                with lock:
                    lines.append(line.rstrip("\n"))
                if stop_reader.is_set():
                    break
        threading.Thread(target=reader, daemon=True).start()
        last_level = 0.0
        while not self._stop.is_set():
            if self._grammar_dirty:
                stop_reader.set()
                return True
            with lock:
                batch, lines[:] = list(lines), []
            for line in batch:
                kind, _, rest = line.partition("\t")
                if kind == "R":
                    if self.ptt_key and not self._ptt_recent():
                        continue  # push-to-talk: only accept speech while the key was held
                    self._handle_result(rest)
                elif kind == "L":
                    now = time.monotonic()
                    if now - last_level > 0.08:
                        try:
                            self._emit("level", min(1.0, int(rest) / 60))
                        except ValueError:
                            pass
                        last_level = now
                elif kind == "READY":
                    self._emit("ready", rest or "Windows Speech")
                    self._emit("grammar", len(self._grammar) - 1, [])
                elif kind == "ERR":
                    msg = rest
                    if "recognizer" in msg.lower() or "installed" in msg.lower():
                        msg += " (Install an English speech pack: Windows Settings → Time & language → Speech.)"
                    self._emit("error", "Windows Speech Recognition: " + msg)
                    stop_reader.set()
                    return False
            if proc.poll() is not None:
                self._emit("error", "Windows Speech Recognition stopped unexpectedly.")
                return False
            time.sleep(0.03)
        stop_reader.set()
        return False

    def _handle_result(self, rest: str):
        parts = rest.split("\t")
        if len(parts) < 3:
            return
        gname, conf_s, text = parts[0], parts[1], parts[2]
        alt, alt_c = (parts[3], parts[4]) if len(parts) >= 5 else ("", "0")
        try:
            conf, alt_conf = float(conf_s), float(alt_c or 0)
        except ValueError:
            return
        if text.strip() and self.options.get("show_words"):
            self._emit("said", text.strip())             # listener ticker only; never logged or saved
        for kind, payload in decide_windows(self._intent, gname, text.strip(), conf, alt.strip(), alt_conf,
                                              bool(self.options.get("finder", True)),
                                              time.monotonic() < float(self.options.get("finder_followup", 0) or 0)):
            self._emit(kind, *payload)
        text = None  # dictated text discarded here

    def _watch_ptt(self):
        was = False
        while not self._stop.is_set():
            down = keys.is_key_down(self.ptt_key) if self.ptt_key else False
            if down:
                self._last_ptt = time.monotonic()
            if down != was:
                self._emit("ptt", down)
                was = down
            time.sleep(0.03)

    def _ptt_recent(self) -> bool:
        return time.monotonic() - self._last_ptt < 1.5


def decide_windows(intent: IntentMatcher, grammar_name: str, text: str, conf: float,
                   alt: str = "", alt_conf: float = 0.0, finder: bool = True, followup: bool = False) -> list:
    """Pure decision logic (unit-tested). Returns a list of (event, payload-tuple)."""
    if not text:
        return []
    if grammar_name == "dict":
        fe = finder_event(intent, text, finder, followup)
        if fe:
            return [(fe[0], fe[1:])]
        m = intent.match(text)
        if m.phrase:
            return [("final", (m.phrase, round(m.score, 3)))]
        if m.disabled:
            return [("disabled", (m.disabled,))]
        if m.unclear:
            return [("unclear", ([p for p, _ in m.candidates[:2]],))]
        if m.addressed:
            return [("nomatch", ())]
        return []
    # command grammar: watch for near-ties between two different commands
    if alt and conf < 0.8 and conf - alt_conf < 0.08:
        wa, ra = intent.split_word(text)
        wb, rb = intent.split_word(alt)
        if (wa, intent.groups.get(ra, ra)) != (wb, intent.groups.get(rb, rb)):
            return [("unclear", ([text, alt],))]
    return [("final", (text, conf))]
