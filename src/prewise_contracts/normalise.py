"""Canonical normalisation of identifiers and names (contract: both sides compare in this form)."""
from __future__ import annotations

import re
import unicodedata

from .enums import IdentifierType

ROLE_MAILBOX_LOCALPARTS = frozenset({
    "info", "sales", "contact", "hello", "admin", "office", "support", "team",
    "enquiry", "enquiries", "hr", "accounts",
})

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_HANDLE_RE = re.compile(r"^[a-z0-9._]{1,30}$")


def normalise_email(raw: str) -> str | None:
    v = raw.strip().strip("<>").lower()
    return v if _EMAIL_RE.match(v) else None


def normalise_phone(raw: str, default_country: str = "91") -> str | None:
    s = raw.strip()
    plus = s.startswith("+") or s.startswith("00")
    digits = re.sub(r"\D", "", s)
    if s.startswith("00"):
        digits = digits[2:]
    if not digits:
        return None
    if not plus:
        if len(digits) == 11 and digits.startswith("0"):
            digits = digits[1:]
        if len(digits) == 10:
            digits = default_country + digits
    if not 8 <= len(digits) <= 15:
        return None
    return "+" + digits


def normalise_handle(raw: str) -> str | None:
    v = raw.strip().lower()
    v = re.sub(r"^(https?://)?(www\.)?instagram\.com/", "", v).strip("/")
    v = v.lstrip("@")
    return v if _HANDLE_RE.match(v) else None


def normalise_identifier(t: IdentifierType | str, raw: str) -> str | None:
    t = IdentifierType(t)
    if t is IdentifierType.EMAIL:
        return normalise_email(raw)
    if t is IdentifierType.PHONE:
        return normalise_phone(raw)
    return normalise_handle(raw)


def is_role_mailbox(email: str) -> bool:
    local = email.split("@", 1)[0].lower()
    return local in ROLE_MAILBOX_LOCALPARTS


def normalise_name(raw: str | None) -> str | None:
    if not raw:
        return None
    s = unicodedata.normalize("NFKD", raw)
    s = "".join(c for c in s if not unicodedata.combining(c)).casefold()
    s = re.sub(r"[^\w\s'-]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s or None


def first_name_token(raw: str | None) -> str | None:
    n = normalise_name(raw)
    return n.split(" ")[0] if n else None
