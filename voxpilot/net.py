"""Secure connections for everything VoxPilot fetches online (Spansh, GitHub, ElevenLabs, EDDN).

It trusts Windows' certificates plus an up-to-date list of its own (certifi), so a PC whose root certificates
are out of date (no Windows Update for a while) still connects. When a connection is refused over the
certificate anyway, problem() explains why: usually the PC's clock is wrong, or something (antivirus,
a firewall, a school or work network) is inspecting secure connections.
"""
from __future__ import annotations

import email.utils
import ssl
import time
import urllib.error
import urllib.request

_CONTEXT = None


def ssl_context() -> ssl.SSLContext:
    """Windows' (or the system's) trusted certificates, plus certifi's when it's installed."""
    global _CONTEXT
    if _CONTEXT is None:
        ctx = ssl.create_default_context()
        try:
            import certifi
            ctx.load_verify_locations(cafile=certifi.where())
        except Exception:
            pass
        _CONTEXT = ctx
    return _CONTEXT


def urlopen(req, timeout: float = 20):
    return urllib.request.urlopen(req, timeout=timeout, context=ssl_context())


def is_certificate_error(e) -> bool:
    r = getattr(e, "reason", e)
    return isinstance(r, ssl.SSLCertVerificationError) or isinstance(e, ssl.SSLCertVerificationError) or \
        "CERTIFICATE_VERIFY_FAILED" in str(r)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def clock_offset(host: str = "spansh.co.uk", timeout: float = 6) -> float | None:
    """How far this PC's clock is from the real time, in seconds (positive: the PC is ahead), from the Date header
    of a plain (unencrypted, so no certificate needed) request for the site's front page. None if that couldn't
    be told."""
    url_opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(f"http://{host}/", method="HEAD", headers={"User-Agent": "VoxPilot"})
    try:
        with url_opener.open(req, timeout=timeout) as r:
            date = r.headers.get("Date")
    except urllib.error.HTTPError as e:          # a redirect to https still carries the date
        date = e.headers.get("Date") if e.headers else None
    except (OSError, ValueError):
        return None
    if not date:
        return None
    try:
        real = email.utils.parsedate_to_datetime(date).timestamp()
    except (TypeError, ValueError):
        return None
    return time.time() - real


def problem(e, site: str, host: str | None = None, offset=clock_offset) -> str:
    """What to tell the person when something couldn't be fetched."""
    reason = getattr(e, "reason", e)
    if not is_certificate_error(e):
        name = reason if isinstance(reason, str) else reason.__class__.__name__ if isinstance(reason, Exception) \
            else str(reason)
        return f"Couldn't reach {site} ({name}). Check your internet connection."
    expired = "expired" in str(reason).lower()
    off = offset(host) if host else offset()
    if off is not None and abs(off) > 6 * 3600:
        now = time.strftime("%d %B %Y", time.localtime())
        real = time.strftime("%d %B %Y", time.localtime(time.time() - off))
        return (f"Couldn't connect to {site} securely: this PC's clock says {now}, but it's {real}. Secure "
                "connections fail when the date is wrong. Fix it in Windows Settings > Time & language > Date & time "
                "(turn on Set time automatically, then press Sync now), and try again.")
    return (f"Couldn't connect to {site} securely: Windows didn't trust its security certificate"
            + (" (it looked expired)" if expired else "") + ". Check that this PC's date and time are right. If they "
            "are, something is probably inspecting secure connections (antivirus web or HTTPS scanning, a firewall, "
            "or a school or work network): turn that scanning off or add an exception for VoxPilot's Python, or try "
            "another network. Running Windows Update, then setup.bat again, also refreshes the certificates.")
