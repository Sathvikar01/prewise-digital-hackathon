"""Canonical template rendering and slot sanitisation (frozen contract).

An outbound message is valid only if its text equals render(template, slots, facts, offered slots,
chosen slot, link). The pipeline renders with this function; the harness re-renders to verify (I7).
"""
from __future__ import annotations

import re

import regex

from .config import FrozenConfig

_SLOT_RE = re.compile(r"\{([a-z_]+)(?:\|([^}]*))?\}")
LEAD_SLOTS = ("first_name", "company_name")
KNOWN_SLOTS = {"first_name", "company_name", "service_label", "timeline_phrase", "questions",
               "slot_list", "slot_label", "meeting_link", "facts"}


class RenderError(ValueError):
    pass


def sanitise_lead_slot(cfg: FrozenConfig, slot: str, value: str | None) -> str | None:
    """Return the value if it satisfies the slot's pattern, else None (template uses its fallback)."""
    if value is None:
        return None
    v = value.strip()
    pattern = cfg.templates["slot_rules"][slot]["pattern"]
    return v if regex.fullmatch(pattern, v) else None


def render(cfg: FrozenConfig, template_id: str, slots: dict[str, str], fact_ids: list[str] | None = None,
           slot_labels: list[str] | None = None, chosen_slot_label: str | None = None,
           meeting_link: str | None = None, questions: list[str] | None = None) -> str:
    tpl = cfg.template(template_id)
    if tpl is None:
        raise RenderError(f"unknown template {template_id}")
    fact_ids = fact_ids or []
    if fact_ids and "{facts}" not in tpl["text"]:
        raise RenderError(f"template {template_id} has no {{facts}} slot; fact ids would be dropped")
    for fid in fact_ids:
        if fid not in cfg.fact_ids():
            raise RenderError(f"unknown fact {fid}")
    service_labels = {s["label"] for s in cfg.business_profile["services"]}
    timeline_values = set(cfg.templates["slot_rules"]["timeline_phrase"]["values"])

    def sub(m: re.Match[str]) -> str:
        name, fallback = m.group(1), m.group(2)
        if name not in KNOWN_SLOTS:
            raise RenderError(f"unknown slot {name}")
        if name in LEAD_SLOTS:
            v = sanitise_lead_slot(cfg, name, slots.get(name))
        elif name == "service_label":
            v = slots.get(name)
            if v is not None and v not in service_labels:
                raise RenderError(f"service_label {v!r} not in profile")
        elif name == "timeline_phrase":
            v = slots.get(name)
            if v is not None and v not in timeline_values:
                raise RenderError(f"timeline_phrase {v!r} not in fixed list")
        elif name == "facts":
            return "".join(" " + cfg.fact_text(f) for f in fact_ids)
        elif name == "slot_list":
            if not slot_labels:
                raise RenderError("slot_list needs offered slots")
            return "\n".join(f"{i}. {lab}" for i, lab in enumerate(slot_labels, 1))
        elif name == "slot_label":
            if not chosen_slot_label:
                raise RenderError("slot_label needs the chosen slot")
            return chosen_slot_label
        elif name == "meeting_link":
            if not meeting_link:
                raise RenderError("meeting_link missing")
            return meeting_link
        elif name == "questions":
            if not questions:
                raise RenderError("questions missing")
            return " ".join(questions)
        else:  # pragma: no cover
            v = None
        if v is None:
            if fallback is None:
                raise RenderError(f"slot {name} missing and has no fallback")
            return fallback
        return v

    return _SLOT_RE.sub(sub, tpl["text"])


def clarification_questions(cfg: FrozenConfig, fields: list[str]) -> list[str]:
    qs = cfg.templates["clarification_questions"]
    return [qs[f] for f in fields]
