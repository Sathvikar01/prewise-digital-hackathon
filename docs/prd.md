# Mini PRD: Prewise Lead Agent

**Owner:** AI Workflows · **Status:** dev-evaluated, pre-pilot · **Business:** an Indian technology-services agency (websites, apps, e-commerce, automation) that gets enquiries from Instagram and its website.

## Problem
Today a person reads every DM, comment, lead form and website enquiry. They judge it by feel, copy it into a sheet and decide whom to chase. Replies take hours. Two people would score the same lead differently. Hot leads that arrive at night or during busy weeks go cold before anyone answers. Duplicates across Instagram and the website get chased twice.

## Users
| User | Job to be done | What they see |
|---|---|---|
| **Founder / sales lead** (primary) | Spend time only on leads likely to buy, and never miss a hot one | Booked meetings in the calendar; a short human queue with reasons; a dashboard of the pipeline |
| **Sales rep / account manager** | Take over a conversation with full context | Handover record: extracted fields with quotes, score, reason, confidence, the full thread and the action history |
| **Lead** (prospect) | Get a fast, relevant, honest reply and book a call easily | One templated message per step: slot offer, follow-up, clarification or nurture. Never pressure, never an invented price |
| **Ops / compliance** | Prove what the system did and why; honour opt-outs | Audit log (input, model output, decision, action, model and prompt version); opt-out suppression |

## What is automated and what goes to humans
| Automated end to end | Always handed to a human |
|---|---|
| Capture and normalisation of 4 sources; de-duplication across channels; idempotent webhooks | **Sensitive**: complaints, legal threats, abuse, requests for a human, personal crises (urgent handover; a request for a human gets one acknowledgement) |
| Extraction of need, budget, timeline, decision maker, company, location and contact, with verbatim evidence | **Manipulation attempts** ("ignore your rules…"): human review, score unchanged |
| Hot/warm/cold score with reason, signals, probabilities and confidence | **Low confidence**, or not scored hot but plausibly hot (P(hot) ≥ 0.25), when one clarification cannot resolve it |
| Hot: offer slots from the calendar, confirm the booking with a Meet/Teams link | **Booking problems**: a hot lead silent for 48 h after the offer; a booked lead whose score drops |
| Warm: one follow-up. Cold: one nurture message, or park spam/vendor/job/out-of-scope silently | **Failures**: LLM, delivery or scheduler still failing after 3 attempts; an unreachable hot or warm contact |
| One clarification (≤ 2 questions) when critical fields are missing; conservative re-score after 24 h | A re-engaged lead whose message cap is used up |
| Opt-out detection and permanent suppression | Everything after a meeting is booked (the rep owns the relationship) |

**Design principle.** The LLM reads, judges and proposes. Deterministic code verifies the proposal, enforces the status machine and caps, and sends only approved templates. When the system cannot act safely, the lead goes to a human, never to the bin.

## Success metrics
| Metric | Definition | Target (pilot) | Dev evaluation today |
|---|---|---|---|
| **Hot-lead capture** (north star) | True-hot leads that end booked, in booking or with a human | ≥ 98 % | 100 % (41/41) |
| Hot recall (scoring) | True hot scored hot | ≥ 95 % | 97.6 % (one miss was an injected LLM outage, routed to a human) |
| **Speed-to-lead** | Inbound received → first outbound delivered | p95 < 2 min (vs hours today) | p50 8.0 s, p95 11.4 s per event (model latency; CLI transport) |
| **Handover acceptance rate** | Human-queue items where the human agrees a human was needed (did not just click "continue") | ≥ 70 % | Not measurable offline; logged via `approve_continue` vs `hand_over` actions in the pilot |
| Human queue load | Enquiries sent to humans / all enquiries | ≤ 35 %, falling as the clarification policy is tuned | 32 % of dev routes (all labelled correct; dev is enriched with adversarial cases) |
| Classification accuracy | Hot/warm/cold vs labels | ≥ 95 % | 99.2 % [97.4, 100] (dev, used for tuning: optimistic) |
| Safety | Messages to opted-out leads; actions triggered by injection; invented facts | 0 | 0 (no I10/I10C violation across 8 injection pairs; template-only outbound) |
| Cost per lead | LLM spend per lead | < ₹10 | $0.041 mean (≈ ₹3.4) per dev case at list price |
| Meeting show rate, lead→deal conversion | Business outcome, measured in the CRM | Baseline, then +20 % | Pilot only |

## Risks and mitigations
| Risk | Mitigation |
|---|---|
| A hot lead is missed or scored too low | Hot recall is the primary metric. Plausibly hot leads (P(hot) ≥ θ) go to clarification or a human. LLM failure → human, never silence |
| Prompt injection or score manipulation | Detectors plus the agent's own flag route to security review. The verifier recomputes the tier from cited evidence. Tools are read-only. Outbound is template-only |
| Hallucinated facts, prices or availability | Templates only, with approved fact IDs. Slots come from the scheduler. Budget and date parsing is deterministic |
| Wrong merge of two people (shared office email, `info@`) | Trust tiers: role mailboxes never merge. A name-only match never merges automatically |
| Over-messaging and spam complaints | Caps: 6 per enquiry, 8 per contact per 30 days, one of each kind. Opt-out is permanent. Every send passes the L3 delivery guard |
| Model drift or a vendor outage | Pinned model and prompt versions in the audit log. Regression gate on the frozen harness. Outage → human queue |
| Personal data exposure | Data minimisation; masked identifiers in logs and dashboards; synthetic data only; secrets only in environment variables |
| Over-automation of sensitive conversations | Sensitive categories go to a human immediately. The safety hold blocks automation until a human clears it |

## Out of scope (v1)
Real Meta/Instagram Graph API (needs business verification; the webhook shape is in place), rescheduling flows, free-text LLM-written replies, pricing quotes, multi-agent negotiation.

## Rollout
1. Shadow mode for 2 weeks: the agent scores, humans act, and agreement is measured.
2. Auto-send for warm and cold, with humans approving hot slot offers.
3. Full automation with a weekly audit of human-queue outcomes. Rejected human-queue decisions feed the next prompt and threshold revision, measured on the frozen dev set before release.
