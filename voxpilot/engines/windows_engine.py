"""Windows Speech Recognition engine (System.Speech), built into Windows.

This is the same desktop recogniser VoiceAttack uses. It runs offline, needs no
download, and like Vosk only listens for your command phrases. It runs in a
small PowerShell helper process that prints recognised phrases. The microphone
is whatever Windows has set as its default recording device.

PRIVACY: Windows' desktop recogniser runs locally. VoxPilot never receives
audio from it, only the matched command phrase and a confidence score.
"""
from __future__ import annotations

import base64
import subprocess
import sys
import threading
import time

from .. import keys
from .common import BaseListener

PS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
try {
  Add-Type -AssemblyName System.Speech
  $phrases = New-Object System.Collections.Generic.List[string]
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
  $rec.LoadGrammar((New-Object System.Speech.Recognition.Grammar($gb)))
  $rec.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(350)
  Register-ObjectEvent -InputObject $rec -EventName SpeechRecognized -SourceIdentifier vp_rec | Out-Null
  $rec.RecognizeAsync([System.Speech.Recognition.RecognizeMode]::Multiple)
  [Console]::Out.WriteLine("READY`t" + $rec.RecognizerInfo.Name)
  [Console]::Out.Flush()
  while ($true) {
    $e = Wait-Event -SourceIdentifier vp_rec -Timeout 0.1
    if ($e) {
      $r = $e.SourceEventArgs.Result
      Remove-Event -EventIdentifier $e.EventIdentifier
      [Console]::Out.WriteLine("R`t" + $r.Confidence.ToString([System.Globalization.CultureInfo]::InvariantCulture) + "`t" + $r.Text)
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
            proc.stdin.write("\n".join(phrases) + "\n__END__\n")
            proc.stdin.flush()
        except Exception as e:
            self._emit("error", f"Couldn't start Windows Speech Recognition: {e}")
            return None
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
                    conf, _, text = rest.partition("\t")
                    if self.ptt_key and not self._ptt_recent():
                        continue  # push-to-talk: only accept speech while the key was held
                    try:
                        self._emit("final", text.strip(), float(conf))
                    except ValueError:
                        pass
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
