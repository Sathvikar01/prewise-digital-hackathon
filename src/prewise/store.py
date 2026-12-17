"""Persistent CRM store (SQLite, stdlib `sqlite3`).

The pipeline keeps its working state in memory (evaluation forbids file writes outside `log_dir`). When it is built
with a database path (`PREWISE_DB_PATH`, opt-in, off by default) it writes that state here after every driver call
(ingest, advance_to, human_action), so the CRM survives the process and can be queried (`scripts/crm_query.py`).

Design
- One `sync` = one transaction (`BEGIN IMMEDIATE` ... `COMMIT`, rolled back on any error): a reader never sees half an
  event.
- Idempotent: every row is an upsert keyed by its natural id (contact id, enquiry id, message id, run id) or by its
  position in an append-only log (transitions, queues, results). Writing the same state twice changes nothing;
  rows the in-memory state no longer holds (rolled back after a processing error) are pruned in the same transaction.
- Ids (C1, Q1, m1, run-1) are unique within one pipeline session (one `reset`), so every key starts with
  `session_id`. A production deployment runs one long session; tests and evaluation start a new one per reset.
- De-duplication lives in the pipeline (L0 event keys, identity resolution and merges); the store records its result:
  `inbound_messages` has one row per event key (unique), merged contacts carry `merged_into`, and the `leads` view
  lists enquiries under their surviving contact.
- Audit: `agent_runs` keeps model, prompt version, input hash, gateway call ids, the submitted decision, verifier
  violations and the gate; `decisions` keeps every routing decision per enquiry; `transitions` the status history.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY, started_at TEXT NOT NULL, updated_at TEXT NOT NULL, pipeline_version TEXT,
    model TEXT, prompt_version TEXT, config_versions TEXT, tunables TEXT);
CREATE TABLE IF NOT EXISTS contacts (
    session_id TEXT NOT NULL, contact_id TEXT NOT NULL, name TEXT, opted_out INTEGER NOT NULL DEFAULT 0,
    opted_out_at TEXT, send_blocked INTEGER NOT NULL DEFAULT 0, safety_hold INTEGER NOT NULL DEFAULT 0,
    merged_into TEXT, PRIMARY KEY (session_id, contact_id));
CREATE TABLE IF NOT EXISTS contact_identifiers (
    session_id TEXT NOT NULL, contact_id TEXT NOT NULL, type TEXT NOT NULL, value TEXT NOT NULL, tier TEXT NOT NULL,
    origin_event_key TEXT, PRIMARY KEY (session_id, contact_id, type, value));
CREATE INDEX IF NOT EXISTS ix_identifier_value ON contact_identifiers (type, value);
CREATE TABLE IF NOT EXISTS merges (
    session_id TEXT NOT NULL, idx INTEGER NOT NULL, surviving_contact_id TEXT NOT NULL, merged_contact_id TEXT NOT NULL,
    basis TEXT, at TEXT NOT NULL, actor TEXT NOT NULL, PRIMARY KEY (session_id, idx));
CREATE TABLE IF NOT EXISTS merge_suggestions (
    session_id TEXT NOT NULL, idx INTEGER NOT NULL, contact_a TEXT NOT NULL, contact_b TEXT NOT NULL, basis TEXT,
    at TEXT NOT NULL, PRIMARY KEY (session_id, idx));
CREATE TABLE IF NOT EXISTS inbound_messages (
    session_id TEXT NOT NULL, record_id TEXT NOT NULL, event_key TEXT NOT NULL, source TEXT NOT NULL,
    provider_event_id TEXT, received_at TEXT NOT NULL, contact_id TEXT NOT NULL, enquiry_ids TEXT NOT NULL,
    text TEXT NOT NULL, form_fields TEXT NOT NULL, PRIMARY KEY (session_id, record_id),
    UNIQUE (session_id, event_key));
CREATE TABLE IF NOT EXISTS enquiries (
    session_id TEXT NOT NULL, enquiry_id TEXT NOT NULL, contact_id TEXT NOT NULL, status TEXT NOT NULL,
    owner TEXT NOT NULL, first_source TEXT NOT NULL, score TEXT, confidence REAL, probabilities TEXT, reason TEXT,
    signals TEXT, manipulation_flag INTEGER NOT NULL DEFAULT 0, sensitive_category TEXT, urgency TEXT,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, versions TEXT, PRIMARY KEY (session_id, enquiry_id));
CREATE TABLE IF NOT EXISTS enquiry_fields (
    session_id TEXT NOT NULL, enquiry_id TEXT NOT NULL, field TEXT NOT NULL, status TEXT NOT NULL, value TEXT,
    evidence TEXT, PRIMARY KEY (session_id, enquiry_id, field));
CREATE TABLE IF NOT EXISTS decisions (
    session_id TEXT NOT NULL, enquiry_id TEXT NOT NULL, seq INTEGER NOT NULL, event_key TEXT NOT NULL, run_id TEXT,
    at TEXT NOT NULL, score TEXT, confidence REAL, probabilities TEXT, proposed_action TEXT, gate TEXT,
    applied_action TEXT, PRIMARY KEY (session_id, enquiry_id, seq));
CREATE TABLE IF NOT EXISTS transitions (
    session_id TEXT NOT NULL, idx INTEGER NOT NULL, enquiry_id TEXT NOT NULL, from_status TEXT, to_status TEXT NOT NULL,
    at TEXT NOT NULL, actor TEXT NOT NULL, reason TEXT NOT NULL, event_key TEXT, run_id TEXT,
    PRIMARY KEY (session_id, idx));
CREATE INDEX IF NOT EXISTS ix_transitions_enquiry ON transitions (session_id, enquiry_id);
CREATE TABLE IF NOT EXISTS outbound_messages (
    session_id TEXT NOT NULL, message_id TEXT NOT NULL, contact_id TEXT NOT NULL, enquiry_id TEXT, channel TEXT NOT NULL,
    to_address TEXT NOT NULL, kind TEXT NOT NULL, template_id TEXT NOT NULL, text TEXT NOT NULL, slots TEXT,
    fact_ids TEXT, offered_slot_ids TEXT, chosen_slot_id TEXT, fields_asked TEXT, idempotency_key TEXT NOT NULL,
    created_at TEXT NOT NULL, delivery_status TEXT NOT NULL, triggered_by_event_key TEXT,
    PRIMARY KEY (session_id, message_id));
CREATE INDEX IF NOT EXISTS ix_outbound_enquiry ON outbound_messages (session_id, enquiry_id);
CREATE TABLE IF NOT EXISTS meetings (
    session_id TEXT NOT NULL, enquiry_id TEXT NOT NULL, slot_id TEXT NOT NULL, start TEXT NOT NULL, link TEXT NOT NULL,
    booked_at TEXT NOT NULL, PRIMARY KEY (session_id, enquiry_id, slot_id));
CREATE TABLE IF NOT EXISTS notifications (
    session_id TEXT NOT NULL, idx INTEGER NOT NULL, enquiry_id TEXT NOT NULL, recipient TEXT NOT NULL,
    reason TEXT NOT NULL, event_key TEXT, at TEXT NOT NULL, PRIMARY KEY (session_id, idx));
CREATE TABLE IF NOT EXISTS review_queue (
    session_id TEXT NOT NULL, idx INTEGER NOT NULL, enquiry_id TEXT, event_key TEXT, reason TEXT NOT NULL,
    urgency TEXT, at TEXT NOT NULL, PRIMARY KEY (session_id, idx));
CREATE TABLE IF NOT EXISTS error_queue (
    session_id TEXT NOT NULL, idx INTEGER NOT NULL, event_key TEXT, reason TEXT NOT NULL, component TEXT,
    attempts INTEGER NOT NULL, at TEXT NOT NULL, PRIMARY KEY (session_id, idx));
CREATE TABLE IF NOT EXISTS agent_runs (
    session_id TEXT NOT NULL, run_id TEXT NOT NULL, event_key TEXT NOT NULL, enquiry_ids TEXT, mode TEXT NOT NULL,
    llm_turns INTEGER NOT NULL, tool_calls TEXT, rejected_submits INTEGER NOT NULL, outcome TEXT NOT NULL, gate TEXT,
    model TEXT NOT NULL, prompt_version TEXT NOT NULL, input_hash TEXT, llm_call_ids TEXT, decision TEXT,
    violations TEXT, raw_output_ref TEXT, PRIMARY KEY (session_id, run_id));
CREATE TABLE IF NOT EXISTS event_results (
    session_id TEXT NOT NULL, idx INTEGER NOT NULL, event_key TEXT NOT NULL, outcome TEXT NOT NULL,
    PRIMARY KEY (session_id, idx));

-- one row per enquiry (a lead), under its surviving contact, with the contact's primary details
CREATE VIEW IF NOT EXISTS leads AS
SELECT e.session_id, e.enquiry_id, e.status, e.owner, e.score, e.confidence, e.reason, e.first_source,
       e.created_at, e.updated_at, e.sensitive_category, e.urgency, e.manipulation_flag,
       c.contact_id, c.name, c.opted_out,
       (SELECT value FROM contact_identifiers i WHERE i.session_id = c.session_id AND i.contact_id = c.contact_id
          AND i.type = 'email' ORDER BY i.tier LIMIT 1) AS email,
       (SELECT value FROM contact_identifiers i WHERE i.session_id = c.session_id AND i.contact_id = c.contact_id
          AND i.type = 'phone' ORDER BY i.tier LIMIT 1) AS phone,
       (SELECT value FROM contact_identifiers i WHERE i.session_id = c.session_id AND i.contact_id = c.contact_id
          AND i.type = 'ig_handle' ORDER BY i.tier LIMIT 1) AS ig_handle
FROM enquiries e JOIN contacts c ON c.session_id = e.session_id AND c.contact_id = e.contact_id;

-- the activity history of one enquiry, in time order
CREATE VIEW IF NOT EXISTS lead_activity AS
SELECT session_id, enquiry_id, at, 'status' AS kind,
       COALESCE(from_status, '-') || ' -> ' || to_status || ' (' || reason || ', ' || actor || ')' AS detail,
       event_key, idx AS ord
FROM transitions
UNION ALL
SELECT session_id, enquiry_id, at, 'decision',
       'score=' || COALESCE(score, '-') || ' conf=' || COALESCE(printf('%.2f', confidence), '-') || ' proposed=' ||
       COALESCE(proposed_action, '-') || ' gate=' || COALESCE(gate, '-') || ' applied=' || COALESCE(applied_action, '-'),
       event_key, seq
FROM decisions
UNION ALL
SELECT session_id, enquiry_id, created_at, 'outbound',
       kind || ' via ' || channel || ' [' || delivery_status || '] ' || template_id, triggered_by_event_key, 0
FROM outbound_messages WHERE enquiry_id IS NOT NULL
UNION ALL
SELECT r.session_id, j.value, r.received_at, 'inbound', r.source || ': ' || substr(r.text, 1, 120), r.event_key, 0
FROM inbound_messages r, json_each(r.enquiry_ids) j
UNION ALL
SELECT session_id, enquiry_id, at, 'review', reason || ' (' || COALESCE(urgency, '-') || ')', event_key, idx
FROM review_queue WHERE enquiry_id IS NOT NULL
UNION ALL
SELECT session_id, enquiry_id, at, 'notification', recipient || ': ' || reason, event_key, idx FROM notifications
UNION ALL
SELECT session_id, enquiry_id, booked_at, 'meeting', slot_id || ' at ' || start || ' ' || link, NULL, 0 FROM meetings;
"""


def _j(x: Any) -> str | None:
    return None if x is None else json.dumps(x, ensure_ascii=False, sort_keys=True, default=str)


class Store:
    """SQLite persistence for the pipeline's CRM state. Thread safety: the caller serialises calls (the pipeline's
    driver lock); the connection is opened with check_same_thread=False so any thread holding that lock may write."""

    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None, timeout=30)
        self.conn.execute("PRAGMA foreign_keys = ON")
        if self.path != ":memory:":
            self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.executescript(SCHEMA)
        self.conn.execute("INSERT INTO meta(key, value) VALUES ('schema_version', ?) "
                          "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (str(SCHEMA_VERSION),))

    def close(self) -> None:
        self.conn.close()

    # ------------------------------------------------------------------ writing
    def sync(self, session_id: str, started_at: str, snap: Any) -> None:
        """Write one SystemSnapshot (prewise_contracts.snapshot) in one transaction, idempotently."""
        d = snap.model_dump(mode="json")
        c = self.conn
        c.execute("BEGIN IMMEDIATE")
        try:
            self._write(c, session_id, started_at, d)
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise

    def _write(self, c: sqlite3.Connection, sid: str, started_at: str, d: dict[str, Any]) -> None:
        p = d["pipeline"]
        now = max([started_at] + [r["at"] for r in d["transitions"]] + [r["received_at"] for r in d["inbound"]])
        self._upsert(c, "sessions", ["session_id"], [{
            "session_id": sid, "started_at": started_at, "updated_at": now, "pipeline_version": p["version"],
            "model": p["model"], "prompt_version": p["prompt_version"], "config_versions": _j(p["config_versions"]),
            "tunables": _j(p["tunables"])}])
        self._replace(c, sid, "contacts", ["contact_id"], [{
            "contact_id": x["contact_id"], "name": x["name"], "opted_out": int(x["opted_out"]),
            "opted_out_at": x["opted_out_at"], "send_blocked": int(x["send_blocked"]),
            "safety_hold": int(x["safety_hold"]), "merged_into": x["merged_into"]} for x in d["contacts"]])
        self._replace(c, sid, "contact_identifiers", ["contact_id", "type", "value"], [{
            "contact_id": x["contact_id"], "type": i["type"], "value": i["value"], "tier": i["tier"],
            "origin_event_key": i["origin_event_key"]} for x in d["contacts"] for i in x["identifiers"]])
        self._replace(c, sid, "merges", ["idx"], [{
            "idx": n, "surviving_contact_id": x["surviving_contact_id"], "merged_contact_id": x["merged_contact_id"],
            "basis": _j(x["basis"]), "at": x["at"], "actor": x["actor"]} for n, x in enumerate(d["merges"])])
        self._replace(c, sid, "merge_suggestions", ["idx"], [{
            "idx": n, "contact_a": x["contact_ids"][0], "contact_b": x["contact_ids"][1], "basis": _j(x["basis"]),
            "at": x["at"]} for n, x in enumerate(d["merge_suggestions"])])
        self._replace(c, sid, "inbound_messages", ["record_id"], [{
            "record_id": x["record_id"], "event_key": x["event_key"], "source": x["source"],
            "provider_event_id": x["provider_event_id"], "received_at": x["received_at"],
            "contact_id": x["contact_id"], "enquiry_ids": _j(x["enquiry_ids"]), "text": x["text"],
            "form_fields": _j(x["form_fields"])} for x in d["inbound"]])
        enqs, fields, decs = [], [], []
        for x in d["enquiries"]:
            enqs.append({
                "enquiry_id": x["enquiry_id"], "contact_id": x["contact_id"], "status": x["status"], "owner": x["owner"],
                "first_source": x["first_source"], "score": x["score"], "confidence": x["confidence"],
                "probabilities": _j(x["probabilities"]), "reason": x["reason"],
                "signals": _j([s["signal_id"] for s in x["signals"]]), "manipulation_flag": int(x["manipulation_flag"]),
                "sensitive_category": x["sensitive_category"], "urgency": x["urgency"], "created_at": x["created_at"],
                "updated_at": x["updated_at"], "versions": _j(x["versions"])})
            for name, r in x["readings"].items():
                fields.append({"enquiry_id": x["enquiry_id"], "field": name, "status": r["status"],
                               "value": _j(r["value"]), "evidence": _j(r["evidence"])})
            for n, r in enumerate(x["decisions"]):
                decs.append({"enquiry_id": x["enquiry_id"], "seq": n, "event_key": r["event_key"], "run_id": r["run_id"],
                             "at": r["at"], "score": r["score"], "confidence": r["confidence"],
                             "probabilities": _j(r["probabilities"]), "proposed_action": r["proposed_action"],
                             "gate": r["gate"], "applied_action": r["applied_action"]})
        self._replace(c, sid, "enquiries", ["enquiry_id"], enqs)
        self._replace(c, sid, "enquiry_fields", ["enquiry_id", "field"], fields)
        self._replace(c, sid, "decisions", ["enquiry_id", "seq"], decs)
        self._replace(c, sid, "transitions", ["idx"], [{
            "idx": n, "enquiry_id": x["enquiry_id"], "from_status": x["from_status"], "to_status": x["to_status"],
            "at": x["at"], "actor": x["actor"], "reason": x["reason"], "event_key": x["event_key"],
            "run_id": x["run_id"]} for n, x in enumerate(d["transitions"])])
        self._replace(c, sid, "outbound_messages", ["message_id"], [{
            "message_id": x["message_id"], "contact_id": x["contact_id"], "enquiry_id": x["enquiry_id"],
            "channel": x["channel"], "to_address": x["to_address"], "kind": x["kind"], "template_id": x["template_id"],
            "text": x["text"], "slots": _j(x["slots"]), "fact_ids": _j(x["fact_ids"]),
            "offered_slot_ids": _j(x["offered_slot_ids"]), "chosen_slot_id": x["chosen_slot_id"],
            "fields_asked": _j(x["fields_asked"]), "idempotency_key": x["idempotency_key"],
            "created_at": x["created_at"], "delivery_status": x["delivery_status"],
            "triggered_by_event_key": x["triggered_by_event_key"]} for x in d["outbound"]])
        self._replace(c, sid, "meetings", ["enquiry_id", "slot_id"], [{
            "enquiry_id": x["enquiry_id"], "slot_id": x["slot_id"], "start": x["start"], "link": x["link"],
            "booked_at": x["booked_at"]} for x in d["meetings"]])
        self._replace(c, sid, "notifications", ["idx"], [{
            "idx": n, "enquiry_id": x["enquiry_id"], "recipient": x["recipient"], "reason": x["reason"],
            "event_key": x["event_key"], "at": x["at"]} for n, x in enumerate(d["notifications"])])
        self._replace(c, sid, "review_queue", ["idx"], [{
            "idx": n, "enquiry_id": x["enquiry_id"], "event_key": x["event_key"], "reason": x["reason"],
            "urgency": x["urgency"], "at": x["at"]} for n, x in enumerate(d["review_queue"])])
        self._replace(c, sid, "error_queue", ["idx"], [{
            "idx": n, "event_key": x["event_key"], "reason": x["reason"], "component": x["component"],
            "attempts": x["attempts"], "at": x["at"]} for n, x in enumerate(d["error_queue"])])
        self._replace(c, sid, "agent_runs", ["run_id"], [{
            "run_id": x["run_id"], "event_key": x["event_key"], "enquiry_ids": _j(x["enquiry_ids"]), "mode": x["mode"],
            "llm_turns": x["llm_turns"], "tool_calls": _j(x["tool_calls"]), "rejected_submits": x["rejected_submits"],
            "outcome": x["outcome"], "gate": x["gate"], "model": x["model"], "prompt_version": x["prompt_version"],
            "input_hash": x["input_hash"], "llm_call_ids": _j(x["llm_call_ids"]), "decision": _j(x["decision"]),
            "violations": _j(x["violations"]), "raw_output_ref": x["raw_output_ref"]} for x in d["agent_runs"]])
        self._replace(c, sid, "event_results", ["idx"], [{
            "idx": n, "event_key": x["event_key"], "outcome": x["outcome"]} for n, x in enumerate(d["event_results"])])

    @staticmethod
    def _upsert(c: sqlite3.Connection, table: str, key: list[str], rows: Iterable[dict[str, Any]]) -> None:
        rows = list(rows)
        if not rows:
            return
        cols = list(rows[0])
        upd = [k for k in cols if k not in key]
        sql = (f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)}) "
               f"ON CONFLICT ({', '.join(key)}) DO "
               + (f"UPDATE SET {', '.join(f'{k} = excluded.{k}' for k in upd)}" if upd else "NOTHING"))
        c.executemany(sql, [tuple(r[k] for k in cols) for r in rows])

    def _replace(self, c: sqlite3.Connection, sid: str, table: str, key: list[str], rows: list[dict[str, Any]]) -> None:
        """Upsert the session's rows by key, then prune the session's rows whose key the state no longer holds."""
        rows = [{"session_id": sid, **r} for r in rows]
        self._upsert(c, table, ["session_id", *key], rows)
        live = {tuple(r[k] for k in key) for r in rows}
        stale = [k for k in c.execute(f"SELECT {', '.join(key)} FROM {table} WHERE session_id = ?", (sid,))
                 if tuple(k) not in live]
        if stale:
            c.executemany(f"DELETE FROM {table} WHERE session_id = ? AND "
                          + " AND ".join(f"{k} = ?" for k in key), [(sid, *k) for k in stale])

    # ------------------------------------------------------------------ reading (scripts/crm_query.py)
    def query(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        cur = self.conn.cursor()
        cur.row_factory = sqlite3.Row
        return cur.execute(sql, args).fetchall()

    def sessions(self) -> list[sqlite3.Row]:
        return self.query("SELECT * FROM sessions ORDER BY started_at, session_id")

    def leads(self, session_id: str | None = None, status: str | None = None, include_merged: bool = False
              ) -> list[sqlite3.Row]:
        sql = ("SELECT l.* FROM leads l JOIN contacts c ON c.session_id = l.session_id AND c.contact_id = l.contact_id "
               "WHERE 1 = 1")
        args: list[Any] = []
        if not include_merged:
            sql += " AND c.merged_into IS NULL"
        if session_id:
            sql += " AND l.session_id = ?"
            args.append(session_id)
        if status:
            sql += " AND l.status = ?"
            args.append(status.upper())
        return self.query(sql + " ORDER BY l.session_id, l.created_at, l.enquiry_id", tuple(args))

    def history(self, session_id: str, enquiry_id: str) -> list[sqlite3.Row]:
        return self.query("SELECT at, kind, detail, event_key FROM lead_activity WHERE session_id = ? AND enquiry_id = ? "
                          "ORDER BY at, CASE kind WHEN 'inbound' THEN 0 WHEN 'decision' THEN 1 WHEN 'outbound' THEN 2 "
                          "WHEN 'status' THEN 3 ELSE 4 END, ord", (session_id, enquiry_id))

    def fields(self, session_id: str, enquiry_id: str) -> list[sqlite3.Row]:
        return self.query("SELECT field, status, value FROM enquiry_fields WHERE session_id = ? AND enquiry_id = ? "
                          "ORDER BY field", (session_id, enquiry_id))
