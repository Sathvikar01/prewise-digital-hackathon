"""PII masking for every line the pipeline writes outside its state (logs, raw-output traces). I8."""
from __future__ import annotations

import hashlib
import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")
_HANDLE = re.compile(r"@[A-Za-z0-9._]{2,30}")


def _tok(kind: str, value: str) -> str:
    return f"<{kind}:{hashlib.sha256(value.lower().encode()).hexdigest()[:6]}>"


def mask(text: str, known: set[str] | None = None) -> str:
    """Replace emails, phone numbers, handles and every known personal value (names, companies, identifiers)."""
    out = _EMAIL.sub(lambda m: _tok("EMAIL", m.group()), text)
    out = _PHONE.sub(lambda m: _tok("PHONE", m.group()), out)
    out = _HANDLE.sub(lambda m: _tok("HANDLE", m.group()), out)
    for v in sorted((k for k in (known or set()) if k and len(k) >= 3), key=len, reverse=True):
        out = re.sub(re.escape(v), _tok("PII", v), out, flags=re.I)
    return out
