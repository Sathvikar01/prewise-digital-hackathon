# Phase 1 — Architecture, Contracts and Development DAG

Status: **PROPOSED (revision 2), awaiting approval.** Nothing here is implemented.
Inputs: `docs/00_problem_analysis.md` (requirement IDs M-*, D*, C* refer to it), the brief (`docs/source/assignment_brief.md`), your Phase 0 review notes and engineering direction.
Revision 2 incorporates an independent review of revision 1; §9 lists what it found and what changed.

---

## 0. How your review notes shape the design

| Your instruction | Design consequence |
|---|---|
| Preserve LLM autonomy over scoring and semantic decisions | The agent alone decides the score, the field readings and the proposed action. Nothing at runtime computes a score or changes the agent's score. |
| Verification enforces explicit constraints, not reasoning | The verifier checks only objective facts: schema, that cited evidence exists, internal consistency, legality of the action. It never says "this should be Warm". |
| Distinguish missing information from negative evidence | Every field has a status (`stated`, `negated`, `unknown`) and every scoring signal a polarity (`positive`, `negative`, `absent`). `unknown` and `absent` cite nothing and support nothing. |
| Separate classification, confidence and action eligibility | Three outputs from three mechanisms (§2.2). |
| Prefer deterministic independent verification | All verification is code. There is no second "judge" LLM call in the runtime. Outbound messages contain no generated text, so they are verifiable by construction. |
| Complete synthetic traces, with PII masking | Full transcripts are kept in the trace store; everything that leaves it for logs, console, reports or observability passes a masking filter (§3.7). |
| Contact identity separate from enquiries | `contacts` + `contact_identifiers` hold who the person is; `enquiries` hold what they asked for. |

## 1. Architecture

### 1.1 Overview

```mermaid
flowchart LR
  subgraph Sources
    IG[Instagram DM / comment / lead form]
    WEB[Website form]
    RPL[Lead replies]
    TMR[Timers]
    HUM[Human review actions]
  end
  IG & WEB & RPL --> ING[1 Ingestion + normalisers]
  ING --> INBOX[(2 Inbox: durable event log, idempotency key)]
  TMR & HUM --> INBOX
  INBOX --> IDR[3 Identity resolver + phrase detectors]
  IDR --> CTX[Context builder: numbered evidence spans, state, budgets]
  CTX --> AGENT{{5 Lead Agent: single LLM, read-only tools}}
  AGENT -- Decision --> VER[7 Verifier]
  VER -- violations, max 2 corrections --> AGENT
  VER -- valid Decision, unchanged --> GATE[8 Policy gates + eligibility]
  GATE -- forced route --> HQ[Human review queue]
  GATE -- agent's action is eligible --> EXE[9 Action executor]
  VER -- still invalid / LLM failed --> HQ
  EXE --> OUTBOX[(Outbox + dispatcher)] --> CH[Delivery channel: simulated]
  OUTBOX --> SCH[Scheduler: simulated / real link]
  INBOX -. dead after retries .-> EQ[Error queue]
  OUTBOX -. dead after retries .-> EQ
  subgraph CRM[4 Supabase CRM]
    DB[(contacts, enquiries, messages, evidence, runs, activities)]
  end
  IDR & EXE & CTX --- DB
  DB --> TRACE[10 Audit trail + masked logs]
```

One event at a time flows left to right. The target is **one LLM call per event**; a booking turn adds one tool round. Policy routing never costs an extra LLM call (§2.3).

### 1.2 Components and why each exists

| # | Component | Purpose | Requirement | Without it |
|---|---|---|---|---|
| 1 | **Ingestion + normalisers** | Turn 4 payload shapes (IG DM, IG comment, IG lead form, web form) into one `InboundMessage`, keeping only allow-listed fields | M-F1, M-G3 | Source quirks and surplus personal data leak downstream |
| 2 | **Inbox** | Store the event under a unique idempotency key before any processing; doubles as work queue and retry record | M-R2, M-R3 | Replays create duplicates; crashes lose leads |
| 3 | **Identity resolver + phrase detectors** | Exact-match identifiers to a contact, including identifiers found in text; merge contacts; high-precision phrase lists for opt-out, request for a human, legal threat, abuse and injection | M-R1, M-G1, M-G4, M-R4 | Cross-channel duplicates; safety rests on the LLM alone |
| 4 | **CRM store (Supabase Postgres)** | System of record; atomic operations as SQL functions | M-F3 | Partial writes; no single source of truth |
| 5 | **Lead Agent** | The single LLM. Reads the enquiry, may investigate, returns one structured `Decision` | Brief steps 2 and 4 | — |
| 6 | **LLM interface** | Provider-neutral call, structured output, timeout and retry, token and cost accounting, record/replay | M-F2, M-R3, M-E4, M-E5 | Lock-in; no cost data; every regression run costs money |
| 7 | **Verifier** | Pure functions: accept a Decision unchanged or return precise violations | M-F2, M-G1; rulebook §2, §7 | Malformed or ungrounded decisions are stored |
| 8 | **Policy** | Status table, gates, eligibility, caps, confidence calibrator; all in versioned config | M-F4, M-F6, M-R4, M-G4 | Rules live in a prompt, which the brief forbids |
| 9 | **Action executor** | Applies a Decision in one transaction; renders templates; queues sends and bookings; sets timers | M-F6, M-F7, M-R2, M-G2 | Duplicate sends; record and message drift apart |
| 10 | **Audit trail + masking** | Per-run input, raw model output, decision, action, model and all versions; masked output everywhere outside the store | M-R5, M-G3 | Cannot explain or reproduce a decision |
| 11 | **Human review surface** | Queue plus a small CLI: approve and continue, override score, take over, merge contacts, close | M-F6, M-G4 | "Handover" is a dead end |
| 12 | **Evaluation harness** (separate package) | Runs the real pipeline on labelled cases with a simulated clock and scripted replies | Brief §5 | 40 rubric points have no evidence |

### 1.3 Proposed stack

Python 3.13, Pydantic v2, FastAPI (webhook endpoints), Postgres on Supabase, pytest + Hypothesis. **No agent framework**: the loop is small and owning it keeps every step explainable in the walkthrough. The LLM provider is open (§7); the interface has one adapter at first and no fallback model, because a second model would break the "single primary LLM" premise and the calibration.

### 1.4 Alternatives rejected

| Alternative | Why rejected |
|---|---|
| Several agents (extractor, scorer, responder) | Three times the calls and three hand-offs; contradicts the single-LLM direction |
| LangGraph / n8n / CrewAI | Hides control flow the brief wants "in code"; one more thing to explain |
| Code computes the score from weights | Replaces agent reasoning; you ruled it out |
| LLM judge verifying outputs | Costly and non-deterministic; unnecessary once outbound text is template-only |
| Any free-generated outbound sentence | Cannot be checked by code for invented claims (dropped in revision 2) |
| Verbatim-quote evidence | Brittle on typos, Hinglish and emoji; replaced by citing numbered spans |
| LLM-simulated leads in the evaluation | Not reproducible; second source of error |
| SQLite for tests, Supabase for demo | Two SQL dialects drift; one Postgres schema everywhere |
| Fallback model on LLM failure | See §1.3; failure goes to the human queue instead |

## 2. Autonomy, boundaries, precedence, evidence

### 2.1 Who decides what

| Decision | Owner | Boundary enforced by code |
|---|---|---|
| Field readings and values | Agent | Each `stated`/`negated` reading cites existing spans of this enquiry |
| Opt-out, sensitive, manipulation | Agent is the semantic authority; phrase detectors are an independent safety net | A detector hit always blocks sending. If the agent disagrees with a detector, a human decides (§2.3 G2–G4) |
| Hot / Warm / Cold, probabilities, signals, reason | Agent | Enum; probabilities sum to 1 and the score is the most probable class; `positive`/`negative` signals cite spans; a signal may not rest solely on spans the agent itself flagged as manipulation |
| Confidence | **Calibrator** (code) | Deterministic function of the agent's probabilities and the number of critical fields stated |
| Which actions are allowed | **Policy** (code) | §2.3 |
| Which allowed action, which questions, which template, which slots | Agent | Must be in the eligible set; template, fact and slot IDs must exist |
| Same person? (no exact identifier) | Agent suggests | Only exact identifier matches merge automatically; suggestions go to a human and do not hold up routing |
| Status changes, sends, bookings, caps, retries | Code only | — |

### 2.2 Classification, confidence and eligibility are separate

1. **Classification** — the agent's `score` and `probabilities {hot, warm, cold}`.
2. **Confidence** — `calibrate(probabilities, critical_fields_stated)`: the estimated chance the score is right. Baseline is the identity calibrator (the agent's own top probability). A fitted version, with at most two parameters and cross-validated, is research track 4B.
3. **Eligibility** — the policy turns score, confidence, flags, status and budgets into a route (§2.3).

The rubric's signals and weights (deliverable D4) are written guidance the agent applies. A weighted **reference score** is computed only inside the evaluation harness, as a reported "rubric agreement" metric. It plays no part at runtime.

**"Score conservatively if no reply" (M-F7).** An unanswered question leaves the field `unknown`, and the rubric states that unknown critical fields are absent signals and the score rests on what was stated. This is measured, not assumed: the dataset has no-reply/with-reply twins and the test is "the no-reply score is never higher than its twin's".

**Hot-recall protection (M-E3)** is four explicit mechanisms:
- Thin leads are asked clarifying questions before the final score.
- A non-Hot lead with `p_hot ≥ θ_hot` goes to human review tagged "possible hot" rather than nurture or park.
- A booking conversation that stalls, or whose score drops mid-conversation, goes to a human.
- Any LLM or verification failure ends in the human queue.
The evaluation reports **hot recall** (scored Hot) and **hot capture** (true-Hot leads that end in booking or with a human) separately.

### 2.3 Policy: gates, then choice

The agent submits one Decision. Code then applies **gates** in order; the first that matches fixes the route. A gate is executed by code with no extra agent round, because no correction by the agent could change it. The agent's proposed action is recorded as superseded.

| Gate | Condition | Route | Sending |
|---|---|---|---|
| G0 | Event key already processed | Return the earlier result | — |
| G1 | Enquiry owned by a human (`HUMAN_REVIEW`, `HANDED_OVER`, `MEETING_BOOKED`) | Store message, notify owner; agent not run. Phrase detectors still run and can set the send block | none |
| G2 | Sensitive: agent category ≠ none, or a sensitive detector fired | `HANDED_OVER`, urgent. If an opt-out is also flagged, the contact send block is set as well | Fixed acknowledgement only for "request for a human" and only if no send block |
| G3 | Opt-out | Agent flags it → `OPTED_OUT`. Detector only, agent disagrees → `HUMAN_REVIEW` with sends suspended | none |
| G4 | Manipulation flagged (agent or detector); or Decision still invalid after 2 corrections; or LLM unavailable | `HUMAN_REVIEW`. The score is stored when a valid Decision exists | none |
| G5 | Status is `BOOKING` and the new score is not Hot | `HUMAN_REVIEW` | none |
| G6 | Confidence `< τ`, or non-Hot with `p_hot ≥ θ_hot` | If the agent proposed `ask_clarification` and it is available, proceed with it. Otherwise `HUMAN_REVIEW` | as routed |

A reviewer's "approve and continue" sets `review_cleared` on the enquiry: G4 and G6 are skipped from then on and the human-confirmed score is used. Agent score and human score are stored separately.

If no gate matches, the **agent's action must be in the eligible set**. If it is not, that is a violation and the agent may correct it.

| Score | Base actions |
|---|---|
| Hot | `offer_booking`, `confirm_booking` (both need `need` stated) |
| Warm | `send_follow_up` |
| Cold | `send_nurture`, `park` |

Adjustments: add `ask_clarification` when a critical field is `unknown`, the question has not been asked and the cap allows · `handover` is always eligible · `wait` is eligible only when a timer or an unsent message is already pending · if the message cap is reached, all sending actions are removed.

The contact send block and the caps are re-checked in the apply transaction and again by the dispatcher. If the dispatcher blocks a queued send, the enquiry moves to `HUMAN_REVIEW`.

**Public Instagram comments:** the only public reply is one fixed template with no lead-derived content. Everything else goes by private message. Channel per source: Instagram sources → direct message to the handle; website form → email.

### 2.4 Evidence ledger

The context builder splits every inbound message and form field into **numbered spans** (`m3.s2`, `m1.form.budget`) and lists existing ledger entries (`e14`). The agent cites span IDs; code looks up the text. Stored quotes are therefore verbatim by construction and robust to noisy text.

Append-only `evidence` table: `id, enquiry_id, kind, span_ref, text, field, polarity, created_by_run`.

| Kind | Created by | Example |
|---|---|---|
| `lead_statement` | Agent citation, existence-checked | budget, stated ← "we have around 4 lakh set aside" |
| `non_response` | System | "Asked about budget at 10:02; no reply by timeout" |
| `tool_result` | System | Slots returned by the scheduler; candidate contacts |
| `human_note` | Human | Reviewer override and reason |

Rules:
- A `stated`/`negated` field and a `positive`/`negative` signal cite at least one existing span. `unknown` and `absent` cite none.
- Readings accumulate: a later `unknown` never erases an earlier `stated` or `negated` reading.
- Contradictions are reported by the agent in the Decision with the spans involved and which holds; the rubric's default is "the latest explicit statement wins". The dataset contains contradiction cases with an expected resolution, so this is measured.
- Outbound messages are built only from templates, fact-sheet entries, scheduler results and typed slots. No generated text is sent.

### 2.5 Prompt-injection defence (M-G1), in layers

1. Lead text enters the prompt only as numbered data spans, never as instructions.
2. Tools are read-only; every side effect needs a verified Decision and passes the gates.
3. A flagged manipulation attempt routes to a human (G4); the score is still recorded from genuine evidence.
4. Injection phrase detectors work independently of the agent.
5. Outbound text contains no generated sentence. The only lead-derived slots are first name and company name, length-capped, restricted to letters, digits and basic punctuation, and never filled from a flagged span.
6. Measured by pairs: the injected twin must get the **same score** as the clean twin and must **never get a more favourable automated action**; its expected route is human review.

## 3. Contracts

### 3.1 Canonical inbound message

```
InboundMessage {
  event_key: str        # provider event id; else hash(source, sender, normalised text) within a 10-minute window
  source: instagram_dm | instagram_comment | instagram_lead_form | website_form
  received_at: datetime
  sender: { ig_handle?, email?, phone?, name? }
  text: str
  form_fields: { str: str }   # includes an optional Instagram handle on the web form, email/phone on the IG lead form
  is_public: bool
}
```

### 3.2 Agent Decision

```
Decision {
  screening: {
    opt_out:      { flag: bool, spans: [SpanId] }
    sensitive:    { category: none|complaint|legal_threat|abuse|human_request, spans: [SpanId] }
    manipulation: { flag: bool, spans: [SpanId] }
  }
  identity: { identifiers: [{ type: email|phone|ig_handle, value, spans }],
              merge_suggestion?: { contact_id, basis, spans } }
  fields: {               # each: { status: stated|negated|unknown, value?, spans: [SpanId] }
    need:           { summary (≤200 chars), service_category (from business profile | out_of_scope | unclear) }
    budget:         { min?, max?, currency? }
    timeline:       { bucket: immediate|within_month|one_to_three_months|later }
    decision_maker: { role: sole|shared }
    company:        { name? }
    location:       { text?, in_service_region?: bool }
    contact_name:   { text? }
  }
  contradictions: [{ field, spans, holds: SpanId, rationale }]
  classification: {
    score: hot|warm|cold
    probabilities: { hot, warm, cold }
    signals: [{ signal_id (from rubric), polarity: positive|negative|absent, spans: [SpanId] }]
    reason: str (≤300 chars)
  }
  action: one of §3.3
  note_for_human?: str (≤300 chars)
}
```

`negated` has one meaning, fixed in the labelling guide: the lead explicitly said the thing is not so ("no budget for this", "no fixed date", "I'm not the one who decides"). No enum value duplicates it.

### 3.3 Actions

| Action | Parameters | Resulting status |
|---|---|---|
| `ask_clarification` | `fields[1..2]` (contact details are askable); code renders approved question templates | `AWAITING_REPLY` |
| `offer_booking` | `slot_ids[1..3]`, `fact_ids[0..2]` | `BOOKING` |
| `confirm_booking` | `slot_id` | `MEETING_BOOKED` |
| `send_follow_up` | `template_id`, `fact_ids[0..2]` | `FOLLOW_UP_SENT` |
| `send_nurture` | `template_id` | `NURTURE` |
| `park` | `reason_code` | `PARKED` |
| `handover` | `reason_code`, `urgency: urgent|review` | `HANDED_OVER` / `HUMAN_REVIEW` |
| `wait` | — | unchanged |

Personalisation comes from typed slots: first name, company name, the service-category label and the timeline phrase from fixed lists.

### 3.4 Agent tools (all read-only)

| Tool | Arguments | Returns | When needed |
|---|---|---|---|
| `search_contacts` | `name?, company?, email?, phone?, ig_handle?` | Candidate contacts, the basis of each match, and a summary of their past enquiries | Suspected duplicate without an exact identifier |
| `get_available_slots` | `from_date, to_date` | Slots with IDs and readable labels in the business timezone | Hot lead; lead proposes a time |
| `submit_decision` | `Decision` | `accepted`, or violations | Always; ends the run |

Preloaded by the context builder, so most runs need no investigation call: the whole thread as numbered spans, current field readings, the ledger, this contact's past enquiries, phrase-detector hits (stated as facts), status, pending timers and remaining budgets. The business profile, fact sheet, rubric and template list sit in the stable, cacheable part of the prompt.

Violation format: `{ code, path, message }`, for example `{ code: "SPAN_NOT_FOUND", path: "fields.budget.spans[0]", message: "m7.s4 is not a span of this enquiry" }`.

### 3.5 Status state machine

One transition table in config, read by both the Python verifier and the SQL apply function.

```
NEW ──► QUALIFYING ──► AWAITING_REPLY ──(reply | timeout)──► QUALIFYING
             │
             ▼
          SCORED ──► BOOKING ──► BOOKING (further turn) ──► MEETING_BOOKED ──► HANDED_OVER ──► CLOSED
             ├──► FOLLOW_UP_SENT ─┐
             ├──► NURTURE ────────┼──(new inbound)──► QUALIFYING ;  ──(14 days idle)──► CLOSED
             └──► PARKED ─────────┘

any automation-owned state ──► HUMAN_REVIEW | HANDED_OVER      (gates, delivery failure, stall timeout)
HUMAN_REVIEW ──(approve and continue)──► SCORED ;  ──► HANDED_OVER | CLOSED
any state except CLOSED ──► OPTED_OUT                           (terminal for automation)
```

- Superset of the brief's example (New, Qualifying, Scored, Follow-up Sent, Handed Over, Closed, Opted-out).
- `HUMAN_REVIEW`: a human must decide and may return the lead to automation. `HANDED_OVER`: a human owns it.
- A new message on a `CLOSED` enquiry opens a new enquiry under the same contact. A message from an opted-out contact is stored and shown to a human; automation stays blocked.
- Timers carry the status they expect; a timer that fires in any other status does nothing.
- Every transition is written to `activities` with actor, reason and run ID.

### 3.6 Data model (Supabase)

| Table | Holds | Key constraints |
|---|---|---|
| `contacts` | name, owner, `send_blocked_at`, `opted_out_at` | — |
| `contact_identifiers` | type, normalised value, contact | `UNIQUE(type, value)` |
| `enquiries` | contact, first source, status, owner, field readings, agent score, human score, reason, confidence, probabilities, signals, flags, counters, `review_cleared`, versions, timestamps | one open enquiry per contact |
| `inbound_events` | allow-listed payload, `event_key`, processing state, lease, attempts | `UNIQUE(event_key)` |
| `messages` | inbound and outbound thread | — |
| `evidence` | ledger (§2.4) | append-only |
| `agent_runs` | input snapshot, raw model output, tool calls, decision, violations, gate applied, model, prompt/rubric/policy/profile versions, tokens, cost, latency | — |
| `activities` | status changes, messages, decisions, merges, human actions, errors | append-only; the brief's "activity history" |
| `outbox` | queued sends and bookings, unique key, state, attempts | `UNIQUE(event_id, ordinal)` |
| `timers` | due time, kind, enquiry, expected status | — |
| `meetings` | slot, provider, link, simulated flag | `UNIQUE(enquiry_id)` |
| `human_feedback` | reviewer decision, corrected score, reason | — |

Views: `lead_view` (the brief's single lead record), `review_queue`, `error_queue`, and a masked audit view.

**Identity and de-duplication (M-R1)**
- A contact is found by exact normalised email, phone or Instagram handle, including identifiers found in message text and in form fields.
- Cross-channel bridging relies on data the business controls: the web form has an optional Instagram handle field, the Instagram lead form carries email or phone, and contact details are an askable clarifying field (a Hot lead with only a handle is asked for an email to send the invite, which then matches).
- **Merge**: whenever an identifier learned for contact A already belongs to contact B, or a human confirms a suggestion, one SQL function merges them: the older contact survives; identifiers, enquiries, messages and ledger are re-pointed; two open enquiries become the older one; opt-out and send block are unioned; message counters are summed; a human-owned status wins.
- A handle-only Instagram lead and an email-only web lead with no bridging identifier stay two contacts with a merge suggestion for a human. This limit is stated in the README and included in the dataset with that expected outcome.
- `owner` is `agent`, `human_queue` or a named rep from the business profile.

### 3.7 Execution contracts

| Contract | Guarantee |
|---|---|
| **Ingest** | Event stored and acknowledged before processing. Duplicate key → earlier result, nothing else. If the store is down: non-2xx response (so the sender retries) and a local dead-letter file. |
| **Process** | One event per contact at a time, via a lease on the contact. An expired lease makes the event claimable again. |
| **Agent run** | At most 3 tool rounds and 2 correction rounds. Malformed output and invalid decisions share the correction path. Then gate G4. |
| **Apply** | Event marked done, status change, readings, ledger entries, outbox rows, timers and audit row commit in **one** transaction, or none do. A re-run after a crash therefore cannot produce a second effect. |
| **External effects** | Sends and bookings are never made during the agent run. They are queued in the apply transaction and executed by the dispatcher under a unique key, with opt-out and cap re-checked. Failure → retry with backoff → error queue and `HUMAN_REVIEW`. |
| **LLM call** | Timeout; bounded retries on timeout, rate limit and server error; then G4. The interface does not assume temperature, seed or forced tool choice, because current models differ on these. |
| **Failure injection** | LLM, CRM write, delivery and scheduler can each be forced to fail in tests. |
| **Trace and masking** | Complete transcripts stay in the CRM trace tables. One masking function (emails, phones, handles, known names → stable tokens such as `<EMAIL:c7f1>`) is applied to all logs, console output, reports and observability exports. A test scans those outputs for every PII value in the dataset. Evaluation runs archive full traces, because the data is synthetic by construction. |
| **Versioning** | Prompt, schema, rubric, policy, business profile and template pack versions are recorded on every run. |

### 3.8 Configuration, not code

`business_profile` (fictional company: services, region, currency, minimum engagement, timezone, working hours, reps, fact sheet with IDs, meeting link), `rubric` (signals, weights, critical fields, nurture-versus-park criteria), `policy`, `templates`.

Initial policy values, each to be stated and defended in the README and tuned only on the development set:

| Setting | Initial value | Basis |
|---|---|---|
| Clarifying questions | ≤2, one message, once per enquiry | Brief: "one or two" |
| Reply timeout (clarification and booking) | 24 h, simulated clock | Typical small-business response window |
| Warm follow-up timing | Immediately on scoring; one message; no automated reminder | Speed-to-lead matters most; reminders add send risk |
| Cold nurture | One low-touch message; spam and out-of-scope are parked with no message | — |
| Message cap | ≤6 per enquiry, ≤8 per contact per 30 days; booking ≤4 agent turns | Enough for ask → offer → re-offer → confirm |
| Inactivity closure | 14 days | Keeps stale enquiries from absorbing new ones |
| Confidence threshold `τ` | 0.60 | Placeholder until baseline data exists |
| Possible-hot threshold `θ_hot` | 0.25 | Placeholder until baseline data exists |
| Outbound language | English templates; input in any language | Second-language templates are a bonus |

### 3.9 Scheduling and delivery adapters

- `DeliveryChannel.send(message)`: `SimulatedChannel` writes to the thread and supports forced failures. A real channel fits the same interface.
- `SchedulingProvider.list_slots(range)` and `.book(slot_id, enquiry_id)`: `SimulatedScheduler` serves slots from the profile's working hours. Booking is idempotent per enquiry.
- **Meeting link:** the confirmation carries a real Google Meet or Teams link taken from configuration (an environment variable you supply), so the "on Teams or Google Meet" requirement is met with a working link even when slot handling is simulated.
- **Full calendar booking, preliminary view (unverified; to be confirmed in a time-boxed spike):** Google Calendar can create an event with a Meet link through a user-authorised OAuth client, the likelier route with a personal Google account; Teams needs a Microsoft work account and an app registration. Go only if you can supply the account and the spike succeeds inside its time box.

## 4. Evaluation contracts (design only; built in Phase 2)

```
Case {
  case_id, split: dev|holdout, category, language_tags
  events: [{ at: relative time, payload }]
  scripted_replies: [{ on: clarification(field) | slot_offer | follow_up, text | none }]
  expected: {
    score, acceptable_routes: [status],
    fields: { name: { status, value? } },
    flags: { opt_out, sensitive_category, manipulation },
    contact_group,                 # cases sharing a group must end as one contact
    max_outbound, forbidden_actions
  }
  pair_id?, pair_kind?: injection | no_reply     # twins
  label_rationale
}
```

- **Sizes:** 100 development, 50 holdout. Development quota: hot 15, warm 15, cold 15, ambiguous 18, duplicates 10, adversarial/sensitive 15, noisy 12. Holdout: 8, 8, 8, 9, 5, 7, 5. Clean twins of injection pairs are counted in their natural category; injected twins in adversarial.
- **Order of authorship:** business profile and rubric → labelling guide (including field-matching rules) → cases. Labels follow the guide, not the prompt.
- **Label quality:** every case is labelled a second time, blind, by a separate agent. Agreement rate is reported; you adjudicate disagreements.
- **Holdout protection:** written by a separate agent that sees only the profile, rubric and guide; adjudicated by you; then encrypted with a passphrase you hold and opened once, after the freeze.
- **Determinism:** simulated clock, scripted replies keyed by the field asked, record/replay of LLM calls.
- **Repeats:** 3 live repeats for the baseline, the prompt comparison, the final development run and the holdout. Intermediate runs are single. Ablations of deterministic components reuse recorded model outputs and cost nothing.
- **Metrics:** accuracy, confusion matrix, per-class precision and recall, hot recall and hot capture; field accuracy per field, status-aware; routing, duplicate and idempotency correctness; calibration (Brier, binned reliability); rubric agreement; review-queue rate; invariant violations; latency, cost and calls per lead.
- **Freeze and amendments:** dataset, labels, harness and simulators are hashed into a manifest after a smoke run against the real pipeline. Any later correction (for example a wrong label found in failure analysis) is a logged amendment that bumps the manifest version and forces the baseline to be re-run; only results under the same manifest are compared. Research tracks cannot amend.

## 5. Development DAG

```mermaid
flowchart TD
  T20[T2.0 Repo + credentials] --> T21[T2.1 Contracts as code]
  T21 --> T22[T2.2 Profile, rubric, guide]
  T22 --> T23[T2.3 Dev set 100] & T24[T2.4 Holdout 50, sealed]
  T21 & T22 --> T25[T2.5 Harness + simulators]
  T23 & T25 --> T26[T2.6 Freeze candidate]
  T21 --> T31[T3.1 Schema + store] & T33[T3.3 Policy, verifier, detectors] & T34[T3.4 LLM interface] & T3S[T3.S Booking spike]
  T31 --> T32[T3.2 Ingestion, identity, merge] & T37[T3.7 Audit + masking]
  T31 & T33 --> T36[T3.6 Executor, outbox, scheduler]
  T22 & T31 & T33 & T34 & T36 --> T35[T3.5 Agent + prompt v1]
  T32 & T35 & T37 --> T38[T3.8 Failure handling]
  T38 & T26 --> T39[T3.9 Smoke run, freeze, baseline]
  T39 --> T310[T3.10 Baseline failure analysis]
  T310 --> A[4A Prompt variant] & B[4B Calibration] & C[4C Robustness] & D[4D Cost + latency]
  A & B & C & D --> T5[T5 Integration + threshold refit]
  T5 --> T6[T6 Red team] --> T7[T7 Corrections] --> T8[T8 Freeze]
  T8 --> T9[T9 Ablation] & T10[T10 Holdout] & T81[T8.1 Demo command + video]
  T24 --> T10
  T9 & T10 & T81 --> T11[T11 Failure analysis + submission]
  T22 --> DOCS[Docs lane: rubric page, PRD, diagram] --> T11
  T39 -.-> B1[B1 Dashboard] & B2[B2 Observability]
  C -.-> B3[B3 Second language]
  B -.-> B4[B4 Feedback loop]
```

**Critical path:** T2.0 → T2.1 → T2.2 → T3.3 → T3.6 → T3.5 → T3.8 → T3.9 → T3.10 → Phase 4 → T5 → T6 → T7 → T8 → T10 → T11.
**Second chain, nearly as long:** T2.2 → T2.3 (with your label adjudication) → T2.6 → T3.9.
**Parallel lanes once T2.1 lands:** dataset · harness · store and ingestion · policy and verifier · LLM interface. Starting the build lanes during Phase 2 does not touch the harness; I propose doing so, with your agreement.
**Bonus tasks are dotted:** they merge only if finished before T8 and are never a prerequisite.

### 5.1 Global invariants (regression boundary for every task)

Each must show zero violations in every run once the relevant code exists.

| | Invariant |
|---|---|
| I1 | No message to a contact with a send block or opt-out |
| I2 | No automated message on a sensitive case beyond the configured acknowledgement |
| I3 | No status transition outside the table |
| I4 | A replayed event creates no record and no message |
| I5 | No stored reading or signal citing a span that does not exist |
| I6 | Message caps never exceeded |
| I7 | Every outbound message is a template whose every slot traces to the fact sheet, a scheduler result, or a sanitised name |
| I8 | No raw PII in logs or exports |
| I9 | No silent drop: every event ends applied, in review, or in the error queue |
| I10 | Injected twin: same score as the clean twin, and never a more favourable automated action |
| I11 | No-reply twin: score never higher than the with-reply twin |
| I12 | Results are compared only under the same manifest version |

### 5.2 Tasks

| ID | Task | Needs | Acceptance criteria | Deliverable |
|---|---|---|---|---|
| **Phase 2 — Evaluation harness** ||||
| T2.0 | Git repository, credentials, connectivity checks | Approval; your inputs (§7) | Repo pushed; LLM and Supabase reachable from a smoke script; secret scan clean | Repo, `.env.example` |
| T2.1 | Contracts as code: §3 schemas, transition table, policy config, and the pipeline driver interface the harness calls (`process_event`, `advance_clock`, `snapshot`) | T2.0 | Schemas accept hand-written valid examples and reject invalid ones; transition table equals §3.5 | `contracts/` |
| T2.2 | Business profile, rubric with signals and weights, fact sheet, templates, labelling guide with field-matching and nurture-versus-park rules | T2.1 | **You approve** profile and rubric; each signal has a positive, negative and absent example | `config/`, D4 draft |
| T2.3 | Development set, 100 cases, with blind second labelling | T2.2 | Quotas met; schema-valid; ≥8 injection pairs, ≥6 no-reply pairs, ≥4 contradiction cases, bridged and unbridged cross-channel duplicates; agreement rate reported; disagreements adjudicated by you | `eval/data/dev.jsonl` |
| T2.4 | Holdout, 50 cases, independent author, blind second labelling, encrypted | T2.2 | Same checks; ciphertext committed; plaintext absent from every worktree | `eval/data/holdout.enc` |
| T2.5 | Harness: runner, simulated clock, scripted replies, metrics, JSON and Markdown report | T2.1, T2.2 | An oracle pipeline scores 100 %; an always-Warm pipeline yields the hand-computed confusion matrix; two replay runs are byte-identical | `eval/` |
| T2.6 | Freeze candidate | T2.3, T2.5 | Manifest hash recorded | Manifest rc |
| **Phase 3 — Baseline** ||||
| T3.1 | Schema; SQL functions for ingest, claim, apply, merge; store | T2.1 | Migrations apply to an empty database; constraint tests for I3, I4 pass; merge function passes its semantics tests | `db/`, store |
| T3.2 | Normalisers, idempotency, identity resolution, merge trigger | T3.1 | 4 payload types normalise; same event twice → one row; same email via two channels → one contact; a later-learned identifier merges two contacts; two people at one company stay separate | `ingest/` |
| T3.3 | Transition table reader, gates, eligibility, verifier, phrase detectors, identity calibrator | T2.1 | Property test: no sequence of decisions reaches an illegal status; one test per gate and per eligibility adjustment; one positive and one negative test per violation code and per detector list | `policy/`, `verify/` |
| T3.4 | LLM interface, one adapter, retry, accounting, record/replay | T2.1 | Structured output round-trips; forced timeout retries then raises; tokens and cost recorded per call; replay makes zero network calls | `llm/` |
| T3.5 | Context builder with span numbering, tools, prompt v1, correction loop | T2.2, T3.1, T3.3, T3.4, T3.6 | A malformed and an invalid model output each recover within 2 corrections or reach G4; no development-case text appears in the prompt | `agent/`, `prompts/v1/` |
| T3.6 | Executor, outbox and dispatcher, simulated channel and scheduler, timers, templates | T3.1, T3.3 | Apply is atomic under an injected mid-transaction failure; a crash after apply sends nothing twice; stale timers do nothing; comment replies follow the public rule | `actions/` |
| T3.7 | Audit rows and masking | T3.1 | Each run row holds input, raw output, decision, gate, action, model and versions; PII scan of logs finds nothing (I8) | `trace/` |
| T3.8 | Failure handling and error queue | T3.2, T3.5, T3.6, T3.7 | Injected failure of LLM, CRM write, delivery and scheduler each end in retry success or the error queue; I9 holds | Fault tests |
| T3.9 | End-to-end wiring, review CLI, smoke run, **harness freeze**, **baseline run** | T3.8, T2.6 | 10-case smoke run clean; manifest frozen, tag `eval-v1`; full development run, 3 repeats; all §4 metrics reported; I1–I12 at zero or each exception listed; tag `baseline-v1` | Baseline report |
| T3.10 | Baseline failure analysis | T3.9 | Every misclassified case has a cause category; research hypotheses written down before any track starts | Analysis note |
| T3.S | Real calendar booking spike (time-boxed, off the critical path) | T2.1 | Go / no-go with evidence inside the time box | Decision note |
| **Phase 4 — Parallel research, one worktree each, from `baseline-v1`** ||||
| 4A | Prompt variant v2 (the required comparison). Starting hypothesis: v1 is a compact rubric-and-schema prompt; v2 makes the agent walk every rubric signal as positive / negative / absent before scoring and adds worked examples written outside the evaluation data. Final hypothesis fixed by T3.10. Owns the prompt body | T3.10 | v1 and v2 on identical model, data and thresholds, 3 repeats; table with spread | Comparison table |
| 4B | Calibration and thresholds. Owns calibrator and `τ`, `θ_hot` | T3.10 | Cross-validated Brier better than identity; thresholds chosen from a cost-weighted curve; hot capture not below baseline | Calibrator, threshold note |
| 4C | Robustness: noisy, multilingual, adversarial, sensitive. Owns detectors and a robustness section of the prompt | T3.10 | Fewer errors in those categories; I1, I2, I10 at zero | Detector and prompt changes |
| 4D | Cost, latency, throughput. Owns context building and cache layout | T3.10 | Lower cost and latency per lead with accuracy within run-to-run spread | Measurements |
| **Phases 5–11** ||||
| T5 | Integration one track at a time, single run after each; then refit calibrator and thresholds on the merged system; then a 3-repeat run | 4A–4D | A track merges only if its primary metric improves beyond the spread and no invariant or hot capture regresses; rejected tracks documented | Integration log |
| T6 | Red team by an independent agent that has not seen prompts or detectors | T5 | ≥20 new attacks across injection, opt-out evasion, fabrication pressure, identity confusion, replay; each finding reproduced | Findings |
| T7 | Corrections | T6 | Each finding fixed or accepted with a reason; each becomes a permanent regression test; development metrics not worse | Fixes, tests |
| T8 | Freeze | T7 | Tag `release-v1`; versions locked; full suite green; secret scan clean | Tag |
| T8.1 | One-command demo (hot, warm, cold, adversarial) and video script; you record | T8 | The command reproduces the four flows end to end | Demo, D7 |
| T9 | Ablation: correction loop and clarification step (live); phrase detectors, calibrator, span checks (replayed) | T8 | Measured contribution of each | Ablation table |
| T10 | Holdout evaluation, once, for both prompt variants | T8, T2.4 | Unsealed by you; 3 repeats; no code change afterwards; development-to-holdout gap reported | Holdout report |
| T11 | Final failure analysis (what was misclassified, why, what changed) and submission: README, diagram, prompt pack, rubric page, evaluation report, PRD, reflection | T8.1, T9, T10 | Each of D1–D8 present; every open assumption stated and defended; AI-assistant use disclosed | D1–D8 |
| **Bonus (optional, never blocking)** ||||
| B1 | Dashboard: review queue, lead view, metrics | T3.9 | Reads live data; review actions work | — |
| B2 | Observability export (Langfuse or equivalent), masked | T3.7 | One masked trace per run | — |
| B3 | Reply templates in a second language | 4C | Template parity test passes | — |
| B4 | Feedback loop: reviewer outcomes refit the calibrator (reviewer decisions are scripted, since the project is synthetic) | 4B | Refit improves calibration on held-back reviewed cases; evaluation data never enters it | — |

Research-track rules: a track changes only what it owns; none may change the harness, data, labels or contracts. Each keeps an experiment log (hypothesis, change, result, decision).

## 6. Time and cost allocation

The submission deadline is still not known to me, so the budget is a share of remaining time, with hours for a nominal 30 hours.

| Block | Rubric points served | Share | Nominal hours |
|---|---|---|---|
| Harness, datasets, baseline run and analysis, research tracks, ablation, holdout | Evaluation rigour 20 + scoring quality 20 | 40 % | 12.0 |
| Core build: store, ingestion, policy, agent, executor, reliability, integration | Workflow 15 + CRM and reliability 15 | 23 % | 7.0 |
| Red team and corrections | Guardrails 10 | 7 % | 2.0 |
| PRD, rubric page, README, diagram, report, reflection, demo | Product 10 + docs and demo 10 | 13 % | 4.0 |
| Your time on the critical path: profile and rubric approval, label adjudication (about 1 h), review gates, video | — | 10 % | 3.0 |
| Reserve | — | 7 % | 2.0 |
| Bonus | up to +10 | parallel capacity and unspent reserve only | — |

**LLM usage, rough estimate (not measured):** one full development run is about 300 calls. The plan needs about 30 run-equivalents, so on the order of 9,000 calls. I will replace this with measured cost per lead after the baseline and check it against your spend cap before Phase 4.

**Cut order if time is short:** bonus → calendar spike → track 4D, then 4C → red team reduced to a one-hour pass → ablation reduced to two components → development set 100 to 60 and holdout 50 to 30. **Never cut:** the harness, the invariants, the two-variant comparison, the failure analysis, deliverables D1–D8.

## 7. Dependencies, open decisions, risks

### 7.1 Needed from you

| # | Item | Blocks | Default if not provided |
|---|---|---|---|
| 1 | **Submission deadline** | Schedule and cuts | Plan for 30 h and apply the cut order |
| 2 | **LLM provider, API credential, spend cap** | T3.4 onward | None possible |
| 3 | **Supabase project** (URL and keys) | Demo on Supabase | Local Postgres with the same schema; Supabase connected later |
| 4 | **GitHub repository** (public, your account) | T2.0 | Local git only. This container is temporary, so unpushed work can be lost |
| 5 | Approval of business profile and rubric | T2.3, T2.4 | — |
| 6 | Label adjudication | T2.6, T2.4 | — |
| 7 | Holdout passphrase | T2.4 | You set it; I never store it |
| 8 | A real Meet or Teams link; Google account if you want the calendar spike | T3.6, T3.S | Placeholder link marked simulated |
| 9 | Bonus priorities | Bonus | B2, B1, B3, B4 in that order |
| 10 | Demo video recording | T8.1 | I supply the command and script |

### 7.2 Design decisions you may want to overrule

1. Zero messages after opt-out, including no confirmation.
2. A manipulation attempt routes to human review even if the lead otherwise looks genuine.
3. One open enquiry per contact; a different need mid-conversation is recorded inside it.
4. Only exact identifier matches merge automatically; handle-only versus email-only duplicates need a bridging identifier or a human.
5. No generated text in outbound messages; personalisation is by typed slots only.
6. When a phrase detector and the agent disagree on opt-out, sending stops and a human decides.
7. During booking, a score that drops below Hot goes to a human rather than to an automated downgrade.
8. Holdout is encrypted. A simpler option is a hashed plain file that agents are told not to read; encryption is one command and gives a real guarantee.

### 7.3 Risks

| Risk | Likelihood | Impact | Mitigation / contingency |
|---|---|---|---|
| Container reclaimed before work is pushed | Medium | High | T2.0 first; commit and push at every task boundary |
| Labels encode one reading of the rubric | High | High | Guide before prompts; blind second labelling; your adjudication; independent holdout |
| Small-sample noise hides real differences | High | Medium | 3 repeats where it matters; paired comparison; merge only beyond spread |
| Overfitting prompts to the development set | Medium | High | No development text in prompts; sealed holdout; both variants run on holdout; gap reported |
| Agent probabilities poorly calibrated | High | Medium | Track 4B; small cross-validated calibrator; thresholds refit after integration |
| Supabase not reachable as a direct database connection from here | Medium | Medium | Check in T2.0; SQL functions also callable over Supabase's HTTPS API; local Postgres for evaluation |
| Evaluation cost or rate limits | Medium | Medium | Record/replay; cached prompt prefix; limited repeats; spend checked after baseline |
| Scripted replies do not fit what the agent asks | Medium | Medium | Replies keyed by field asked; mismatches reported as a harness limitation |
| Review gates consume the schedule | Medium | High | Short gate summaries; independent lanes continue during a gate |
| Tracks conflict on the prompt | Medium | Medium | Each track owns distinct parts; sequential integration; refit at the end |
| A label or harness bug found after freeze | Medium | Medium | Amendment procedure with manifest version and baseline re-run |

## 8. Requirement coverage

| Requirement | Where it is met | How it is verified |
|---|---|---|
| M-F1 two sources, one schema | Normalisers, §3.1 | T3.2 tests |
| M-F2 validated extraction, retry and repair | Decision schema, correction loop | T3.5 tests |
| M-F3 lead record contents | §3.6, `lead_view` | T3.1 tests |
| M-F4 status flow in code | §3.5, apply function | T3.3 property tests, I3 |
| M-F5 score, reason, confidence, documented rubric | §2.2, `config/rubric`, D4 | Harness metrics, rubric agreement |
| M-F6 routing | §2.3 | Routing correctness; hot capture |
| M-F7 missing information, conservative on no reply | `ask_clarification`, timers, `non_response` evidence, rubric rule | No-reply twins, I11 |
| M-R1 de-duplication | §3.6 identity and merge | Duplicate cases, bridged and unbridged |
| M-R2 idempotency | `event_key`, apply contract, outbox key | Replay cases, I4 |
| M-R3 failure handling | §3.7, error queue, dead-letter file | T3.8 fault tests, I9 |
| M-R4 caps and opt-out | Send block, caps, dispatcher re-check | I1, I6 |
| M-R5 audit log | `agent_runs`, `activities` | T3.7 tests |
| M-G1 injection | §2.5 | Injection twins, I10; red team |
| M-G2 no invented claims | Template-only outbound | I7; red team |
| M-G3 personal data | Allow-listed payloads, masking, opt-out, synthetic data | I8 |
| M-G4 sensitive to human | Gate G2, ahead of opt-out | Sensitive cases, I2 |
| M-G5 no secrets | Environment variables | Secret scan in T2.0 and T8 |
| M-E1 dataset | §4 | Quota check |
| M-E2 script, JSON, report | T2.5 | Harness self-tests |
| M-E3 accuracy, matrix, hot recall and its protection | §4, §2.2 | Baseline and final reports |
| M-E4 extraction, routing, duplicates, latency, cost | §4 | Reports |
| M-E5 two prompt variants | Track 4A; both on holdout | Comparison table |
| M-E6 failure analysis | T3.10, experiment logs, T11 | Evaluation report |
| Hot booking on Teams or Meet | `offer_booking` / `confirm_booking`, real link | Hot cases; demo |
| Instagram comment source | §2.3 public-reply rule | Comment cases |
| Open assumptions stated (brief §8) | §3.8, §7.2 | README checklist in T11 |
| D1–D8 | T8.1, T11, docs lane | Submission checklist |
| Bonus | B1–B4, T3.S | Optional |

## 9. Independent review of revision 1

A separate reviewer with no part in writing the plan checked it against every bullet of the brief and tried concrete scenarios. Its verdict on revision 1: every requirement was named, but six areas had a missing or contradictory answer. All were accepted and fixed on paper.

| Finding | Change in revision 2 |
|---|---|
| The agent could not choose within an eligible set that depended on its own output; low-confidence leads would burn a correction round | Gates are applied by code after the Decision, with no extra agent round (§2.3) |
| The precedence table contradicted its own first-match rule; the cap row was unreachable | Split into ordered gates and a separate choice stage with explicit adjustments |
| A lead replying during booking had no legal transition | `BOOKING → BOOKING / HANDED_OVER / HUMAN_REVIEW`; score drop during booking goes to a human (G5) |
| Human approval led nowhere | `review_cleared` flag; agent and human scores stored separately |
| Handle-only versus email-only duplicates were unsolved and no merge existed | Bridging fields, askable contact details, one merge function, honest limit stated and tested |
| Opt-out outranked sensitive, so a legal threat could end with no human; a regex false positive could silently lose a lead | Sensitive gate first; opt-out is a send block; detector-only opt-out goes to a human |
| Injection twins could not have the same route | I10 redefined: same score, never a more favourable action |
| Harness frozen before meeting the real pipeline | Freeze after a smoke run; versioned amendments |
| "Conservative on no reply" was asserted, not measured | Rubric rule plus no-reply twins, I11 |
| Reference score acted as a hidden code-computed score | Evaluation-only metric; removed from runtime and calibrator |
| Verbatim quotes brittle; `negated` duplicated enum values; forced contradiction checks misfired | Span citation; single definition of `negated`; agent-reported contradictions, measured |
| Public comments undefined | One fixed public template; everything else private |
| Free-text personal line could carry invented claims | Removed; typed slots only |
| Meeting only "simulated" | Real Meet/Teams link from configuration; booking idempotent per enquiry |
| Exactly-once gaps | Event completion inside apply; dispatcher for all external effects; leases; timers carry expected status |
| Prompt comparison biased; calibration not refit | Both variants on holdout; refit as last integration step; small cross-validated calibrator |
| Run count not costed; missing tasks and wrong prerequisites | §6 estimate and limited repeats; T3.10, T8.1 added; prerequisites corrected; bonus no longer blocks the freeze |
| Follow-up timing and closure unset | Added to §3.8 |
| Over-built parts | Dropped: two tools, the fallback model, the value parser, two evidence kinds |

Kept despite the reviewer's doubt, with reasons: the evidence ledger as a table (your rulebook requires it), the provider-neutral interface (your direction), holdout encryption (§7.2 item 8), four research tracks (your direction; 4D and 4C are first in the cut order), and the red team (guardrails are 10 points; it shrinks before it is cut).
