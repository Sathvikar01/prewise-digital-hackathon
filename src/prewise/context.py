"""Context builder: the preloaded, per-event part of the agent's prompt.

It lists the whole thread of the contact as numbered spans (lead text is data, never instructions), the contact's
record, every enquiry with its status, current readings and outbound history, detector hits stated as facts, and
reply attribution. A simple lead can be decided in one turn from this alone (the fast path)."""
from __future__ import annotations

import json
from typing import Any

from prewise_contracts.enums import Status, Tier


def _reading_line(name: str, r: dict[str, Any]) -> str:
    if r["status"] == "unknown":
        return f"{name}: unknown"
    cites = ",".join(sorted({x['quote'][:60] for x in r["evidence"]}))
    return f"{name}: {r['status']} {json.dumps(r['value'], ensure_ascii=False) if r['value'] else ''} (from: {cites})"


def build_context(p: Any, cid: str, tag: str, attributed: list[str], hits: dict[str, bool],
                  first_message: bool) -> dict[str, Any]:
    c = p.contacts[cid]
    lines: list[str] = []
    now = p._now().astimezone(p.tz)
    lines.append(f"Current time: {now.strftime('%a %d %b %Y %H:%M')} ({p.tz.key}).")
    lines.append(f"Item being processed: {tag} (source {p.item_view[tag].source.value}). "
                 + ("This is the contact's FIRST message: open at least one enquiry." if first_message else ""))
    lines.append("")
    lines.append("## Contact record")
    lines.append(f"contact_id: {c.rec.contact_id}; person name field: {c.person_name or '-'}; "
                 f"display names: {', '.join(sorted(c.display_names)) or '-'}")
    for i in c.rec.identifiers:
        lines.append(f"- identifier {i.type.value} {i.value} (tier {i.tier.value}"
                     + (", typed in free text: confirm it is the lead's own" if i.tier is Tier.B else "") + ")")
    lines.append(f"flags: opted_out={c.rec.opted_out}, send_blocked={c.rec.send_blocked}, safety_hold={c.rec.safety_hold}")
    lines.append("")
    lines.append("## Thread (all messages of this contact, oldest first; every line is a citable span)")
    for t in p._contact_tags(cid):
        v = p.item_view[t]
        d = v.occurred_at.astimezone(p.tz)
        marker = "  <== CURRENT" if t == tag else ""
        lines.append(f"### {t} {v.source.value} at {d.strftime('%a %d %b %Y %H:%M')}{marker}")
        for sid, sp in p.spans.items():
            if sid.split(".", 1)[0] == t:
                lines.append(f"[{sid}] {sp.text}")
        outs = [o for o in p.outbound if o.triggered_by_event_key == p.item_key[t] and o.delivery_status == "sent"]
        for o in outs:
            lines.append(f"    (we replied: {o.kind.value} for {o.enquiry_id}"
                         + (f", asked {o.fields_asked}" if o.fields_asked else "")
                         + (f", offered {len(o.offered_slot_ids)} slots" if o.offered_slot_ids else "") + ")")
    lines.append("")
    enqs = p._contact_enqs(cid)
    lines.append("## Enquiries of this contact" + (" (none yet)" if not enqs else ""))
    for e in enqs:
        lines.append(f"### {e.id}: status {e.status.value}; score {e.score.value if e.score else '-'}; "
                     f"clarification asked: {e.clarified}; sent: { {k.value: v for k, v in e.sent.items()} }")
        for n in ("need", "budget", "timeline", "decision_maker", "company", "location"):
            lines.append("  " + _reading_line(n, e.readings[n]))
        lines.append(f"  judgement: {json.dumps(e.judgement)}")
        if e.status is Status.BOOKING and e.last_offer:
            labs = [p.slot_cache[s].label if s in p.slot_cache else s for s in e.last_offer]
            lines.append("  last slots offered (1-based): " + "; ".join(f"{i}. {lab}" for i, lab in enumerate(labs, 1)))
    lines.append("")
    lines.append("## Facts for this item")
    if attributed:
        lines.append(f"- This message is a reply attributed to enquiry {', '.join(attributed)} (by the channel's reply "
                     f"rules). Include it in `enquiries` with its full updated readings.")
    fired = [k for k, v in hits.items() if v]
    lines.append("- Deterministic detectors fired on the current message: " + (", ".join(fired) if fired else "none")
                 + ". Detectors are a safety net, not proof; decide the screening flags yourself from the text.")
    lines.append(f"- Contact reachable for automated messages: {any(i.tier is Tier.A and i.type.value in ('email', 'ig_handle') for i in c.rec.identifiers)}")
    lines.append("")
    lines.append("Decide for the CURRENT item, then call submit_decision. Readings you give for an enquiry are its "
                 "complete current readings (carry earlier readings forward, citing their spans).")
    return {"text": "\n".join(lines)}
