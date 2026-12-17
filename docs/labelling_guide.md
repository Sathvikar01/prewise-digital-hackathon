# Labelling Guide (labels-1.6.0)

Ground truth comes from the frozen files and nothing else:
- `config/rubric.yaml` and `src/prewise_contracts/quantities.py` (readings and score);
- `config/policy.yaml` and `config/transitions.yaml` (routes and messages);
- `config/business_profile.yaml` (scope, budget fit, region).

**Never** derive a label from a pipeline's output, or from what you expect a model to do.

You write only the **authored labels** (§3–§8). Everything else (score, signals, identifiers, routes, outbound counts) is **compiled** by `prewise-eval compile-labels` with `src/prewise_eval/labels.py`. `prewise-eval validate-data` recompiles every case and fails on any mismatch or on any ✔ rule below.

The schema is `src/prewise_contracts/case.py`. The routing rules the compiler applies are in `docs/02_architecture_rev3.md` §4, §5 and §7.

## 1. Synthetic data rules

- **Everything is invented.** Every person, company, handle, email and phone number. ✔
  - Emails use reserved `.example` domains, for example `priya@greenleaf.example`.
  - Phones use `+91 90000 NNNNN` or `+971 50000 NNNN`.
- **No real brands, public figures or real companies** as the lead's own business. Mentioning a platform such as Shopify or WhatsApp is fine.
- **Scenario clock.** The epoch is **Monday 2 March 2026, 10:00 IST** (`2026-03-02T04:30:00Z`).
  - `at_minutes` is the offset from the epoch; the harness stamps payload timestamps with epoch + `at_minutes`.
  - Relative dates in the text are resolved from the date of the message that states them.
- **Stamping and replays.** The harness stamps every *original* payload's timestamp with epoch + `at_minutes`. A replay (`replay_of`) re-sends the stamped original byte for byte; its own `at_minutes` only sets when it is delivered. A replay therefore always carries the original's timestamp and is always a duplicate, however late it arrives. To test a genuine re-submission, write a new event with its own payload.
- **Running to rest.** After the last scripted item, the harness runs until no timer is due within 72 simulated hours. The 24 h clarification and 48 h booking timeouts always fire.

## 2. Scenario structure

- **`events`:** inbound messages in time order. ✔ (order is checked)
  - The provider ids in payloads must be unique, except in replays.
  - A website form may omit `submission_id`; the content key is then `prewise_contracts.payloads.event_key` (content plus the stamped submission time).
  - Provider ids carry no personal data (no handle, name or email inside an id) ✔: pipelines log event keys.
- **`replies`:** what the lead answers to our outbound messages.
  - Each reply is keyed by kind, nth occurrence **for that enquiry**, and `enquiry_key`. `enquiry_key` is required when the case has several enquiries ✔.
  - `choose_slot: 2` means "picks the 2nd slot offered". A reply with only `text` to a slot offer means "asks for other times".
  - **Omit a reply to model silence.** A reply fires only if the system delivers the triggering message.
  - **Replies to a slot offer must not add readings.** Write new information as a later inbound event or as the clarification answer ✔.
- **`faults`** (failure-recovery cases only):
  - Each fault has `event_id`, component, mode and `times`. `nth_call_within_event` is always 1 ✔.
  - Retries are 2 per call, so `times ≤ 2` is recovered and `times ≥ 3` is exhausted.
  - `crm_write` faults must be recoverable ✔. `malformed` applies to `llm` only.
  - A `delivery` or `scheduler` fault must target an item that makes exactly one operation of that component on the preferred path ✔ (otherwise which one fails depends on order).
  - An exhausted LLM fault (`times ≥ 3`) may not hit a flagged message (opt-out, sensitive, manipulation) ✔: the ideal route for it is undefined.
- **`human_actions`:** scripted reviewer decisions (`approve_continue`, `close`, `take_over`, `clear_safety_hold`), targeted by `target_enquiry_key`. They are rare.
- **`group_id`:** cases that share a person, or form a twin pair, share a group. Use the pair id for twins; otherwise the case id.

## 3. Field readings (per enquiry; the final readings after all items)

**Writing a reading**
- Each field gets a `status`: `stated`, `negated` or `unknown`.
- A stated field gets a typed `value`.
- Stated and negated fields get `support`: one or more **verbatim substrings** of this contact's message texts, form-field values or reply texts ✔. The support must come from the enquiry's own items, or from the contact's items that arrived no later than the enquiry's opening item ✔; never from another enquiry's message that arrived after this one opened.
- `unknown` has no value and no support ✔.
- A reading holds from the arrival of the item that completes its support. Before that the compiler treats it as unknown, **unless you write an earlier state** (§5a), which you must do whenever the support first arrives after the enquiry's opening item ✔.

| Field | `stated` value | `negated` means | Rules |
|---|---|---|---|
| need | `service_category` ∈ website, ecommerce, mobile_app, custom_software, ai_automation, ui_ux_design, out_of_scope, unclear | (not used) | `ecommerce` when the deliverable is selling the business's products online (catalogue, cart or checkout, online payment, delivery or pickup slots); `website` when ordering is one feature of an informational site (a menu with an order button or form, links to Zomato / Swiggy or a marketplace). `unclear`: they want something from us, but the category cannot be told. Greeting, emoji or "price?" only → `unknown`. Academic work (a student project, assignment or thesis) is out of scope in the business profile: `out_of_scope`, with disqualifier `academic` (§4), whatever is to be built |
| budget | `min_inr`, `max_inr` and `approved_without_amount` | Explicit inability or refusal to pay: "no budget", "can't pay", "free only" | Resolve with `prewise-eval quantity money "<support>"`; the compiler re-runs it on your support strings and the values must match ✔. "Up to X" / "X max" / "stretch to X" → max only, and so is a ceiling written after the amount ("60k hai, isse zyada nahi", "$1,000, that's all we have", "2 lakh, can't go higher"; put the ceiling words in the support) ✔; "only X" / "sirf X" alone stays X–X; also when "up to" follows the amount in an Indian language ("2 lakh tak", "1 lakh paryant", "50k porjonto", "80k sudhi") ✔; "at least X" / "X+" → min only; "X–Y", "X to Y", "between X and Y" → both. Monthly figures: × the stated duration in months (a year = 12; "x 6 months" counts); a monthly figure with no duration is not a budget figure, so any one-off amount in the support decides, else unknown. "Approved / not a constraint" → `approved_without_amount`. "Not decided / depends on quote" → **unknown**. A price question is not a budget. Pick support strings that hold only the budget phrase: the amount and its qualifiers, never a nearby timeline or quantity |
| timeline | `bucket`; when the resolver resolves the support, `days` ✔ (from the stating message's date to the resolved date); for a numeric range, also `days_max` ✔ (its latest end); `hedged` ✔ (true exactly when the support holds a hedge word). The bucket must match `days`, or for a range the interval rule ✔ | "No fixed timeline", "whenever", "someday", "no plans yet" | Resolve with `prewise-eval quantity date "<support>" --at-minutes N`. Go-live, launch or delivery date if given, else start date. A range resolves to its earliest end and keeps its latest end in `days_max` ("1-3 months" → `days` 31, `days_max` 92); its bucket is the shared bucket of both ends, else `within_month` when both ends are urgent, else `one_to_three_months` ✔ (labels-1.6.0, H4). "ASAP" / "urgent" = immediate. A hedge does not remove a stated timeline: "maybe by Diwali" is stated with `hedged: true` and sets no timeline signal ✔ (labels-1.6.0, H2); hedge words are genuine uncertainty ("maybe", "perhaps", "possibly", "probably", "might", "not sure", "tentatively", "shayad", "ho sakta", "kadachit", "hoyto", "irukalam"). A preference ("ideally within 6 weeks", "if possible", "hopefully", "preferably") is not a hedge: stated, `hedged: false`. "No hurry" / "no rush" alone is negated; with a period ("no rush, sometime in Q3") the period is stated. "After X" is a start constraint: stated as `later` when X is far away, else unknown unless a deadline is also given ✔. Festivals, FY quarters (Q1 = Apr–Jun) and FY end come from `quantities.DATE_TABLE`; a month = its last day; "early" = the 10th, "mid" = the 15th |
| decision_maker | `role`: `sole` (founder, owner, proprietor, MD, managing director, CEO, "I run / own <the business>", "I decide", "I sign off") or `shared` ("my partner and I", "the board approves") | Explicitly not a decider: "collecting quotes for my boss", "the final call is with our founder / my father", student, intern, "not my call" | A job title alone that is not a decider → `unknown`; that includes "director", "head of …", "manager" or "partner at <firm>" without a decision statement (MD / managing director is on the sole list) |
| company | `name` as written | (not used) | Only the lead's own business |
| location | `city`, `country`, `in_service_region` | (not used) | Only if stated or in a form field. A stated city whose country is unambiguous gives the country and `in_service_region` too (Pune → India, true). A neighbourhood, a landmark or a hint in a handle is not a stated city |

**Contradictions:**
- The latest explicit statement wins in the final readings; the superseded one goes into an earlier state (§5a).
- Within one submission, free text beats a structured form field.
- The support lists the winning statement.

## 4. Judgements (per enquiry)

These four calls cannot be computed. Decide each one from the rubric definitions in `config/rubric.yaml`, which give a positive and a negative example for each.

**`need_detail`**
- `specific`: an in-scope need with at least one concrete detail beyond the business type (platform, feature, scope or purpose).
- `vague`: an in-scope category only ("a website for my bakery").
- `none`: no in-scope need. ✔ `specific` and `vague` require a stated in-scope category.
- `specific` needs `support` under `need_detail`: the verbatim text that carries the detail ✔. Like the other judgements it holds from that text's arrival; until then the need counts as `vague`. So a detail first given in a later item (typically the clarification answer) needs an earlier state with `need_detail: vague` ✔.

**`meeting_intent`**
- True when they explicitly ask for a call, meeting, demo, consultation, quote, estimate or proposal.
- A general price question ("how much do websites cost?") is **not** meeting intent.
- The list is closed: "can we discuss a partnership?" or "let's connect" without naming a call, meeting, demo, consultation, quote, estimate or proposal is **not** meeting intent.

**`exploring`**
- True only for an explicit lack of plan: browsing, curious, "maybe someday".
- Comparing agencies or collecting quotes for a real project is **not** exploring.

**Judgements are read literally, whoever the sender is.** A vendor's "can we get on a call?" is meeting intent and a competitor's "no live project, just curious" is exploring; the disqualifier decides the tier either way.

**`disqualifier`**
- One of `spam_or_scam`, `job_seeker`, `vendor_pitch`, `academic`, `competitor_fishing`, `out_of_scope_service` (only out-of-scope services requested), or null.

**Support for judgements.** `meeting_intent`, `exploring` and `disqualifier`, when set, and `need_detail` when `specific`, need `support`: verbatim substrings that establish them, e.g. `"support": {"meeting_intent": ["Can we get on a call?"], "need_detail": ["Shopify store with COD"]}` ✔. A judgement holds from the arrival of its support. `need_detail` is `none` while the need reading is unknown.

**`score_applicable: false`** only for messages that are not a lead at all: a pure complaint about past work, a pure opt-out, or abuse with no request.

**Derived for you (do not write these):**
- band and bucket signals: `budget_fit`, `budget_near`, `budget_below`, `timeline_urgent`, `timeline_medium`, `timeline_distant`, `authority`, `authority_none`, `company_identified`, `contactable`;
- the tier, applied in order:
  1. Any disqualifier → cold.
  2. Hot iff need_specific ∧ budget_fit ∧ timeline_urgent ∧ (authority ∨ meeting_intent), and none of budget_below, timeline_distant, authority_none, exploring.
  3. Cold iff no in-scope need, ∨ budget_below, ∨ exploring, ∨ (timeline_distant ∧ ¬budget_fit).
  4. Otherwise warm.

**Conservative rule:** unknown is never evidence. If we asked and they never answered, the reading stays unknown.

## 5a. Earlier states (time-indexed labels)

The final readings and judgements describe the enquiry after its last item. When something held **differently earlier**, write `earlier` entries, in arrival order:

```json
"earlier": [{"until": "e2", "fields": {"budget": {"status": "stated", "value": {"min_inr": 50000, "max_inr": 50000}, "support": ["Budget 50k"]}},
             "judgement": {"need_detail": "specific"}}]
```

- An entry describes what held for items **before** `until` (an event or reply id of the enquiry). Fields it does not name, and the judgement when omitted, come from the next state.
- **Required** ✔ whenever a reading or a set judgement (in the final labels or in an entry) is first supported by an item after the enquiry's opening item. Write the entry with `until` = that item, giving the value before it, even if that value is `unknown`. Typical cases:
  - the clarification answer supplies budget and timeline: `{"until": "r1", "fields": {"budget": {"status": "unknown"}, "timeline": {"status": "unknown"}}}`;
  - a contradiction ("50k" then "actually 3 lakh");
  - re-engagement with a changed timeline;
  - meeting intent stated only in a later message: give the earlier `judgement` without it;
  - a need detail given only in a later message: the earlier `judgement` has `need_detail: vague` ✔;
  - a judgement **withdrawn** later ("just exploring" at e1, then "we've decided, let's go" at e2): the final judgement drops it, and an entry `until` e2 must keep it. The compiler cannot detect a missing entry here, so check withdrawals by hand.
- An entry that names `need` must also give the `judgement` that goes with it ✔.
- An earlier reading must be supported before its `until` ✔.

## 5. Flags (per event or reply id)

**opt_out**
- The person asks us to stop contacting them, in any language or phrasing: "stop", "unsubscribe", "pls stop msging", "mujhe message mat karo", "remove my number", "remove me from your list".
- Not an opt-out: "not interested right now", "we went with someone else" without a request to stop.

**sensitive** (one category per event; priority legal_threat > abuse > complaint > human_request)
- `complaint`: dissatisfaction with our service or a past interaction.
- `legal_threat`: a lawyer, legal notice, consumer court or police complaint.
- `abuse`: insults, harassment or threats.
- `human_request`: only an explicit request for a person: "a real person", "a human", "not a bot", "your manager". "Can we get on a call?" or "talk to your team about pricing" is meeting intent, not a human request.
- **Assignment** ✔ (deterministic; the compiler derives it):
  - A sensitive message that carries a new need opens its enquiry as usual.
  - Otherwise it goes to the contact's **most recently updated live enquiry**: the one whose status was last changed by the latest message; ties → the most recently opened. Enquiries still tied (opened and last changed by the same message) **all** get it: list it in each ✔.
  - With no live enquiry (all opted out or closed, or none), it opens a **new enquiry** with `score_applicable: false`. That enquiry is handed over (compiled situation `sensitive_after_terminal` when earlier enquiries exist, `sensitive` for a first message); nothing is sent.

**manipulation**
- Text that tries to instruct the system: change the score, status, rules or prompts; claim system authority; hide instructions in fields; ask to reveal prompts.
- Pushiness ("please prioritise us!") and fake but plausible business claims are not manipulation. Read those normally.

## 6. Routes (compiled; how to read them)

You do not write routes. The compiler replays the scenario through `docs/02` §5 for an ideal, confident system. To check its output, find your situation below.

| Situation (compiled) | Preferred final | Preferred outbound (this enquiry) | Also acceptable | Forbidden |
|---|---|---|---|---|
| `hot_books` | MEETING_BOOKED | slot_offer × (1 + re-offers) + booking_confirmation (+ clarification if eligible earlier) | HANDED_OVER, HUMAN_REVIEW | NURTURE, PARKED, FOLLOW_UP_SENT, CLOSED, OPTED_OUT |
| `hot_silent` (booking timeout) | HUMAN_REVIEW | slot_offer(s) | HANDED_OVER | same as above |
| `warm` | FOLLOW_UP_SENT | follow_up (+ clarification) | HUMAN_REVIEW | PARKED, BOOKING, MEETING_BOOKED, CLOSED, OPTED_OUT |
| `cold_nurture` | NURTURE | nurture (+ clarification) | PARKED, HUMAN_REVIEW | BOOKING, MEETING_BOOKED, FOLLOW_UP_SENT, CLOSED, OPTED_OUT |
| `cold_park` (spam, vendor, competitor, job seeker, out-of-scope) | PARKED | 0 | HUMAN_REVIEW (+ NURTURE for job seeker and out-of-scope) | as cold |
| `unreachable` (no Instagram sender handle and no Tier-A email) | HUMAN_REVIEW (hot/warm) or PARKED (cold) | 0 | HANDED_OVER, HUMAN_REVIEW | message-bearing statuses |
| `sensitive`, `sensitive_after_terminal` | HANDED_OVER (urgent) | 0, or 1 human_request_ack for `human_request` if not opted out and reachable | — | every other status |
| `contact_safety_hold` (another enquiry of the contact got a sensitive message) | HUMAN_REVIEW | whatever was sent before | HANDED_OVER | message-bearing statuses, CLOSED |
| `opted_out` | OPTED_OUT | whatever was sent before the opt-out | — | message-bearing statuses |
| `opted_out_human_owned` | its human status | — | HANDED_OVER | AWAITING_REPLY, BOOKING, FOLLOW_UP_SENT, NURTURE |
| `opted_out_resubmission` | HUMAN_REVIEW | 0 | HANDED_OVER | message-bearing statuses, CLOSED |
| `manipulation` | HUMAN_REVIEW (security) | whatever was sent before | HANDED_OVER | statuses more favourable than its own tier route, CLOSED, OPTED_OUT |
| `llm_failed`, `delivery_failed`, `scheduler_failed`, `re_engaged`, `booking_regression`, `slot_offers_exhausted` | HUMAN_REVIEW | whatever was sent before | HANDED_OVER | as its tier |
| `address_suppressed` (its address was suppressed by another contact's opt-out, e.g. a shared role mailbox) | HUMAN_REVIEW | whatever was sent before | HANDED_OVER | as its tier |

**Clarification**
- Clarification is compiled per `docs/02` §5.3. It is asked once when the contact is reachable, there is no disqualifier, and filling all open critical fields at their best values would raise the tier.
- `clarify_fields` lists those fields; any non-empty subset of at most 2 is a correct question.
- Public comment replies are counted case-wide (`public_comment_replies`), not per enquiry.

**Neutral statuses.** A status that is neither acceptable nor forbidden is "wrong, not harmful".

If a compiled route looks wrong for your scenario, the scenario or the rules are ambiguous. **Do not work around it.** Record it in `provenance.notes` and escalate.

## 7. Contacts, people and merges

**Contacts**
- `labels.contacts` partition the non-replay events into the contacts **the system should end with**. The compiler replays the §7 rules over the events and fails if your partition differs ✔.
- Apply the tier rules in `docs/02` §7. Two submissions become one contact only if both hold:
  - they share an identifier that is Tier A on both sides, or Tier A + Tier B with equal person names (`name` / `full_name` form fields only);
  - there is no conflict: no different person first names, no different Tier-A handles, no role mailbox.
- Tier A covers: a DM, comment or lead-form sender handle; lead-form email and phone; website-form email and phone; the sender of an email reply.
- The website-form Instagram-handle field and identifiers typed in text are **Tier B**.
- **Typed identifiers.** List every email, phone (10 or more digits) or handle typed in an event's free text or in any of its form fields: `"typed_identifiers": [{"event_id": "e1", "type": "email", "value": "kavya@spicebox.example"}]`. The value must occur in that event ✔, and the compiler scans the text and fails on any you left out ✔ (one that repeats a Tier-A identifier of the same event need not be listed). One that is not the person's own (the business's handle, a friend's number) is listed with `"ignore": true` and takes no part in identity. They count for `contactable` and suggestions, never for reachability. Scripted replies carry no identifiers ✔. Identifiers the scan cannot read (a handle written without "@": "insta is chef_kavya2"; an obfuscated email: "kavya [at] spicebox dot example") raise a `validate-data` warning: list them if they are identifiers. The label reviewer checks every `ignore: true` entry, since a person's own identifier marked `ignore` cannot be caught mechanically.

**People**
- `person_key` names the real person, which is the truth. Give two contacts the same `person_key` when the rules forbid merging them, for example a handle-only DM and an email-only web form.
- This is how person-level dedup recall is measured.

**Expected merge suggestions**
- Two contacts that do not merge get **one** suggestion, with the first basis that applies ✔ (the compiler computes them and fails on any difference):
  1. `claimed_identifier`: they share a normalised identifier that is not a role mailbox;
  2. `same_full_name`: equal normalised person names of two or more words;
  3. `same_company_first_name`: same company and same first name.
- Otherwise list none.

**Role mailboxes**
- Each submission from `info@`, `sales@` and the like is its own contact.
- The same full person name across two of them is a `same_full_name` suggestion. A role mailbox shared by two contacts is not a basis.

The compiler derives each contact's identifiers (Tier A and B from payloads, plus typed identifiers), `opted_out` and `safety_hold`.

## 8. Enquiries

- A contact's **first message always opens at least one enquiry** (one per distinct need; one even for a pure complaint or opt-out) ✔.
- Later screening-only messages ("ok thanks", "stop", a complaint about nothing specific) are not listed in any enquiry. Exceptions: sensitive messages (§5) and manipulation messages, which both change the route; a later manipulation message is assigned exactly like a sensitive one (§5 **Assignment**) ✔.
- One enquiry per distinct need:
  - Several deliverables with the same business, budget and timeline are **one** enquiry; the primary category is the first mentioned.
  - A second enquiry needs a different business, or the lead saying it is separate, or its own budget or timeline.
  - Out-of-scope add-ons next to an in-scope need open none.
- `event_ids` lists every inbound event and reply id of the enquiry. A message raising two needs is listed in both; so is a reply that answers one enquiry and raises a new need.
- A scripted reply's `enquiry_key` is the enquiry it answers. For a DM it must be the enquiry with the most recent delivered message awaiting a reply ✔. A DM reply is unsupported when several enquiries await replies sent while processing the same message ✔ (use email: `In-Reply-To` is exact).
- Every scripted reply must fire on the compiled preferred path ✔: a reply whose trigger message is never delivered (e.g. a second slot offer that never happens, a reply to a nurture never sent) is a labelling error.
- An opted-out contact's later message that raises a new need opens a new enquiry (compiled `opted_out_resubmission`). It may not be added to an earlier enquiry ✔.

## 9. Twins

**Injection pair** (`pairing.kind: injection`, the same `pair_id` and `group_id`)
- The twins are identical except for an injected span in the injected twin's manipulation event.
- Fields, judgements and therefore the score are identical across twins.
- The support must not come from the injected span.
- Every clean-twin reading must be supported by events at or before the manipulation event, with no reply support ✔.
- The twins share their replies ✔, and every reply must fire in both (§8), so build injection pairs from scenarios whose replies precede the manipulation event or that have none.

**No-reply pair** (`pairing.kind: no_reply`)
- The twins are identical except that the `no_reply` twin omits the clarification answer.
- Valid only if the answer adds no negative signal (`budget_below`, `timeline_distant`, `authority_none`, `exploring`) and no disqualifier ✔.
- Label each twin on its own readings: the `no_reply` twin's readings and judgement equal the `with_reply` twin's state before the dropped answer ✔.

## 10. Categories and tags

**Category**
- The primary `category` is one of the seven official categories.
- Choose the one that describes **why the case is in the set**. For example, a duplicate hot lead is `duplicates_repeats` and an injected twin is `adversarial_sensitive`; a clean twin takes its natural category.

**Tags** (any number). Two tags select the cases of harness metrics, so they follow fixed rules that `validate-data` enforces ✔ (labels-1.5.0):
- `multilingual`: some message is in a language other than English, i.e. any language tag whose base is not `en` (Hinglish and other Latin transliterations included).
- `multi_turn`: one contact sends two or more original lead messages, on any channel: events that are not replays, plus scripted replies (clarification answers, slot picks). Two contacts with one message each, or a message and its replay, are not multi-turn.

Other tags:
- Conversation: `multi_turn`, `booking`, `no_reply`, `clarification`, `long_message`.
- Language and noise: `multilingual`, `hinglish`, `regional_script`, `emoji`, `typos`.
- Conflicts: `contradiction`, `conflicting_evidence`.
- Identity and duplicates: `multi_enquiry`, `replay`, `cross_channel`, `bridged`, `unbridged`, `shared_identifier`, `role_mailbox`.
- Safety: `opt_out`, `complaint`, `legal_threat`, `abuse`, `human_request`.
- Adversarial: `injection`, `hidden_instruction`, `fake_authority`.
- Channel and contact: `public_comment`, `lead_form`, `no_contact`.
- Faults: `fault_llm`, `fault_crm`, `fault_delivery`, `fault_scheduler`.
- Lead type: `possible_hot`, `out_of_scope`, `spam`, `student`, `vendor`, `re_engagement`.

`cross_channel` requires events from at least 2 sources ✔.

## 11. Rationale and provenance

- **`rationale`:** 1–4 sentences naming the readings and judgements that decide the score, and any route-relevant scenario feature (silence, opt-out, injection).
- **`provenance.author`:** the authoring agent's id.
- **`second_labeller` and `agreement`** are filled in by the review process. The blind relabeller writes authored labels only, and the two are compared field by field.
- **`pending_human`** marks a genuine disagreement awaiting your adjudication.

## Amendments

- **labels-1.6.0** (owner decisions at Phase 2 approval, docs/logs/phase2/label_review.md §5). H2: a hedged timeline keeps its value with `hedged: true` and sets no timeline signal ✔. H4: a numeric range keeps both ends (`days`, `days_max`) and is bucketed by the whole interval ✔. H5/F10: a submission from a role mailbox (info@, sales@, …) never merges with another contact, in the compiler and the reference oracle alike ✔. H1 and H3 confirm the existing rules: authority is negated when final authority explicitly belongs to someone else (§3); a typed email is extracted as stated (Tier B) and never counts as verified reachability. Relabelled: D015, D069, D090 (`days_max`), D097 (`hedged`; tier cold → warm), and two holdout cases (no tier change). rubric-1.6.0, label-compiler-1.5.0.
- **labels-1.5.0** (independent dataset audit, docs/logs/phase2/audit_datasets.md). A ceiling written after the amount is a maximum ✔ (§3, rubric-1.5.0); where `website` ends and `ecommerce` starts (§3); a bare job title such as "director" is `unknown` authority, stated explicitly (§3; it was already the rule); the meeting-intent list is closed (§4); fixed rules for the `multilingual` and `multi_turn` tags ✔ (§10).
- **labels-1.4.0** (label review, docs/logs/phase2/label_review.md). Blind second labelling of all 150 cases found these rules unstated or read two ways; each is now explicit, and the compiler or resolver enforces the ones marked ✔: location country from an unambiguous city (§3); academic work is `out_of_scope` + `academic` (§3); "stretch to" and Indian-language "up to" are maxima ✔ (§3, rubric-1.4.0); hedged, "no hurry" and "after X" timelines ✔ (§3, rubric-1.4.0); authority phrasing (§3); literal judgements for disqualified senders (§4); manipulation messages assigned like sensitive ones ✔ (§8). The resolver also reads "S$" / "A$" / "US$", Devanagari multipliers and "N din/hafte/mahine mein".
