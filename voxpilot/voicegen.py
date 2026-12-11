"""ElevenLabs voices for spoken replies, cached on disk so they play instantly and offline.

PRIVACY: only the *reply text* (e.g. "Deploying hardpoints, sir.") is sent to
ElevenLabs to make a clip. Your microphone audio is never sent: this module
doesn't touch the microphone or the recogniser at all. Each clip is made once,
saved under data/voice_cache, and replayed from there afterwards.

Your API key is stored encrypted with Windows DPAPI, so only your Windows
account can read it.
"""
from __future__ import annotations

import base64
import hashlib
import json
import shutil
import struct
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

from .profiles import DATA_DIR
from . import net

API = "https://api.elevenlabs.io/v1"
SAMPLE_RATE = 22050
CACHE_DIR = DATA_DIR / "voice_cache"
MODELS = [
    ("eleven_multilingual_v2", "Multilingual v2: most natural"),
    ("eleven_flash_v2_5", "Flash v2.5: fastest, half the credits"),
    ("eleven_turbo_v2_5", "Turbo v2.5: fast, good quality"),
    ("eleven_v3", "v3: most expressive (best for the AI voice)"),
]
VOICE_SETTINGS = {"stability": 0.5, "similarity_boost": 0.75, "style": 0.15, "use_speaker_boost": True}


# ---- API key storage (DPAPI on Windows) ----------------------------------
def protect(secret: str) -> str:
    if not secret:
        return ""
    data = secret.encode("utf-8")
    if sys.platform == "win32":
        data = _dpapi(data, encrypt=True)
        return "dpapi:" + base64.b64encode(data).decode()
    return "b64:" + base64.b64encode(data).decode()


def unprotect(blob: str) -> str:
    if not blob:
        return ""
    try:
        kind, b = blob.split(":", 1)
        raw = base64.b64decode(b)
        if kind == "dpapi":
            raw = _dpapi(raw, encrypt=False)
        return raw.decode("utf-8")
    except Exception:
        return ""


def _dpapi(data: bytes, encrypt: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    src = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = BLOB()
    crypt32 = ctypes.windll.crypt32
    fn = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    CRYPTPROTECT_UI_FORBIDDEN = 0x1
    if not fn(ctypes.byref(src), None, None, None, None, CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out)):
        raise OSError("DPAPI failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


# ---- API client ------------------------------------------------------------
class ElevenLabsError(Exception):
    pass


class ElevenLabs:
    def __init__(self, api_key: str, model: str = "eleven_multilingual_v2", timeout: float = 15):
        self.key = api_key.strip()
        self.model = model
        self.timeout = timeout

    def _req(self, method: str, path: str, body: dict | None = None, raw=False):
        if not self.key:
            raise ElevenLabsError("No ElevenLabs API key set.")
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(API + path, data=data, method=method,
                                     headers={"xi-api-key": self.key, "Content-Type": "application/json",
                                              "Accept": "*/*"})
        try:
            with net.urlopen(req, timeout=self.timeout) as r:
                payload = r.read()
        except urllib.error.HTTPError as e:
            try:
                detail = json.loads(e.read().decode()).get("detail")
                msg = detail.get("message") if isinstance(detail, dict) else str(detail)
            except Exception:
                msg = e.reason
            if e.code == 401:
                msg = "The API key was rejected. Check it on elevenlabs.io → Developers → API Keys."
            raise ElevenLabsError(f"ElevenLabs error {e.code}: {msg}") from None
        except urllib.error.URLError as e:
            raise ElevenLabsError(net.problem(e, "ElevenLabs", host="elevenlabs.io")) from None
        return payload if raw else json.loads(payload.decode())

    def voices(self) -> list[dict]:
        data = self._req("GET", "/voices")
        out = [{"voice_id": v["voice_id"], "name": v.get("name", "?"), "category": v.get("category", "")}
               for v in data.get("voices", [])]
        return sorted(out, key=lambda v: v["name"].lower())

    def subscription(self) -> dict:
        try:
            return self._req("GET", "/user/subscription")
        except ElevenLabsError:
            return {}  # key may lack the "user_read" permission; that's fine

    def tts_pcm(self, text: str, voice_id: str) -> bytes:
        return self._req("POST", f"/text-to-speech/{voice_id}?output_format=pcm_{SAMPLE_RATE}",
                         {"text": text, "model_id": self.model, "voice_settings": VOICE_SETTINGS}, raw=True)


# ---- clip cache ------------------------------------------------------------
def _wav_bytes(pcm: bytes, rate: int = SAMPLE_RATE) -> bytes:
    header = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(pcm), b"WAVE", b"fmt ", 16, 1, 1,
                         rate, rate * 2, 2, 16, b"data", len(pcm))
    return header + pcm


class ClipCache:
    def __init__(self, root: Path = CACHE_DIR):
        self.root = Path(root)

    def path(self, voice_id: str, model: str, text: str) -> Path:
        h = hashlib.sha1(f"{model}\n{text.strip()}".encode()).hexdigest()[:20]
        return self.root / voice_id / f"{h}.wav"

    def has(self, voice_id, model, text) -> bool:
        return self.path(voice_id, model, text).exists()

    def store(self, voice_id, model, text, pcm: bytes) -> Path:
        p = self.path(voice_id, model, text)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_bytes(_wav_bytes(pcm))
        tmp.replace(p)
        return p

    def clear(self):
        if self.root.exists():
            shutil.rmtree(self.root)

    def size_mb(self) -> float:
        if not self.root.exists():
            return 0.0
        return sum(f.stat().st_size for f in self.root.rglob("*.wav")) / 1_048_576


class VoiceBank:
    """Finds (or makes) the clip for a line in a given voice."""

    def __init__(self, settings: dict, log=None, cache: ClipCache | None = None):
        self.settings = settings
        self.log = log or (lambda m, lvl="info": None)
        self.cache = cache or ClipCache()
        self._lock = threading.Lock()
        self._failed: set[tuple[str, str]] = set()
        self._bad_voices: set[str] = set()

    @property
    def api_key(self) -> str:
        return unprotect(self.settings.get("elevenlabs_key", ""))

    @property
    def model(self) -> str:
        return self.settings.get("el_model", "eleven_multilingual_v2")

    def client(self) -> ElevenLabs:
        return ElevenLabs(self.api_key, self.model)

    def enabled(self) -> bool:
        return bool(self.settings.get("elevenlabs_key"))

    def is_bad(self, voice_id: str) -> bool:
        return voice_id in self._bad_voices

    def cached(self, text: str, voice_ids) -> Path | None:
        for vid in _ids(voice_ids):
            p = self.cache.path(vid, self.model, text)
            if p.exists():
                return p
        return None

    def clip(self, text: str, voice_ids, generate: bool | None = None) -> Path | None:
        """voice_ids: a voice id, or [preferred, backup, …]. Uses the first that works."""
        ids = _ids(voice_ids)
        if not ids or not text.strip():
            return None
        hit = self.cached(text, [v for v in ids if not self.is_bad(v)] or ids)
        if hit:
            return hit
        if generate is None:
            generate = bool(self.settings.get("el_auto", True))
        if not (generate and self.enabled()):
            return None
        with self._lock:
            for vid in ids:
                if self.is_bad(vid) or (vid, text) in self._failed:
                    continue
                p = self.cache.path(vid, self.model, text)
                if p.exists():
                    return p
                try:
                    pcm = self.client().tts_pcm(text, vid)
                    return self.cache.store(vid, self.model, text, pcm)
                except ElevenLabsError as e:
                    msg = str(e).lower()
                    if "404" in msg or "voice" in msg and ("not found" in msg or "not exist" in msg
                                                          or "library" in msg or "permission" in msg):
                        self._bad_voices.add(vid)  # e.g. a Voice Library voice not added to My Voices
                        self.log(f"ElevenLabs voice {vid} isn't available to your account ({e}). "
                                 "Using the role's backup voice.", "warn")
                        continue
                    self._failed.add((vid, text))
                    self.log(f"Voice line not generated: {e}", "warn")
                    return None
        return None


def _ids(voice_ids) -> list[str]:
    if isinstance(voice_ids, str):
        voice_ids = [voice_ids]
    out = []
    for v in voice_ids or []:
        if v and v not in out:
            out.append(v)
    return out
