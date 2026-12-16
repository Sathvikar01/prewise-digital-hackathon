"""Raw webhook payload shapes (simulated) and the canonical reading of each.

`canonical_view` is the single definition of (a) the message text that evidence offsets refer to,
(b) the form fields, (c) Tier-A sender identifiers, (d) the provider event id. Both the pipeline and
the harness call it, so evidence offsets and identity tiers mean the same thing on both sides.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .enums import Channel, IdentifierType, Source, Tier
from .normalise import normalise_identifier


class _Raw(BaseModel):
    model_config = ConfigDict(extra="allow")


class IgSender(_Raw):
    ig_user_id: str
    username: str
    display_name: str | None = None


class InstagramDM(_Raw):
    event_id: str
    timestamp: datetime
    sender: IgSender
    message: dict[str, Any]  # {"mid": str, "text": str}


class InstagramComment(_Raw):
    event_id: str
    timestamp: datetime
    sender: IgSender
    comment: dict[str, Any]  # {"id": str, "media_id": str, "text": str}


class LeadFormField(_Raw):
    name: str
    values: list[str]


class InstagramLeadForm(_Raw):
    event_id: str
    timestamp: datetime
    sender: IgSender
    leadgen_id: str
    form_id: str
    field_data: list[LeadFormField]


class WebsiteForm(_Raw):
    submission_id: str | None = None  # some form providers send none
    submitted_at: datetime
    fields: dict[str, str]  # name, email, phone, company, instagram_handle, service, budget, timeline, message


class EmailReply(_Raw):
    message_id: str
    received_at: datetime
    from_email: str
    in_reply_to: str | None = None
    subject: str | None = None
    text: str


PAYLOAD_MODELS: dict[Source, type[_Raw]] = {
    Source.INSTAGRAM_DM: InstagramDM,
    Source.INSTAGRAM_COMMENT: InstagramComment,
    Source.INSTAGRAM_LEAD_FORM: InstagramLeadForm,
    Source.WEBSITE_FORM: WebsiteForm,
    Source.EMAIL_REPLY: EmailReply,
}

# Structured self-identification fields per source. Email and phone on our own forms are Tier A; an
# Instagram handle typed into the website form is an unverified claim about another platform: Tier B.
_WEB_ID_FIELDS = {"email": (IdentifierType.EMAIL, Tier.A), "phone": (IdentifierType.PHONE, Tier.A),
                  "instagram_handle": (IdentifierType.IG_HANDLE, Tier.B)}
_LEADFORM_ID_FIELDS = {"email": IdentifierType.EMAIL, "phone_number": IdentifierType.PHONE,
                       "phone": IdentifierType.PHONE}


class SenderIdentifier(BaseModel):
    type: IdentifierType
    value: str  # normalised
    tier: Tier
    origin: str  # "sender" or "form:<field>"


class CanonicalView(BaseModel):
    source: Source
    provider_event_id: str | None
    occurred_at: datetime
    text: str = Field(description="The text evidence offsets with location 'text' refer to")
    form_fields: dict[str, str]
    identifiers: list[SenderIdentifier]
    sender_name: str | None = Field(description="Display name (Tier C); never used for identity conflicts")
    person_name: str | None = Field(description="Person-name form field (website `name`, lead form `full_name`); the only name used for merge conflicts")
    is_public: bool
    reply_channel: Channel


def parse_payload(source: Source | str, payload: dict[str, Any]) -> _Raw:
    return PAYLOAD_MODELS[Source(source)].model_validate(payload)


def canonical_view(source: Source | str, payload: dict[str, Any]) -> CanonicalView:
    source = Source(source)
    p = parse_payload(source, payload)
    ids: list[SenderIdentifier] = []

    def add(t: IdentifierType, raw: str | None, tier: Tier, origin: str) -> None:
        if raw and raw.strip():
            v = normalise_identifier(t, raw)
            if v and not any(i.type == t and i.value == v for i in ids):
                ids.append(SenderIdentifier(type=t, value=v, tier=tier, origin=origin))

    if isinstance(p, (InstagramDM, InstagramComment, InstagramLeadForm)):
        add(IdentifierType.IG_HANDLE, p.sender.username, Tier.A, "sender")
    if isinstance(p, InstagramDM):
        return CanonicalView(source=source, provider_event_id=p.event_id, occurred_at=p.timestamp,
                             text=str(p.message.get("text", "")), form_fields={}, identifiers=ids,
                             sender_name=p.sender.display_name, person_name=None, is_public=False,
                             reply_channel=Channel.INSTAGRAM_DM)
    if isinstance(p, InstagramComment):
        return CanonicalView(source=source, provider_event_id=p.event_id, occurred_at=p.timestamp,
                             text=str(p.comment.get("text", "")), form_fields={}, identifiers=ids,
                             sender_name=p.sender.display_name, person_name=None, is_public=True,
                             reply_channel=Channel.INSTAGRAM_DM)
    if isinstance(p, InstagramLeadForm):
        fields = {f.name: ", ".join(f.values) for f in p.field_data}
        for name, t in _LEADFORM_ID_FIELDS.items():
            add(t, fields.get(name), Tier.A, f"form:{name}")
        return CanonicalView(source=source, provider_event_id=p.event_id, occurred_at=p.timestamp,
                             text=fields.get("message", ""), form_fields=fields, identifiers=ids,
                             sender_name=p.sender.display_name, person_name=fields.get("full_name") or None,
                             is_public=False, reply_channel=Channel.INSTAGRAM_DM)
    if isinstance(p, WebsiteForm):
        fields = dict(p.fields)
        for name, (t, tier) in _WEB_ID_FIELDS.items():
            add(t, fields.get(name), tier, f"form:{name}")
        return CanonicalView(source=source, provider_event_id=p.submission_id, occurred_at=p.submitted_at,
                             text=fields.get("message", ""), form_fields=fields, identifiers=ids,
                             sender_name=fields.get("name") or None, person_name=fields.get("name") or None,
                             is_public=False, reply_channel=Channel.EMAIL)
    if isinstance(p, EmailReply):
        add(IdentifierType.EMAIL, p.from_email, Tier.A, "sender")
        return CanonicalView(source=source, provider_event_id=p.message_id, occurred_at=p.received_at,
                             text=p.text, form_fields={}, identifiers=ids, sender_name=None,
                             person_name=None, is_public=False, reply_channel=Channel.EMAIL)
    raise ValueError(f"unsupported source {source}")


def resolve_location(view: CanonicalView, location: str) -> str | None:
    """Resolve an evidence location ('text' or 'form:<field>') to its source string."""
    if location == "text":
        return view.text
    if location.startswith("form:"):
        return view.form_fields.get(location[5:])
    return None


IDEMPOTENCY_WINDOW = timedelta(minutes=10)  # policy.yaml evaluation.idempotency_window_minutes (inclusive)


def event_key(view: CanonicalView) -> str:
    """Idempotency key of an inbound event (L0, I4).

    Provider id when present (`<source>:<id>`). Otherwise (website form without submission_id) a content
    key: sha256 over the sorted canonical form fields and the sorted sender identifiers, excluding any
    timestamp. Two keyless submissions with the same content key are the same event iff their
    `occurred_at` differ by at most IDEMPOTENCY_WINDOW (see `same_event`)."""
    if view.provider_event_id:
        return f"{view.source}:{view.provider_event_id}"
    body = {"fields": {k: view.form_fields[k] for k in sorted(view.form_fields) if k != "submitted_at"},
            "ids": sorted(f"{i.type}:{i.value}" for i in view.identifiers)}
    digest = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:32]
    return f"{view.source}:content:{digest}"


def same_event(a: CanonicalView, b: CanonicalView) -> bool:
    """True iff b is a re-delivery of a under the frozen idempotency rule."""
    if event_key(a) != event_key(b):
        return False
    if a.provider_event_id:
        return True
    return abs(a.occurred_at - b.occurred_at) <= IDEMPOTENCY_WINDOW
