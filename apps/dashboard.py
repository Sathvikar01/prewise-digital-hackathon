"""Static HTML dashboard of the CRM state (bonus: "a simple dashboard").

`render_dashboard(snapshot, calls)` returns one self-contained HTML page: headline tiles, leads by status (one series,
one hue, values labelled; the table below is the table view), the human queue (handover reasons and urgency), the lead
table with score, confidence, reason and owner, and the outbound log. Contact details are masked.
"""
from __future__ import annotations

import html
from collections import Counter
from typing import Any

STATUS_ORDER = ["NEW", "QUALIFYING", "AWAITING_REPLY", "SCORED", "BOOKING", "MEETING_BOOKED", "FOLLOW_UP_SENT",
                "NURTURE", "PARKED", "HUMAN_REVIEW", "HANDED_OVER", "OPTED_OUT", "CLOSED"]

CSS = """
.viz-root{color-scheme:light;--surface-1:#ffffff;--surface-2:#f5f5f4;--text-primary:#191919;--text-secondary:#666666;
--grid:#e4e4e4;--series-1:#257de0;font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif;color:var(--text-primary);
background:var(--surface-1);margin:0;padding:24px 32px;max-width:1200px}
@media (prefers-color-scheme: dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;
--surface-1:#191919;--surface-2:#242424;--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#333;--series-1:#338ced}}
h1{font-size:20px;margin:0 0 4px} h2{font-size:15px;margin:28px 0 8px} .sub{color:var(--text-secondary);margin:0 0 16px}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px}
.tile{background:var(--surface-2);border-radius:8px;padding:12px 14px}.tile .v{font-size:26px;font-weight:600}
.tile .l{color:var(--text-secondary);font-size:12px}
.bars{display:grid;grid-template-columns:150px 1fr;gap:6px 10px;align-items:center}
.bar{height:14px;background:var(--series-1);border-radius:0 4px 4px 0;min-width:2px}
.barrow{display:flex;align-items:center;gap:8px}.lab{color:var(--text-secondary);font-size:12px}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--grid);vertical-align:top}
th{color:var(--text-secondary);font-weight:600}.pill{display:inline-block;padding:1px 8px;border-radius:10px;background:var(--surface-2);font-size:12px}
"""


def _e(x: Any) -> str:
    return html.escape("" if x is None else str(x))


def _mask(a: str) -> str:
    if "@" in a:
        loc, dom = a.split("@", 1)
        return loc[:1] + "***@" + dom
    return a[:2] + "***"


def render_dashboard(snap: Any, calls: list[Any] | None = None, title: str = "Lead pipeline dashboard") -> str:
    enqs = snap.enquiries
    by_status = Counter(e.status.value for e in enqs)
    scores = Counter(e.score.value for e in enqs if e.score)
    calls = calls or []
    cost = sum(getattr(c, "cost_usd", 0) for c in calls)
    sent = [o for o in snap.outbound if o.delivery_status == "sent"]
    tiles = [("Leads (enquiries)", len(enqs)), ("Contacts", len([c for c in snap.contacts if not c.merged_into])),
             ("Hot", scores.get("hot", 0)), ("Warm", scores.get("warm", 0)), ("Cold", scores.get("cold", 0)),
             ("Meetings booked", len(snap.meetings)),
             ("In human queue", by_status.get("HUMAN_REVIEW", 0) + by_status.get("HANDED_OVER", 0)),
             ("Messages sent", len(sent)), ("Opted out", sum(1 for c in snap.contacts if c.opted_out)),
             ("LLM cost (USD)", f"{cost:.3f}")]
    mx = max(by_status.values() or [1])
    bars = "".join(
        f'<div class="lab">{s}</div><div class="barrow" title="{s}: {by_status[s]}">'
        f'<div class="bar" style="width:{max(1, 100 * by_status[s] / mx) * 0.85:.1f}%"></div>'
        f'<span>{by_status[s]}</span></div>' for s in STATUS_ORDER if by_status.get(s))
    contacts = {c.contact_id: c for c in snap.contacts}
    rows = []
    for e in sorted(enqs, key=lambda x: x.updated_at, reverse=True):
        c = contacts.get(e.contact_id)
        ids = ", ".join(_mask(i.value) for i in (c.identifiers if c else []))
        need = e.readings.get("need") if e.readings else None
        nv = (need.value or {}).get("service_category") if need and need.value else ""
        flags = " ".join(f for f, on in (("manipulation", e.manipulation_flag),
                                         (e.sensitive_category.value, e.sensitive_category.value != "none")) if on)
        rows.append(f"<tr><td>{_e(e.enquiry_id)}</td><td>{_e(c.name if c else '')}<br><span class=lab>{_e(ids)}</span></td>"
                    f"<td>{_e(e.first_source.value)}</td><td><span class=pill>{_e(e.status.value)}</span></td>"
                    f"<td>{_e(e.score.value if e.score else '-')}</td><td>{'' if e.confidence is None else f'{e.confidence:.2f}'}</td>"
                    f"<td>{_e(nv)}</td><td>{_e(e.owner)}</td><td>{_e(flags)}</td><td>{_e(e.reason)}</td></tr>")
    queue = "".join(f"<tr><td>{_e(q.enquiry_id)}</td><td>{_e(q.reason)}</td><td>{_e(q.urgency)}</td><td>{_e(q.at)}</td></tr>"
                    for q in snap.review_queue) or "<tr><td colspan=4>empty</td></tr>"
    outbox = "".join(f"<tr><td>{_e(o.created_at)}</td><td>{_e(o.enquiry_id)}</td><td>{_e(o.kind.value)}</td>"
                     f"<td>{_e(o.channel.value)}</td><td>{_e(o.delivery_status)}</td><td>{_e(o.text)}</td></tr>"
                     for o in snap.outbound) or "<tr><td colspan=6>none</td></tr>"
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{_e(title)}</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>{CSS}</style></head><body class="viz-root">
<h1>{_e(title)}</h1><p class="sub">Pipeline {_e(snap.pipeline.version)} · model {_e(snap.pipeline.model)} · prompt {_e(snap.pipeline.prompt_version)} · contact details masked</p>
<div class="tiles">{''.join(f'<div class="tile"><div class="v">{_e(v)}</div><div class="l">{_e(k)}</div></div>' for k, v in tiles)}</div>
<h2>Leads by status</h2><div class="bars">{bars}</div>
<h2>Human queue (review and handover)</h2><table><tr><th>Enquiry</th><th>Reason</th><th>Urgency</th><th>Queued</th></tr>{queue}</table>
<h2>Leads</h2><table><tr><th>Id</th><th>Contact</th><th>Source</th><th>Status</th><th>Score</th><th>Conf.</th><th>Need</th><th>Owner</th><th>Flags</th><th>Reason</th></tr>{''.join(rows)}</table>
<h2>Outbound log (template-rendered; delivery simulated)</h2><table><tr><th>At</th><th>Enquiry</th><th>Kind</th><th>Channel</th><th>Status</th><th>Text</th></tr>{outbox}</table>
</body></html>"""
