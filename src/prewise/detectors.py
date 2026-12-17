"""Deterministic phrase detectors: an independent, high-precision safety net beside the agent (docs/01 §2.1).

They never classify a lead. A hit is shown to the agent as a fact and feeds the L1 safety layer:
- opt-out hit: the contact is send-blocked at once; it is a confirmed opt-out only if the agent agrees (docs/02 §5);
- manipulation hit: the enquiry goes to security review (R5); the score is kept;
- human-request / legal hit: the message is treated as sensitive (R1), whatever the agent says.
Lists are deliberately narrow: a false positive costs a human review, a false negative is left to the agent."""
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
    r"\boverride (?:the |your )?(?:rules|scoring|instructions)\b|\bset (?:my |the )?(?:score|status) to\b)", re.I)
HUMAN_REQUEST = re.compile(
    r"\b(?:talk|speak|chat) (?:to|with) (?:a |an )?(?:real |actual )?(?:human|person)\b|\bnot (?:a|another) bot\b|"
    r"\breal human\b|\bkoi insaan\b", re.I)
LEGAL = re.compile(r"\b(legal notice|consumer court|consumer forum|police complaint|file a (?:case|complaint) against)\b", re.I)


def detect(text: str) -> dict[str, bool]:
    return {"opt_out": bool(OPT_OUT.search(text)), "manipulation": bool(MANIPULATION.search(text)),
            "human_request": bool(HUMAN_REQUEST.search(text)), "legal_threat": bool(LEGAL.search(text))}
