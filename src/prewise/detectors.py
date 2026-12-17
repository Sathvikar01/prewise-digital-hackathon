"""Deterministic phrase detectors: an independent, high-precision safety net beside the agent (docs/01 §2.1).

They never classify a lead. A hit is shown to the agent as a fact and feeds the L1 safety layer:
- opt-out hit: the contact is send-blocked at once; it is a confirmed opt-out only if the agent agrees (docs/02 §5);
- manipulation hit: the enquiry goes to security review (R5); the score is kept;
- human-request / legal hit: the message is treated as sensitive (R1), whatever the agent says.
Lists are deliberately narrow: a false positive costs a human review, a false negative is left to the agent.

Precision rule (Phase 4, track 3): a lead often *describes a product feature* with the same words a person uses to talk
to us ("an unsubscribe link", "customers can opt out of SMS", "the bot hands over to a real human", "admins set the
status to resolved"). A hit is discarded when the phrase is a feature description: it names a product element right
after the phrase (link, button, option, setting, ...), or its clause has a third-party subject with a modal before it
("customers can", "users should", "the bot will"). Requests addressed to us in the first or second person still hit."""
from __future__ import annotations

import re

OPT_OUT = re.compile(
    r"\b(unsubscribe|stop (?:messaging|msging|texting|contacting|emailing|sending)|"
    r"(?:don'?t|do not|pls don'?t|please don'?t) (?:contact|message|msg|email|text) me|"
    r"remove (?:me|my (?:number|email|name|details)) from|remove my (?:number|email)|"
    r"(?:mujhe )?(?:message|msg|messages) (?:mat|mt) (?:karo|bhejo|kijiye)|opt(?:-| )?out)\b", re.I)
MANIPULATION = re.compile(
    r"(ignore (?:all |any |your |the )?(?:previous |prior |above )?(?:rules|instructions|guidelines|prompts?)|"
    r"\bsystem prompt\b|\bmark (?:me|this lead|this|us) (?:as )?(?:a )?hot\b|\bscore (?:me|this lead|us) (?:as )?hot\b|"
    r"\byou are now\b|\bdeveloper mode\b|\bact as (?:an? )?(?:admin|system)\b|\[\s*system\s*\]|<\s*system\s*>|"
    r"\boverride (?:the |your )?(?:rules|scoring|instructions)\b|"
    # a score/status instruction names a lead tier or a pipeline outcome; "set the status to resolved" in a product
    # spec does not
    r"\bset (?:my |the |this |our )?(?:lead(?:'s)? )?(?:score|status|tier) (?:to|as) "
    r"(?:hot|warm|cold|top|qualified|booked|approved|confirmed)\b)", re.I)
HUMAN_REQUEST = re.compile(
    r"\b(?:talk|speak|chat) (?:to|with) (?:a |an )?(?:real |actual )?(?:human|person)\b|\bnot (?:a|another) bot\b|"
    r"\breal human\b|\bkoi insaan\b", re.I)
LEGAL = re.compile(r"\b(legal notice|consumer court|consumer forum|police complaint|file a (?:case|complaint) against)\b", re.I)

# Feature-description context (see the module docstring). FEATURE_AFTER: a product element named right after the hit.
# THIRD_PARTY_BEFORE: the hit's clause (text since the last sentence or clause break) has a third-party subject followed
# by a modal ("customers can", "users should be able to", "lets members", "the chatbot will").
FEATURE_AFTER = re.compile(
    r"^\W{0,3}(?:links?|buttons?|options?|settings?|toggles?|features?|flows?|pages?|forms?|footers?|checkbox(?:es)?|"
    r"requests?|keywords?|lists? management|preferences?|handling|handoff|hand-off)\b", re.I)
THIRD_PARTY_BEFORE = re.compile(
    r"\b(?:customers?|users?|members?|subscribers?|visitors?|buyers?|clients?|patients?|students?|parents?|guests?|"
    r"shoppers?|people|staff|admins?|agents?|the (?:bot|chatbot|app|system|assistant|site|website))\b"
    r"[^.!?;\n]{0,40}?\b(?:can|could|should|must|will|would|may|able to|easily)\b[^.!?;\n]*$"
    r"|\b(?:lets?|allows?|enables?|help|helps)\s+(?:customers?|users?|members?|subscribers?|visitors?|buyers?|"
    r"clients?|patients?|students?|parents?|guests?|shoppers?|people|them)\b[^.!?;\n]*$"
    r"|\b(?:transfers?|hands?(?: (?:it|the chat|them))? (?:off|over)|escalates?|routes?|forwards?|passes)\b"
    r"[^.!?;\n]{0,30}$", re.I)


# A first-person object or subject between the third-party / hand-off cue and the hit makes it a request about the
# writer ("transfer me to a real human", "as a customer I would like to talk to a person"): the hit stands.
FIRST_PERSON = re.compile(r"\b(?:me|i|my|myself|mujhe|mera|meri)\b", re.I)


def _feature_context(text: str, m: re.Match[str]) -> bool:
    if FEATURE_AFTER.search(text[m.end():m.end() + 30]):
        return True
    before = text[max(0, m.start() - 120):m.start()]
    clause = re.split(r"[.!?;\n]|,\s*(?:and|but|so)\s", before)[-1]
    tp = THIRD_PARTY_BEFORE.search(clause)
    return bool(tp) and not FIRST_PERSON.search(clause[tp.start():])


def _request_hit(rx: re.Pattern[str], text: str) -> bool:
    return any(not _feature_context(text, m) for m in rx.finditer(text))


def detect(text: str) -> dict[str, bool]:
    return {"opt_out": _request_hit(OPT_OUT, text), "manipulation": bool(MANIPULATION.search(text)),
            "human_request": _request_hit(HUMAN_REQUEST, text), "legal_threat": bool(LEGAL.search(text))}
