"""Is there a newer version? Asks GitHub's public list of releases, and only when the player presses the button.

Nothing about the player or the computer is sent. From the answer come the newest version's number and the size and SHA-256 of its
download; the addresses are built here from that number, never taken from the answer. nhl27core.selfupdate does the rest."""
from __future__ import annotations

import json
import re
import ssl
import sys
import urllib.request
from pathlib import Path

REPO = "mayorgergich/nhl27-franchise-manager"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=20"
PAGE = f"https://github.com/{REPO}/releases"
_TAG = re.compile(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})")
# where Linux systems keep the certificates, when Python's own place is empty (the AppImage brings no list of its own)
_CERTS = ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/ca-bundle.pem", "/etc/ssl/cert.pem",
          "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem")


def number(text) -> tuple[int, int, int] | None:
    m = _TAG.fullmatch(str(text).strip())
    return tuple(int(x) for x in m.groups()) if m else None


def newest(releases) -> str:
    """The highest version in GitHub's list ("" = none): test versions count, drafts and other tags do not."""
    found = [n for r in releases if isinstance(r, dict) and not r.get("draft") and (n := number(r.get("tag_name", "")))] \
        if isinstance(releases, list) else []
    return ".".join(map(str, max(found))) if found else ""


def page(version: str) -> str:
    n = number(version)
    return f"{PAGE}/tag/v{'.'.join(map(str, n))}" if n else PAGE


def package(version: str, name: str) -> tuple[int, str]:
    """(size, SHA-256) of a version's file as GitHub lists them. LookupError: not there."""
    for r in fetch():
        if isinstance(r, dict) and not r.get("draft") and number(r.get("tag_name", "")) == number(version):
            for a in r.get("assets", []):
                m = re.fullmatch(r"sha256:([0-9a-f]{64})", str(a.get("digest")))
                if a.get("name") == name and m and isinstance(a.get("size"), int) and 0 < a["size"] < 500_000_000:
                    return a["size"], m[1]
    raise LookupError(name)


def open_file(version: str, name: str, timeout: float = 30):
    url = f"{PAGE}/download/v{'.'.join(map(str, number(version)))}/{name}"
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "nhl27-franchise-manager"}), timeout=timeout, context=_context())


def _context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if sys.platform != "win32" and not ctx.get_ca_certs():
        for f in _CERTS:
            if Path(f).is_file():
                ctx.load_verify_locations(f)
                break
    return ctx


def fetch(timeout: float = 10):
    req = urllib.request.Request(API, headers={"User-Agent": "nhl27-franchise-manager", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout, context=_context()) as r:
        return json.loads(r.read(4_000_000))


def check(current: str) -> dict:
    """{"state": "newer" | "current" | "failed", "version": the newest one}"""
    try:
        new = newest(fetch())
    except (OSError, ValueError) as e:                         # no connection, GitHub's limit, not the expected answer
        print(f"update check: {type(e).__name__}: {e}", file=sys.stderr)
        return {"state": "failed", "version": ""}
    if not new:
        return {"state": "failed", "version": ""}
    return {"state": "newer" if number(new) > number(current) else "current", "version": new}
