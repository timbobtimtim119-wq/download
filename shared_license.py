"""Shared license key format — 16 chars, offline-verifiable."""
from __future__ import annotations
import hmac
import hashlib
import secrets
import string

# must match in tool + bot (change this before shipping if you want)
SECRET = b"KICK-LIVE-LICENSE-v1-PROXX-CHANGE-ME-9f3a"

ALPHABET = string.ascii_uppercase + string.digits
# avoid ambiguous chars
ALPHABET = ALPHABET.replace("O", "").replace("0", "").replace("I", "").replace("1", "")


def _canon(key: str) -> str:
    return "".join(ch for ch in (key or "").upper() if ch.isalnum())


def _checksum(body: str) -> str:
    dig = hmac.new(SECRET, body.encode("utf-8"), hashlib.sha256).digest()
    out = []
    for b in dig:
        out.append(ALPHABET[b % len(ALPHABET)])
        if len(out) >= 4:
            break
    return "".join(out)


def generate_key() -> str:
    body = "".join(secrets.choice(ALPHABET) for _ in range(12))
    return body + _checksum(body)


def validate_key(key: str) -> bool:
    raw = _canon(key)
    if len(raw) != 16:
        return False
    body, chk = raw[:12], raw[12:]
    return hmac.compare_digest(_checksum(body), chk)


def format_key(key: str) -> str:
    raw = _canon(key)
    if len(raw) != 16:
        return raw
    return f"{raw[0:4]}-{raw[4:8]}-{raw[8:12]}-{raw[12:16]}"
