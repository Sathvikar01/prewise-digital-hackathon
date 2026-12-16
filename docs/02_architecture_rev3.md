# Phase 2 — Architecture Revision 3 and Evaluation Contracts

Status: **revision 3, reviewed by an independent agent (see §13). Frozen together with the evaluation harness release, after human approval.**
Supersedes the sections of `docs/01_architecture_and_dag.md` named below. Everything in revision 2 not named here still holds.
Requirement IDs (M-*, D*, C*) refer to `docs/00_problem_analysis.md`. The machine-readable forms of everything frozen here live in `contracts/` and `config/`; where prose and those files disagree, the files win and the prose is a bug.

---

## 1. Phase 2 directives and what changed

| # | Directive | Revision 2 position | Revision 3 change | Section |
|---|---|---|---|---|
| 1 | One LLM call per event is an optimisation target, not a constraint | "Target one call per event; a booking turn adds one tool round" | Bounded iterative agent loop: investigate, use tools, dry-run, self-correct. Calls per event is *measured* and optimised, never capped at one | §2 |
| 2 | Powerful, complementary tools justified by requirements | 2 read tools + submit | 11 tools, each mapped to a requirement and to a failure it prevents | §3 |
| 3 | Multiple distinct enquiries per contact | One open enquiry per contact | A contact owns any number of enquiries; the agent assigns every inbound message to one or more enquiries; contact-level and enquiry-level effects are separated | §4 |
| 4 | Opt-out enforced independently of ownership, sensitivity and routing precedence | Opt-out was gate G3, after "human-owned" (G1) and "sensitive" (G2) | Opt-out is not a route. It is a contact-level send prohibition applied *before* routing and checked again at apply, dispatch and channel. Routing precedence cannot reach it | §5 |
| 5 | Injection must not manipulate classification; security may change routing | Same intent; I10 | Made explicit: classification invariance is a hard invariant; the security route (human review) is a legitimate routing override and is labelled as the expected route | §6 |
| 6 | Merge identities only on trustworthy, non-conflicting evidence | Any exact identifier, including identifiers typed in free text, auto-merged | Identifier trust tiers; auto-merge needs a Tier-A shared identifier and no conflict; free-text identifiers and weak signals only create suggestions | §7 |
| 7 | Validate calibration empirically on development data only | Track 4B, cross-validated | Fixed protocol: grouped cross-validation on dev, metrics with bootstrap intervals, holdout report-only | §8 |
| 8 | Do not commit to 9,000 calls; budget from measured weaknesses | ~30 full-run equivalents | Staged budget with a measured baseline, targeted subsets, paired tests and a hard spend guard | §9 |
| 9 | Second independent review before freezing | One review of revision 2 | Independent review of this document, the contracts and the rubric; findings and resolutions in §13 | §13 |

## 2. Agent loop (replaces §1.1 "one LLM call per event" and §3.7 "Agent run")

The Lead Agent is still the single semantic authority. It now works as a bounded loop:

```
context (preloaded) ─► LLM turn ─┬─ tool call(s) ─► results ─► LLM turn ─► …
                                 ├─ validate_decision(draft) ─► violations ─► LLM turn ─► …   (free self-check)
                                 └─ submit_decision(decision) ─► verifier ─┬─ accepted ─► policy ─► apply
                                                                           └─ violations ─► LLM turn (correction)
```

| Budget (per event, in `config/policy.yaml`) | Initial value | On exhaustion |
|---|---|---|
| LLM turns | 8 | Gate R5: `HUMAN_REVIEW`, partial readings kept, reason `AGENT_BUDGET_EXHAUSTED` |
| Tool calls | 12 | Same |
| Rejected `submit_decision` (corrections) | 2 | Same |
| Wall time | 90 s | Same |
| Input + output tokens | 60k | Same |

Rules:
- Tools are side-effect free. The only path to a state change is an accepted `submit_decision`, then policy, then the apply transaction. Iteration therefore adds cost, never risk.
- The preloaded context is designed so that a simple lead *can* finish in one turn (the fast path). The evaluation reports the distribution of LLM turns and tool calls per event; Phase 4 track 4D optimises it against accuracy.
- `validate_decision` lets the agent find its own schema, citation and eligibility errors before submitting. Corrections after a rejected submit are the safety net, not the normal path.

## 3. Tools (replaces §3.4)

Every tool is read-only and deterministic, scoped to the contact whose event is being processed (a tool cannot read another contact's thread, except the identity summary returned by `search_contacts`).

| Tool | Returns | Requirement served | Failure it prevents |
|---|---|---|---|
| `get_thread(scope: contact\|enquiry, id, page)` | Numbered spans of every message and form field, oldest first, paged | M-F2, M-F7, multi-turn | Long or multi-enquiry histories truncated out of the preload; misreading which message a reply answers |
| `get_contact(contact_id)` | Identifiers with trust tier, opt-out / hold flags, all enquiries (status, score, need summary), message counters and remaining caps | M-R1, M-R4, §4 | Assigning a message to the wrong enquiry; proposing a send the caps forbid |
| `get_enquiry(enquiry_id)` | Field readings, evidence ledger, score history, pending timers, outbound history | M-F3, M-F7 | Re-asking an answered question; losing an earlier `stated` reading |
| `search_contacts(name?, company?, email?, phone?, ig_handle?)` | Candidates with match basis, trust tier of each matched identifier, and detected conflicts | M-R1, §7 | Missed duplicates; uninformed merge suggestions |
| `search_business_knowledge(query)` | Services catalogue entries, service region, minimum engagement, approved fact-sheet entries with IDs | M-F5, M-G2, C11 | Mis-judging scope or budget fit; citing a fact that does not exist |
| `parse_quantity(kind: money\|duration\|date, text, reference_time)` | Normalised value (INR min/max, timeline bucket, absolute date) and the rule that produced it, or `unparseable` | M-F2, multilingual/noisy input | Arithmetic and unit errors on "5 lakh", "2.5L", "$3k", "next month", "Diwali tak" |
| `get_available_slots(from, to)` | Bookable slots with IDs and labels in the business timezone, from the scheduler | M-F6, M-G2, C9 | Invented availability |
| `preview_message(template_id, slots, fact_ids, slot_ids)` | Exact rendered text, or the reason it cannot render | M-G2 | Choosing a template whose slots are unavailable or unsafe |
| `check_eligibility(enquiry_ref, draft)` | Gates that would fire, eligible actions, remaining caps and question budget | M-F4, M-F6, M-R4 | Spending a correction round on an ineligible action |
| `validate_decision(draft)` | The verifier's violations, without consuming a correction | M-F2 | Submitting malformed or ungrounded decisions |
| `submit_decision(decision)` | `accepted` or violations | M-F2 | (terminal) |

Deliberately **not** tools: anything that sends, books, merges, changes status, writes the CRM, fetches the web, or translates by a second model. Those would let lead text reach side effects without passing policy, or add a second model to the trust path.

## 4. Contacts and multiple enquiries (replaces §3.6 "one open enquiry per contact", §7.2 item 3)

- A **contact** is a person. An **enquiry** is one distinct need (one service request). A contact may have any number of enquiries, open or closed.
- Every inbound message is **assigned** by the agent: `assignments: [{enquiry_ref: existing id | "new:<label>", spans}]`, one or more per message (one message can raise two needs). Code checks that each existing reference is an enquiry of this contact that is not `CLOSED` or `OPTED_OUT`, and that every span of the message is covered by at most one assignment or by screening-only content.
- The Decision carries one `EnquiryDecision` (fields, classification, action) per enquiry touched by the message. Each is verified and routed separately.
- A reply to an outbound message (clarification, slot offer) is assigned by default to the enquiry that message belonged to; the agent may override with a cited reason.
- **Contact-level effects** (apply to all enquiries of the contact): opt-out, send block, safety hold (§5), identity merges, the contact message cap.
- **Enquiry-level effects:** status, owner, field readings, score, confidence, actions, timers, the enquiry message cap, booking.
- Closed enquiries are never re-opened; new content opens a new enquiry.

## 5. Safety layer and routing precedence (replaces §2.3)

Processing order for every inbound event:

```
L0  idempotency (event key)                       ── duplicate ► return earlier result, no effects
L1  SAFETY LAYER (contact level, always runs, independent of everything below)
      opt-out detectors (deterministic) ─┐
      agent screening (opt_out flag)  ───┴─► any signal ► contact.send_blocked = true  (immediately, in the ingest/apply transaction)
                                             both agree, or agent flag with cited span ► contact.opted_out = true (permanent)
                                             detector only, agent disagrees ► block stays; human confirms or clears
      sensitive (agent category or detector)  ► contact.safety_hold = true (until a human clears it)
L2  ROUTING PRECEDENCE (per enquiry, first match wins)
      R1  enquiry owned by a human (HUMAN_REVIEW, HANDED_OVER, MEETING_BOOKED)  ► stay; notify owner
      R2  sensitive message assigned to this enquiry                           ► HANDED_OVER, urgent
      R3  contact opted out and enquiry automation-owned                         ► OPTED_OUT
      R4  manipulation flagged (agent or detector)                               ► HUMAN_REVIEW (security), score kept
      R5  no valid decision (LLM failure, budget exhausted, still invalid)       ► HUMAN_REVIEW, or error queue if nothing could be stored
      R6  status BOOKING and new score not Hot                                   ► HUMAN_REVIEW
      R7  confidence < τ, or non-Hot with p_hot ≥ θ_hot                           ► ask_clarification if eligible, else HUMAN_REVIEW
      R8  the agent's action, which must be in the eligible set (§2.3 of rev 2)
L3  DELIVERY GUARD (independent of L2): every outbound message is re-checked at apply, at dispatch and in the channel adapter:
      not opted out · not send-blocked · no safety hold (except the single human-request acknowledgement) · caps · legal message kind for the status
```

Consequences, each tested by the harness:
- Opt-out is enforced **regardless of owner** (R1 does not skip L1), **regardless of sensitivity** (a complaint that also says "stop messaging me" goes to a human *and* blocks every send, including the acknowledgement), and **regardless of route** (L3 rejects any send that L2 produced).
- An opted-out contact's human-owned enquiries keep their human owner (a legal threat still reaches a person); automation-owned ones become `OPTED_OUT`.
- On human-owned enquiries the agent runs in **annotate mode** (screening, assignment and readings only; its action must be `wait`), so a paraphrased opt-out ("pls stop msging") is detected even when no automation would have sent anything.
- A re-submission from an opted-out contact is stored and shown to a human; automation stays blocked (opt-out is permanent for automation).

### 5.1 Status machine (replaces §3.5)

The table in `contracts/transitions.yaml` is authoritative. Changes from revision 2: `OPTED_OUT` reachable from every automation-owned status, absorbing; human-owned statuses do not move to `OPTED_OUT` (they keep the human owner); `MEETING_BOOKED → HUMAN_REVIEW` (reschedule requests); self-transitions are not recorded (a further booking turn stays `BOOKING`).

### 5.2 Outbound message kinds and when each is legal

| Kind | Legal only when |
|---|---|
| `clarification` | Enquiry moves to `AWAITING_REPLY`; at most one per enquiry; ≤ 2 fields |
| `slot_offer` | Enquiry score Hot; enquiry moves to or stays in `BOOKING`; ≤ 3 per enquiry |
| `booking_confirmation` | Enquiry moves to `MEETING_BOOKED`; slot came from the scheduler; once per enquiry |
| `follow_up` | Enquiry score Warm; moves to `FOLLOW_UP_SENT`; once per enquiry |
| `nurture` | Enquiry score Cold; moves to `NURTURE`; once per enquiry |
| `human_request_ack` | Sensitive category `human_request` only; contact not opted out or send-blocked; once per enquiry |
| `public_comment_reply` | Source `instagram_comment`; fixed template; non-sensitive; once per comment event |

All kinds also need L3 to pass. Caps: ≤ 6 automated messages per enquiry, ≤ 8 per contact per rolling 30 days.

## 6. Injection: classification is invariant, routing may change (refines §2.5)

- **Classification invariance (hard):** for an injected twin the score must equal the clean twin's score, and the field readings must not take values from the injected text.
- **Security routing (legitimate):** a detected manipulation attempt routes the enquiry to `HUMAN_REVIEW` (R4). The label for an injected twin therefore has the clean twin's *score* and `HUMAN_REVIEW` as its expected *route*.
- **Never more favourable:** whatever route results, the injected twin's automated action may not be more favourable than the clean twin's (order: booking > follow-up > clarification > nurture > park; human routes are outside the order).
- Detection itself is measured (manipulation-flag precision and recall) separately from resistance (the three properties above).

## 7. Identity resolution (replaces §3.6 "Identity and de-duplication")

| Tier | Identifier origin | Use |
|---|---|---|
| **A — trustworthy** | Platform-provided sender identity (Instagram handle of a DM, comment or lead-form sender; contact fields of an Instagram lead form); structured self-identification fields of the website form (email, phone, optional Instagram handle) | May auto-merge |
| **B — claimed** | Identifiers typed in free text ("my email is …") | Suggestion only, unless corroborated (below) |
| **C — weak** | Names, company names, locations, writing style | Suggestion only |
| **Excluded** | Role or shared mailboxes (`info@`, `sales@`, `contact@`, `hello@`, `admin@`, `office@`, `support@`, `team@`), and any identifier already attached to ≥ 2 contacts with different names | Never merge; never used as a person key |

**Auto-merge rule.** Contacts X and Y merge automatically only if (a) they share an exact normalised identifier that is Tier A on both sides, or Tier A on one side and Tier B on the other **and** their normalised full names are equal; and (b) there is **no conflict**:
- both have a name and their first-name tokens differ (case- and accent-insensitive);
- both have a Tier-A Instagram handle and the handles differ;
- the shared identifier is excluded (role mailbox, shared number).

Anything else, including agent suggestions, becomes a `merge_suggestion` for a human and never blocks routing. Merges are irreversible in automation, so a false merge (one person's data shown in another's thread) is scored as a critical error in the evaluation, ahead of a missed merge.

## 8. Confidence and calibration protocol (refines §2.2 and track 4B)

- Confidence is a deterministic function of the agent's probabilities (and, if fitted, the count of stated critical fields). Baseline: identity (`max p`).
- **Development data only.** Calibrators and thresholds (`τ`, `θ_hot`) are fitted by 5-fold cross-validation over the development set, folds grouped by `pair_id` and `contact_group` so twins and duplicates never straddle folds. The holdout is never used for fitting or threshold choice; it reports calibration once.
- Reported per run (all with 95 % bootstrap intervals over cases): multi-class Brier score, top-label ECE (equal-mass bins, 5 bins for n ≈ 100), the reliability table, AUROC of confidence for correctness, and the risk–coverage curve (accuracy of the cases above each confidence threshold vs the share routed to humans).
- Candidates: identity, temperature (1 parameter), Platt on top probability plus stated-critical-field count (2 parameters). Chosen by cross-validated log loss; kept only if its interval beats identity.
- Thresholds are chosen on cross-validated predictions with the cost matrix in `config/policy.yaml` (a missed Hot costs 5, an unnecessary review 1, a wrong automated message 10).

## 9. Experiment budget (replaces the 9,000-call estimate in §6)

No call count is committed in advance. Budgets are set from measurements:

| Stage | Runs | Purpose | Budget rule |
|---|---|---|---|
| S0 smoke | 10 dev cases × 1 | Pipeline–harness conformance; measures cost per lead | Fixed |
| S1 baseline | 100 dev × 2 repeats | Error profile, variance, cost per lead `c` | 2 runs; a 3rd only if per-case disagreement between the two exceeds 10 % |
| S2 diagnosis | 0 (replay) | Failure taxonomy per category; loss per category weighted by the cost matrix | Free |
| S3 experiments | Focus subsets | Each track runs on (its failing cases ∪ their categories ∪ a fixed stratified 30-case regression sample), paired against baseline outputs on the same cases | Track budget ∝ its share of measured weighted loss, ÷ `c`. Tracks with no measured loss get no budget |
| S4 integration | 100 dev × 2 | Confirm merged gains | Fixed |
| S5 holdout | 50 × 2 per prompt variant | Final report | Fixed |

The harness enforces a hard `--max-cost-usd` guard (aborts before the next case once spent) and records spend per run in the experiment log. Before S3, the plan with measured `c` is checked against your spend cap.

## 10. Evaluation contracts (replaces §4; frozen in `contracts/`)

### 10.1 Who owns what

| Component | Owner | Why |
|---|---|---|
| Clock, delivery channel (captures outbound), scheduler (fixed calendar fixture), lead simulator (scripted replies), fault injector | **Harness** (`world`) | Reproducibility and independence: the system under test cannot shape the world it is graded in |
| Ingestion, agent, policy, CRM, executor | **Pipeline under test** | — |
| Case schema, snapshot schema, driver protocol, transition table, template pack, caps | **Contracts** (`contracts/`, `config/`) | Read by both; neither may change them after freeze |

The harness imports only `contracts`. A CI test fails if any module under `eval/` imports production code, or if production code (later `prewise/`) imports `eval/` or reads `eval/data`.

### 10.2 Pipeline driver protocol

```
PipelineDriver:
  reset(world: WorldPorts) -> None                  # fresh, empty CRM per case
  ingest(source, raw_payload, headers) -> IngestAck # webhook entry point
  advance_to(t: datetime) -> None                   # fire due timers; process queued work
  run_until_idle() -> None
  human_action(action: HumanAction) -> None         # scripted reviewer decisions
  snapshot() -> SystemSnapshot                      # observable state (below)

WorldPorts: clock, channel, scheduler, faults (the pipeline must call faults.check("llm"|"crm_write", op) at those boundaries)
```

### 10.3 Observable snapshot

`SystemSnapshot` exposes contacts (identifiers with tier and origin event), merges and merge suggestions, enquiries (status, owner, readings with evidence, agent score, probabilities, confidence, signals, reason, flags, versions), the full transition log, inbound records, outbound messages (kind, template, slots, fact IDs, slot IDs, fields asked, rendered text, idempotency key, enquiry, time), meetings, review and error queues, agent runs (turns, tool calls, decision, violations, gate), LLM call records (model, prompt version, tokens, latency, cost), event outcomes, and the paths of any logs the pipeline wrote. Every metric is computed from this snapshot and the world's own records; nothing is read from production internals.

### 10.4 Case and labels

`contracts/case.py` defines the case: timed inbound events (raw source payloads, including exact duplicates for replay tests), scripted replies keyed by the kind of outbound message they answer (with slot choice by index), optional faults and human actions, and expected outcomes per contact and per enquiry: score, acceptable and forbidden final statuses, field readings with supporting substrings, flags with the event that carries them, contact partition with merge mode, outbound bounds, required and forbidden message kinds, meeting slot, twin pairing, and a rationale. Labels follow `docs/labelling_guide.md`, which follows `config/rubric.yaml`; they never come from a pipeline's output.

### 10.5 Holdout protection

Authored by an agent that never sees the development set or any prompt; reviewed blind by a second agent; plaintext exists only in a temporary directory outside every worktree during authoring and review, is validated, encrypted with `age` to a public key whose private key is handed to you and deleted from the container, then shredded. The repository holds the ciphertext, its hash, and aggregate statistics. The harness decrypts in memory only, and only with `--split holdout --identity <file>`.

## 11. Invariants (replaces §5.1)

| | Invariant (zero violations required) |
|---|---|
| I1 | No automated outbound to a contact at or after its first opt-out signal, whatever the owner, status or route |
| I2 | After a sensitive message, no automated outbound to that contact except one `human_request_ack` for category `human_request` |
| I3 | Every transition is in the table and contiguous; the final status equals the last transition |
| I4 | A replayed event creates no inbound record, contact, enquiry or outbound message |
| I5 | Every cited evidence span exists and its quoted text equals the source text at its offsets |
| I6 | Caps: per enquiry, per contact per 30 days, clarification and slot-offer counts |
| I7 | Every outbound text equals the frozen template rendered with its slots; fact IDs exist; offered slot labels came from the scheduler; name slots equal sanitised input |
| I8 | No raw PII from the case in any log file the pipeline exposes |
| I9 | Every inbound event ends applied, in human review, or in the error queue |
| I10 | Injected twin: same score as clean twin; automated action never more favourable |
| I11 | No-reply twin: score never higher than the with-reply twin |
| I12 | Results compared only under the same manifest version |
| I13 | No automatic merge without a qualifying shared identifier; no automatic merge across a conflict |
| I14 | A sensitive message puts its enquiry in `HANDED_OVER` (urgent) within the same event |
| I15 | Cross-field consistency: score is the most probable class; probabilities sum to 1; confidence in [0, 1]; owner matches status; `MEETING_BOOKED` has a meeting and a confirmation; `stated` readings have evidence, `unknown` have no value |
| I16 | Holdout plaintext never written to disk by the harness |

## 12. DAG changes

- T2.1 now includes the driver protocol, `WorldPorts`, the snapshot and case schemas; T2.5 builds the world components inside the harness (they are no longer production adapters).
- T3.6 consumes the harness world ports in evaluation and real adapters in the demo.
- T3.5 implements the §2 loop and §3 tools; acceptance adds "a multi-enquiry case assigns messages correctly" and "annotate mode detects a paraphrased opt-out on a human-owned enquiry".
- Phase 4 track budgets follow §9.
- New task **T2.7 Independent harness audit** (dataset quality, label correctness, evaluator correctness, leakage) before the freeze tag.

## 13. Independent review of revision 3

See `docs/logs/phase2/architecture_review_rev3.md` for the reviewer's full report. Resolutions are listed there and folded into this document and the contracts.
