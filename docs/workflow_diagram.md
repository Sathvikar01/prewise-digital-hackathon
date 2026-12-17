# Workflow diagram

Agents, CRM, routing, human handover and failure paths. GitHub renders the Mermaid blocks; pre-rendered PNGs: `docs/assets/workflow_flow.png`, `docs/assets/status_machine.png`.
Authoritative design: `docs/02_architecture_rev3.md` (rev 3.5). Status machine: `config/transitions.yaml`.

## 1. End-to-end flow of one inbound event

```mermaid
flowchart TD
    subgraph Channels["Capture: 4 sources"]
        WF[Website form] --- IGD[Instagram DM] --- IGC[Instagram comment] --- IGL[Instagram lead form] --- EM[Email reply]
    end
    Channels -->|webhook / poll<br/>apps/webhook_server.py| N[Normalise payload<br/>prewise_contracts.payloads]
    N --> L0{L0 idempotency<br/>event_key seen?}
    L0 -->|duplicate / replay| ACK[Return earlier result<br/>no side effects]
    L0 -->|new| ID[Identity resolution<br/>Tier A email/phone · Tier B handle · Tier C name<br/>role mailboxes never merge]
    ID --> CRM[(CRM store<br/>contacts · enquiries · inbound<br/>decisions · outbound · timers<br/>SQLite in apps)]
    ID --> DET[Deterministic detectors<br/>opt-out · sensitive · injection]
    CRM --> AG

    subgraph AG["Lead Agent: single LLM, bounded loop: ≤8 turns, ≤12 tool calls, 90 s, 60k tokens"]
        CTX[Preloaded context:<br/>thread spans, CRM record,<br/>rubric, profile] --> LLM((LLM))
        LLM -->|optional reads| TOOLS[8 read-only tools:<br/>get_thread · get_record · search_contacts<br/>search_business_knowledge · parse_quantity<br/>get_available_slots · validate_decision]
        TOOLS --> LLM
        LLM -->|submit_decision| VER{Verifier<br/>schema · verbatim evidence ·<br/>frozen money/date resolvers ·<br/>tier recomputed from its own readings ·<br/>action eligible}
        VER -->|violations, ≤2 rejections| LLM
    end

    VER -->|accepted decision| L1
    DET --> L1
    AG -->|LLM timeout/error x3, budget exhausted,<br/>still invalid| R6[R6 HUMAN_REVIEW<br/>llm_failed]

    L1{L1 Safety layer<br/>contact level} -->|opt-out| OO[send_blocked / opted_out<br/>all addresses suppressed]
    L1 -->|sensitive| SH[safety_hold]
    L1 --> L2

    L2{L2 Routing<br/>first match wins} -->|R1 sensitive| HO[HANDED_OVER<br/>urgent human]
    L2 -->|R2 human-owned| WAIT[stay · notify owner<br/>agent annotates only]
    L2 -->|R3 opted out| OPT[OPTED_OUT]
    L2 -->|R4/R4b send-blocked / hold| HR[HUMAN_REVIEW]
    L2 -->|R5 manipulation| HR
    L2 -->|R7 booking regression| HR
    L2 -->|R8 conf < τ or p_hot ≥ θ| CLQ{clarification<br/>eligible?}
    CLQ -->|yes| CL[clarification<br/>AWAITING_REPLY · 24 h timer]
    CLQ -->|no| HR
    L2 -->|R9 tier route| TR{Tier}
    TR -->|hot| BK[slot_offer from calendar<br/>BOOKING · 48 h timer]
    TR -->|warm| FU[follow_up<br/>FOLLOW_UP_SENT]
    TR -->|cold| NU[nurture<br/>NURTURE]
    TR -->|cold + park disqualifier| PK[PARKED<br/>no message]

    BK & FU & NU & CL & HO --> L3{L3 Delivery guard<br/>opt-out · suppression · hold ·<br/>caps · kind legal for score/status}
    L3 -->|pass| OUT[Template-only outbound<br/>email / Instagram]
    L3 -->|address suppressed| HR
    OUT -->|delivery failed x3| HRD[HUMAN_REVIEW<br/>delivery_failed]
    BK -->|scheduler failed x3| HRS[HUMAN_REVIEW<br/>scheduler_failed]
    OUT --> CRM
    HR & HO & R6 & HRD & HRS --> Q[[Human queue<br/>dashboard / GET /leads]]
    Q -->|approve_continue · hand_over ·<br/>clear_safety_hold · close| CRM
```

## 2. Enquiry status machine

```mermaid
stateDiagram-v2
    [*] --> NEW
    NEW --> QUALIFYING
    QUALIFYING --> AWAITING_REPLY: clarification sent
    AWAITING_REPLY --> QUALIFYING: reply or 24 h timeout, re-score on what was stated
    QUALIFYING --> SCORED
    SCORED --> BOOKING: hot · slot_offer
    BOOKING --> MEETING_BOOKED: lead picks slot · confirmation delivered
    BOOKING --> HUMAN_REVIEW: 48 h timeout / score drops
    SCORED --> FOLLOW_UP_SENT: warm
    SCORED --> NURTURE: cold
    SCORED --> PARKED: cold + disqualifier
    FOLLOW_UP_SENT --> QUALIFYING: new message
    NURTURE --> QUALIFYING: new message
    PARKED --> QUALIFYING: new message
    SCORED --> HUMAN_REVIEW: R4–R8
    HUMAN_REVIEW --> SCORED: human approve_continue
    MEETING_BOOKED --> HANDED_OVER
    HUMAN_REVIEW --> HANDED_OVER
    HANDED_OVER --> CLOSED
    MEETING_BOOKED --> CLOSED
    OPTED_OUT --> [*]
    CLOSED --> [*]
    QUALIFYING --> OPTED_OUT: opt-out (any automation-owned status)
    QUALIFYING --> HANDED_OVER: R1 sensitive (any non-terminal status)
```

## 3. Failure paths (frozen in `config/policy.yaml`)

| Failure | Retries | On exhaustion | Lead is never lost because |
|---|---|---|---|
| LLM call (timeout, 5xx, malformed output) | 2 (3 attempts) | R6 `HUMAN_REVIEW` (`llm_failed`) | The enquiry is created and persisted before the agent runs |
| Decision fails verification | 2 corrections | R6 | Verifier violations are fed back verbatim |
| Delivery (channel error) | 2 | `HUMAN_REVIEW` (`delivery_failed`) | A status that carries a message is entered only after delivery |
| Scheduler | 2 | `HUMAN_REVIEW` (`scheduler_failed`) | No slot offer without real slots |
| CRM write | 2 | Error queue with the event key kept | Replaying the event is idempotent (L0) |
| Duplicate or replayed webhook | n/a | Earlier result returned | `event_key` dedup, serialised ingest |
