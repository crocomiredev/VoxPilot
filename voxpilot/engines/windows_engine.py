"""Windows Speech Recognition engine (System.Speech), built into Windows.

This is the same desktop recogniser VoiceAttack uses. It runs offline and needs
no download. It runs in a small PowerShell helper process that prints what it
recognised. The microphone is whatever Windows has set as its default recording
device.

Grammars:
  * your command phrases (preferred; the starter profile has many natural phrasings built in),
  * station-finder grammars: dictation only *after* a search or course opener ("navigator, find ...",
    "where can I buy ...", "plot a course to ..."), so free dictation never competes with your commands,
  * plain dictation, switched on only while the navigator is waiting for the rest of a search
    (or always, if you tick "also try free dictation" - less accurate, usually not needed).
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
  # station finder: activation words, search/course openers and course targets
  $words = @(); $searchHeads = @(); $plotHeads = @(); $plotTargets = @(); $items = @(); $sizes = @(); $mounts = @()
  while ($true) {
    $l = [Console]::In.ReadLine()
    if ($l -eq $null -or $l -eq '__GO__') { break }
    $kv = $l.Split("`t", 2)
    if ($kv.Length -lt 2) { continue }
    $items = @($kv[1].Split('|') | Where-Object { $_.Trim().Length -gt 0 })
    switch ($kv[0]) {
      'WORDS' { $words = $items }
      'SEARCH' { $searchHeads = $items }
      'PLOT' { $plotHeads = $items }
      'TARGETS' { $plotTargets = $items }
      'ITEMS' { $itemList = $items }
      'SIZES' { $sizes = $items }
      'MOUNTS' { $mounts = $items }
    }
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
  function Add-VpGrammar($name, $heads, $tail, $dictation) {
    $gb2 = New-Object System.Speech.Recognition.GrammarBuilder
    $gb2.Culture = $rec.RecognizerInfo.Culture
    if ($words.Count -gt 0) {
      $wc = New-Object System.Speech.Recognition.Choices
      $wc.Add([string[]]$words)
      $gb2.Append((New-Object System.Speech.Recognition.GrammarBuilder($wc)), 0, 1)
    }
    $hc = New-Object System.Speech.Recognition.Choices
    $hc.Add([string[]]$heads)
    $gb2.Append($hc)
    if ($tail -ne $null -and $tail.Count -gt 0) {
      $tc = New-Object System.Speech.Recognition.Choices
      $tc.Add([string[]]$tail)
      $gb2.Append($tc)
    }
    if ($dictation) { $gb2.AppendDictation() }
    $g = New-Object System.Speech.Recognition.Grammar($gb2)
    $g.Name = $name
    $g.Priority = 5
    $rec.LoadGrammar($g)
  }
  try {
    # searches for known Elite things as fixed phrases (best accuracy): [word] opener [size] [mount] item
    if ($searchHeads.Count -gt 0 -and $itemList -ne $null -and $itemList.Count -gt 0) {
      $gb3 = New-Object System.Speech.Recognition.GrammarBuilder
      $gb3.Culture = $rec.RecognizerInfo.Culture
      if ($words.Count -gt 0) {
        $wc3 = New-Object System.Speech.Recognition.Choices
        $wc3.Add([string[]]$words)
        $gb3.Append((New-Object System.Speech.Recognition.GrammarBuilder($wc3)), 0, 1)
      }
      $hc3 = New-Object System.Speech.Recognition.Choices
      $hc3.Add([string[]]$searchHeads)
      $gb3.Append($hc3)
      if ($sizes.Count -gt 0) {
        $sc3 = New-Object System.Speech.Recognition.Choices
        $sc3.Add([string[]]$sizes)
        $gb3.Append((New-Object System.Speech.Recognition.GrammarBuilder($sc3)), 0, 1)
      }
      if ($mounts.Count -gt 0) {
        $mc3 = New-Object System.Speech.Recognition.Choices
        $mc3.Add([string[]]$mounts)
        $gb3.Append((New-Object System.Speech.Recognition.GrammarBuilder($mc3)), 0, 1)
      }
      $ic3 = New-Object System.Speech.Recognition.Choices
      $ic3.Add([string[]]$itemList)
      $gb3.Append($ic3)
      $g3 = New-Object System.Speech.Recognition.Grammar($gb3)
      $g3.Name = 'searchitems'
      $g3.Priority = 6
      $rec.LoadGrammar($g3)
    }
    if ($searchHeads.Count -gt 0) { Add-VpGrammar 'search' $searchHeads $null $true }
    if ($plotHeads.Count -gt 0) {
      if ($plotTargets.Count -gt 0) { Add-VpGrammar 'plot' $plotHeads $plotTargets $false }
      Add-VpGrammar 'plotname' $plotHeads $null $true
    }
  } catch {
    [Console]::Out.WriteLine("WARN`tStation finder grammar unavailable: " + $_.Exception.Message)
  }
  # plain dictation: always on only if you asked for it; otherwise only while the crew waits for you
  $dict = New-Object System.Speech.Recognition.DictationGrammar
  $dict.Name = 'dict'
  $dict.Weight = 0.6
  $dict.Priority = 0
  $rec.LoadGrammar($dict)
  $dict.Enabled = $useDictation
  # VoxPilot tells this helper (on stdin) when to switch plain dictation on and off
  $sync = [hashtable]::Synchronized(@{ cmd = $null })
  $reader = [PowerShell]::Create()
  [void]$reader.AddScript({ param($s) while ($true) { $x = [Console]::In.ReadLine(); if ($x -eq $null) { break }; $s.cmd = $x } }).AddArgument($sync)
  [void]$reader.BeginInvoke()
  # wait for the end of the whole command; longer when what you've said could be the start of a longer phrase
  $rec.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(550)
  $rec.EndSilenceTimeoutAmbiguous = [TimeSpan]::FromMilliseconds(1100)
  Register-ObjectEvent -InputObject $rec -EventName SpeechRecognized -SourceIdentifier vp_rec | Out-Null
  $rec.RecognizeAsync([System.Speech.Recognition.RecognizeMode]::Multiple)
  [Console]::Out.WriteLine("READY`t" + $rec.RecognizerInfo.Name)
  [Console]::Out.Flush()
  while ($true) {
    $c = $sync.cmd
    if ($c -ne $null) {
      $sync.cmd = $null
      if ($c -eq 'DICT 1') { $dict.Enabled = $true } elseif ($c -eq 'DICT 0') { $dict.Enabled = $useDictation }
    }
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
        # always watched: push-to-talk can be switched on while already listening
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
            dictation = "DICTATION 1" if self.options.get("windows_dictation", False) else "DICTATION 0"
            proc.stdin.write(dictation + "\n" + "\n".join(phrases) + "\n__END__\n" + self._finder_sections()
                             + "__GO__\n")
            proc.stdin.flush()
            self._dict_on = False
        except Exception as e:
            self._emit("error", f"Couldn't start Windows Speech Recognition: {e}")
            return None
        self._intent = IntentMatcher.from_grammar(grammar, self.options.get("activation_words", []),
                                                  self.options.get("groups", {}), self.options.get("disabled", []))
        self._emit("status", "Starting Windows Speech Recognition…")
        return proc

    def _finder_sections(self) -> str:
        """Search/course openers for the station-finder grammars (dictation only after one of these)."""
        if not self.options.get("finder", True):
            return ""
        from ..finder import (SAPI_MOUNTS, SAPI_PLOT_HEADS, SAPI_PLOT_TARGETS, SAPI_SEARCH_HEADS, SAPI_SIZES,
                              sapi_item_phrases)
        words = [w for w in self.options.get("activation_words", []) if w and "|" not in w]
        return ("WORDS\t" + "|".join(words) + "\n" + "SEARCH\t" + "|".join(SAPI_SEARCH_HEADS) + "\n"
                + "PLOT\t" + "|".join(SAPI_PLOT_HEADS) + "\n" + "TARGETS\t" + "|".join(SAPI_PLOT_TARGETS) + "\n"
                + "ITEMS\t" + "|".join(sapi_item_phrases()) + "\n" + "SIZES\t" + "|".join(SAPI_SIZES) + "\n"
                + "MOUNTS\t" + "|".join(SAPI_MOUNTS) + "\n")

    def _sync_dictation(self, proc):
        """Plain dictation on only while the crew is waiting for the rest of a search (or results follow-up)."""
        want = time.monotonic() < float(self.options.get("finder_followup", 0) or 0)
        if want != getattr(self, "_dict_on", False):
            self._dict_on = want
            try:
                proc.stdin.write("DICT 1\n" if want else "DICT 0\n")
                proc.stdin.flush()
            except Exception:
                pass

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
            self._sync_dictation(proc)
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
                elif kind == "WARN":
                    self._emit("warn", rest)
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
    if grammar_name in ("search", "searchitems", "plot", "plotname"):  # finder grammars
        fe = finder_event(intent, text, finder, True)
        return [(fe[0], fe[1:])] if fe and fe[0] != "followup" else []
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
