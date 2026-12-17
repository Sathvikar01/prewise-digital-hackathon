"""Numbered evidence spans (docs/01 §2.4).

Every inbound item's canonical text is split into sentence spans (`m3.s2`) and every form field becomes one span
(`m1.f.budget`). The agent cites span ids; code looks up the exact text and offsets, so stored evidence is verbatim
by construction (I5) whatever the language, typos or emoji."""
from __future__ import annotations

import re
from dataclasses import dataclass

from prewise_contracts.payloads import CanonicalView

_SENT = re.compile(r"[^.!?\n।]+[.!?।]*", re.U)


@dataclass(frozen=True)
class Span:
    span_id: str
    event_key: str
    location: str       # 'text' or 'form:<field>'
    start: int
    end: int
    text: str

    def ref(self) -> dict:
        return {"event_key": self.event_key, "location": self.location, "start": self.start, "end": self.end,
                "quote": self.text}


def split_text(text: str) -> list[tuple[int, int]]:
    """Sentence-like pieces with their offsets; leading/trailing whitespace trimmed; empty pieces dropped."""
    out = []
    for m in _SENT.finditer(text):
        s, e = m.start(), m.end()
        while s < e and text[s].isspace():
            s += 1
        while e > s and text[e - 1].isspace():
            e -= 1
        if e > s:
            out.append((s, e))
    if not out and text.strip():
        s = len(text) - len(text.lstrip())
        out.append((s, len(text.rstrip())))
    return out


def build_spans(tag: str, event_key: str, view: CanonicalView) -> list[Span]:
    spans: list[Span] = []
    for k, (s, e) in enumerate(split_text(view.text), 1):
        spans.append(Span(f"{tag}.s{k}", event_key, "text", s, e, view.text[s:e]))
    for name, value in view.form_fields.items():
        if name == "message" or not str(value).strip():
            continue                         # the message field is the text above
        v = str(value)
        spans.append(Span(f"{tag}.f.{name}", event_key, f"form:{name}", 0, len(v), v))
    return spans


def narrow(span: Span, quote: str | None) -> Span:
    """A sub-span: the first occurrence of `quote` inside the span (exact), else the span itself."""
    if not quote:
        return span
    i = span.text.find(quote)
    if i < 0:
        return span
    return Span(span.span_id, span.event_key, span.location, span.start + i, span.start + i + len(quote), quote)
