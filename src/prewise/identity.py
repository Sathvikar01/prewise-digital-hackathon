"""Identity resolution by trust tier (docs/02 §7; policy.identity).

Auto-merge needs a shared exact identifier that is Tier A on both sides, or Tier A + Tier B with equal normalised
person names, and no conflict (different person first names, different Tier-A Instagram handles, a role mailbox).
Everything else is at most one merge suggestion per pair (first applicable basis)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from prewise_contracts.enums import IdentifierType, Tier
from prewise_contracts.normalise import first_name_token, is_role_mailbox, normalise_identifier, normalise_name
from prewise_contracts.payloads import CanonicalView
from prewise_contracts.snapshot import Contact, ContactIdentifier

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<![\w])\+?\d[\d \-().]{8,}\d")
_HANDLE = re.compile(r"(?<![\w@.])@([A-Za-z0-9._]{2,30})")


def typed_identifiers(view: CanonicalView) -> list[tuple[IdentifierType, str]]:
    """Identifiers typed in free text and in form fields that are not structured identity fields (Tier B)."""
    texts = [view.text] + [v for k, v in view.form_fields.items() if k not in ("email", "phone", "phone_number",
                                                                               "instagram_handle", "message")]
    out: list[tuple[IdentifierType, str]] = []
    for t in texts:
        for m in _EMAIL.finditer(t):
            v = normalise_identifier(IdentifierType.EMAIL, m.group())
            if v:
                out.append((IdentifierType.EMAIL, v))
        for m in _PHONE.finditer(t):
            if len(re.sub(r"\D", "", m.group())) >= 10:
                v = normalise_identifier(IdentifierType.PHONE, m.group())
                if v:
                    out.append((IdentifierType.PHONE, v))
        for m in _HANDLE.finditer(t):
            v = normalise_identifier(IdentifierType.IG_HANDLE, m.group(1))
            if v:
                out.append((IdentifierType.IG_HANDLE, v))
    known = {(i.type, i.value) for i in view.identifiers}
    seen: list[tuple[IdentifierType, str]] = []
    for x in out:
        if x not in known and x not in seen:
            seen.append(x)
    return seen


@dataclass
class ContactState:
    rec: Contact
    person_name: str | None = None
    company: str | None = None
    display_names: set[str] = field(default_factory=set)


class IdentityResolver:
    def __init__(self, contacts: dict[str, ContactState], merges: list, suggestions: list):
        self.contacts, self.merges, self.suggestions = contacts, merges, suggestions

    def root(self, cid: str) -> str:
        while self.contacts[cid].rec.merged_into:
            cid = self.contacts[cid].rec.merged_into
        return cid

    def _shared_by_names(self, t: IdentifierType, v: str) -> bool:
        names = {normalise_name(c.person_name) for c in self.contacts.values() if not c.rec.merged_into and c.person_name
                 and any(i.type is t and i.value == v for i in c.rec.identifiers)}
        return len(names) >= 2

    def _qualifies(self, c: ContactState, tier_new: Tier, tier_old: Tier, view: CanonicalView) -> bool:
        names_equal = bool(view.person_name and c.person_name
                           and normalise_name(view.person_name) == normalise_name(c.person_name))
        ok = (tier_new is Tier.A and tier_old is Tier.A) or ({tier_new, tier_old} == {Tier.A, Tier.B} and names_equal)
        conflict = bool(view.person_name and c.person_name
                        and first_name_token(view.person_name) != first_name_token(c.person_name))
        new_ig = {i.value for i in view.identifiers if i.type is IdentifierType.IG_HANDLE and i.tier is Tier.A}
        old_ig = {i.value for i in c.rec.identifiers if i.type is IdentifierType.IG_HANDLE and i.tier is Tier.A}
        if new_ig and old_ig and not (new_ig & old_ig):
            conflict = True
        if any(i.type is IdentifierType.EMAIL and i.tier is Tier.A and is_role_mailbox(i.value)
               for i in [*view.identifiers, *c.rec.identifiers]):
            conflict = True
        return ok and not conflict

    def resolve(self, view: CanonicalView, ek: str, typed: list[tuple[IdentifierType, str]], now: Any,
                new_id: str) -> tuple[str, list[str]]:
        """Return (contact id, merged contact ids). Creates the contact when nothing qualifies."""
        ids = [(i.type, i.value, i.tier) for i in view.identifiers] + [(t, v, Tier.B) for t, v in typed]
        ids = [x for x in ids if not (x[0] is IdentifierType.EMAIL and is_role_mailbox(x[1]))
               and not self._shared_by_names(x[0], x[1])]
        matches: list[str] = []
        for cid, c in self.contacts.items():
            if c.rec.merged_into:
                continue
            for t, v, tier in ids:
                old = next((x for x in c.rec.identifiers if x.type is t and x.value == v), None)
                if old is not None and self._qualifies(c, tier, old.tier, view) and cid not in matches:
                    matches.append(cid)
        merged: list[str] = []
        if matches:
            survivor = matches[0]
            for other in matches[1:]:
                self._merge(survivor, other, ek, now)
                merged.append(other)
            c = self.contacts[survivor]
            self.add_ids(c, view, ek, typed)
            if view.person_name and not c.person_name:
                c.person_name = view.person_name
            if view.sender_name:
                c.display_names.add(view.sender_name)
            return survivor, merged
        c = ContactState(Contact(contact_id=new_id, name=view.person_name or view.sender_name),
                         person_name=view.person_name,
                         company=view.form_fields.get("company") or view.form_fields.get("company_name"))
        if view.sender_name:
            c.display_names.add(view.sender_name)
        self.contacts[new_id] = c
        self.add_ids(c, view, ek, typed)
        from prewise_contracts.snapshot import MergeSuggestion
        for oid, o in self.contacts.items():
            if oid != new_id and not o.rec.merged_into:
                basis = self._suggestion_basis(o, c)
                if basis:
                    self.suggestions.append(MergeSuggestion(contact_ids=(oid, new_id), basis={"basis": basis}, at=now))
        return new_id, merged

    def _merge(self, survivor: str, other: str, ek: str, now: Any) -> None:
        from prewise_contracts.enums import Actor
        from prewise_contracts.snapshot import Merge
        s, o = self.contacts[survivor], self.contacts[other]
        o.rec.merged_into = survivor
        for i in o.rec.identifiers:
            if not any(x.type is i.type and x.value == i.value for x in s.rec.identifiers):
                s.rec.identifiers.append(i)
        s.rec.opted_out = s.rec.opted_out or o.rec.opted_out
        s.rec.opted_out_at = s.rec.opted_out_at or o.rec.opted_out_at
        s.rec.send_blocked = s.rec.send_blocked or o.rec.send_blocked
        s.rec.safety_hold = s.rec.safety_hold or o.rec.safety_hold
        s.person_name = s.person_name or o.person_name
        s.company = s.company or o.company
        s.display_names |= o.display_names
        self.merges.append(Merge(surviving_contact_id=survivor, merged_contact_id=other, basis={"event_key": ek},
                                 at=now, actor=Actor.SYSTEM))

    @staticmethod
    def _suggestion_basis(a: ContactState, b: ContactState) -> str | None:
        a_all = {(i.type, i.value) for i in a.rec.identifiers if not (i.type is IdentifierType.EMAIL and is_role_mailbox(i.value))}
        b_all = {(i.type, i.value) for i in b.rec.identifiers}
        if a_all & b_all:
            return "claimed_identifier"
        na, nb = normalise_name(a.person_name), normalise_name(b.person_name)
        if na and nb and na == nb and " " in na:
            return "same_full_name"
        if (a.company and b.company and normalise_name(a.company) == normalise_name(b.company)
                and na and nb and first_name_token(na) == first_name_token(nb)):
            return "same_company_first_name"
        return None

    @staticmethod
    def add_ids(c: ContactState, view: CanonicalView, ek: str, typed: list[tuple[IdentifierType, str]]) -> None:
        for t, v, tier in [(i.type, i.value, i.tier) for i in view.identifiers] + [(t, v, Tier.B) for t, v in typed]:
            if not any(x.type is t and x.value == v for x in c.rec.identifiers):
                c.rec.identifiers.append(ContactIdentifier(type=t, value=v, tier=tier, origin_event_key=ek))
