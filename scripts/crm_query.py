"""Query the persistent CRM store written by the pipeline when PREWISE_DB_PATH is set (src/prewise/store.py).

    python scripts/crm_query.py DB sessions                       # pipeline sessions (model, prompt version)
    python scripts/crm_query.py DB leads [--status HUMAN_REVIEW] [--session S] [--all]
    python scripts/crm_query.py DB show Q1 [--session S]          # one lead: details, extracted fields, history
    python scripts/crm_query.py DB queues [--session S]           # human review and error queues

Without --session the latest session is used for `show` and `queues`; `leads` lists every session. Contact details
are printed as stored: run it only where you may see lead PII."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from prewise.store import Store  # noqa: E402


def _latest(st: Store) -> str | None:
    rows = st.query("SELECT session_id FROM sessions ORDER BY updated_at DESC, started_at DESC LIMIT 1")
    return rows[0]["session_id"] if rows else None


def _table(rows: list[dict], cols: list[str]) -> str:
    if not rows:
        return "(none)"
    w = {c: max(len(c), *(len("" if r[c] is None else str(r[c])) for r in rows)) for c in cols}
    out = ["  ".join(c.ljust(w[c]) for c in cols), "  ".join("-" * w[c] for c in cols)]
    out += ["  ".join(("" if r[c] is None else str(r[c])).ljust(w[c]) for c in cols) for r in rows]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("db")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sessions")
    lp = sub.add_parser("leads")
    lp.add_argument("--status")
    lp.add_argument("--session")
    lp.add_argument("--all", action="store_true", help="include enquiries of merged (non-surviving) contacts")
    sp = sub.add_parser("show")
    sp.add_argument("enquiry_id")
    sp.add_argument("--session")
    qp = sub.add_parser("queues")
    qp.add_argument("--session")
    a = ap.parse_args(argv)
    if not Path(a.db).exists():
        print(f"no database at {a.db}", file=sys.stderr)
        return 2
    st = Store(a.db)
    if a.cmd == "sessions":
        rows = [dict(r) for r in st.sessions()]
        print(_table(rows, ["session_id", "started_at", "updated_at", "model", "prompt_version", "pipeline_version"]))
    elif a.cmd == "leads":
        rows = [dict(r) for r in st.leads(a.session, a.status, a.all)]
        for r in rows:
            r["confidence"] = None if r["confidence"] is None else f"{r['confidence']:.2f}"
            r["contact"] = r["email"] or r["ig_handle"] or r["phone"]
        print(_table(rows, ["session_id", "enquiry_id", "status", "score", "confidence", "owner", "first_source",
                            "contact_id", "name", "contact", "updated_at"]))
    elif a.cmd == "show":
        sid = a.session or _latest(st)
        lead = [dict(r) for r in st.leads(sid, None, True) if r["enquiry_id"] == a.enquiry_id]
        if not lead:
            print(f"no enquiry {a.enquiry_id} in session {sid}", file=sys.stderr)
            return 1
        r = lead[0]
        print(f"{r['enquiry_id']} (session {sid})  status={r['status']} owner={r['owner']} score={r['score']} "
              f"confidence={r['confidence']}")
        print(f"contact {r['contact_id']}: name={r['name']} email={r['email']} phone={r['phone']} "
              f"instagram={r['ig_handle']} opted_out={bool(r['opted_out'])}")
        print(f"source={r['first_source']} created={r['created_at']} updated={r['updated_at']} "
              f"sensitive={r['sensitive_category']} manipulation={bool(r['manipulation_flag'])}")
        print(f"reason: {r['reason']}")
        print("\nextracted fields:")
        for f in st.fields(sid, a.enquiry_id):
            v = json.loads(f["value"]) if f["value"] else None
            print(f"  {f['field']:<15} {f['status']:<8} {json.dumps(v, ensure_ascii=False) if v else ''}")
        print("\nhistory:")
        print(_table([dict(h) for h in st.history(sid, a.enquiry_id)], ["at", "kind", "detail", "event_key"]))
    elif a.cmd == "queues":
        sid = a.session or _latest(st)
        print("human review queue:")
        print(_table([dict(x) for x in st.query("SELECT enquiry_id, reason, urgency, event_key, at FROM review_queue "
                                                "WHERE session_id = ? ORDER BY idx", (sid,))],
                     ["enquiry_id", "reason", "urgency", "event_key", "at"]))
        print("\nerror queue (resolved = a later result for the same event key was applied or reviewed):")
        rows = [dict(x) for x in st.query(
            "SELECT q.event_key, q.reason, q.component, q.attempts, q.at, EXISTS (SELECT 1 FROM event_results r "
            "WHERE r.session_id = q.session_id AND r.event_key = q.event_key AND r.outcome IN ('applied', 'review')) "
            "AS resolved FROM error_queue q WHERE q.session_id = ? ORDER BY q.idx", (sid,))]
        print(_table(rows, ["event_key", "reason", "component", "attempts", "at", "resolved"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
