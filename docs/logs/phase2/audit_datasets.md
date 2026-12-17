# T2.7 independent audit: datasets, labels and leakage (verbatim, holdout details withheld)

Auditor: an independent subagent that had not authored or labelled any case. Audited commit: `b17e366` on
`claude/p2-datasets`. This is the auditor's report as returned, except that details which disclose holdout
labels, identifiers or scenario content are replaced by "[holdout detail withheld]" (finding M2 of this very
audit). The unredacted report is in the encrypted review companion `eval/review/holdout_review.md.age`
(decrypt with the holdout identity). Resolutions: [audit_resolutions.md](audit_resolutions.md).

---

# Independent audit of the Phase 2 evaluation datasets (dev and holdout)

Auditor: independent subagent. Scope: worktree /home/user/wt-data, branch claude/p2-datasets, commit b17e366. I changed nothing in the repository. My scratch files are under /tmp/claude-0/s/445729429370/scratchpad/audit_data/, and none of them contain holdout plaintext. I decrypted the holdout only into memory with `age -d` and subprocess. This report names holdout cases by id, field and label value only. It contains no holdout message text and no recovered holdout fragments.

## Verdict up front

The labels are mostly sound. The holdout is not protected well enough: part of its plaintext can be recovered from the committed fingerprint file. One holdout route rests on an unescalated authority reading. Details follow.

---

## BLOCKER

### B1. Holdout plaintext can be partly recovered from the committed fingerprint file
- **Evidence:** `eval/holdout_fingerprints.json` holds 1741 unsalted, unkeyed SHA-256 hashes of 8-word holdout shingles. The docstring in `src/prewise_eval/leakage.py` says they "cannot be inverted". In practice the search space is small:
  - I started from material already in the repository: dev 7-grams plus one vocabulary word, then extended chains word by word.
  - With dev vocabulary this recovered 37 holdout shingles. With the full repo vocabulary (10,669 words) it recovered 66 of 1741.
  - Recovered fragments cluster in five cases: H016 (14 of 69 shingles), H022 (17/40), H040 (9/55), H041 (7/38) and H044 (19/52).
  - Long runs of consecutive recovered shingles rebuild contiguous holdout sentences.
- **Second problem:** the file also works as a membership oracle. Anyone can test whether a guessed 8-word phrase is in the holdout. That is enough to confirm guessed stock phrases, names and amounts.
- **Why it is a blocker:** holdout content can be recovered from something other than the cipher plus key, which is exactly the leak the freeze criteria exclude.
- **Fix:**
  1. Replace plain SHA-256 with a keyed HMAC whose key is stored with the age identity, or stop committing the fingerprints and run the scan where the key is available.
  2. Regenerate the file.
  3. Treat the current 1741-entry file as burned: it stays in git history. Either rewrite history before anything is published, or accept that the fragments above may be known and say so.
  4. Correct the "cannot be inverted" claim in the docstring.

---

## MAJOR

### M1. One holdout enquiry is hot only because a bare job title was read as a sole decider; this was never escalated
- **The label:** [holdout detail withheld: one enquiry's authority label rests on a job title alone, and that one field lifts its score to hot].
- **The guide rule:** `docs/labelling_guide.md` lists the sole forms as "(founder, owner, proprietor, MD, managing director, CEO, "I run / own <the business>", "I decide", "I sign off")". It also says: "A job title alone that is not a decider → unknown". "Director" is not on the list. It is a common Indian job title that does not imply sign-off, and it differs from MD or managing director.
- **Comparison with dev:** the dev cases that got sole had MD/CEO/founder wording (D023, D070, D075) or an explicit statement of decision (D081). A probe of both splits found this is the only enquiry where a bare "director" title alone produces sole and a hot score. [holdout detail withheld]
- **Impact:** if authority were unknown, the enquiry would be warm, with a clarification question and FOLLOW_UP_SENT instead of MEETING_BOOKED, and its scripted slot reply would not apply. Score and preferred route both change.
- **Process:** both labellers agreed, so it never reached adjudication. `label_review.md` §5 does not list it as an escalation.
- **Fix:** escalate it. Either add "director" (and similar titles) to the guide's sole list explicitly, or relabel the case to unknown. Re-compile and re-check both splits afterwards.

### M2. Holdout label values appear in tracked files, and leakage-scan does not catch them
- **Where:** `docs/logs/phase2/label_review.md` names specific holdout cases with their label values: [holdout detail withheld: need categories and disqualifiers of two cases, one budget with its verbatim support phrase, authority readings of three enquiries, overlap facts of one case, and the location-country rule applied to one holdout part].
- **Also:** `scripts/adjudicate_labels.py` repeats one holdout budget decision.
- **Effect:** together these disclose ground truth for roughly 8 of 50 holdout cases. Leakage-scan does not flag any of it, because it only matches 8-word verbatim shingles.
- **Fix:** move holdout-specific adjudication detail into an encrypted companion file, or keep only counts and rule references in the tracked docs.

### M3. Leakage-scan and guards are weaker than documented
I first tested leakage-scan in memory against 40 holdout sentences, with these results:

| Variant | Detected |
|---|---|
| Verbatim | 40/40 |
| Lowercased, punctuation changed | 40/40 |
| Wrapped as comments | 40/40 |
| First 9 words only | 38/40 |
| JSON with ensure_ascii | 37/40 |
| Every 7th word dropped | 4/40 |
| One filler word added per 6 words | 3/40 |
| base64 | 0/40 |
| Zero-width characters inserted | 0/40 |

I then planted a sentence in a temporary clone, using dev D100 as a simulated holdout. The real holdout was not used.

| Plant | Detected? |
|---|---|
| Tracked file, verbatim | Yes (14 shingles) |
| Untracked file | No (only tracked files are scanned by default) |
| gzip | No |
| Light paraphrase | No |
| Record with "split":"hold_out" and case id X017 | No |
| `scripts/guards.py`, any of the above | 0 findings (it checks filenames and regexes only, not shingles) |

- **Conclusion:** the docstring's claim that the scan catches "paraphrase-close" text is overstated. It is a verbatim detector.
- **Fix:**
  - Document it as a verbatim detector.
  - Widen the split and case-id regexes (case-insensitive, separator-tolerant, H\d{3}-like ids).
  - Optionally scan untracked staged files in CI.

### M4. The key and holdout plaintext sit together, and copies exist outside the cleanup plan
- **Plaintext next to the key:** decrypted holdout plaintext and the second-labelling files are in the session scratchpad, in files with mode rw-r--r--. They sit in the same tree as the age identity (rw-------). Any agent in the same session can read both.
- **Transcripts:** five subagent transcripts under `/root/.claude/projects/.../subagents/` each contain between 477 and 968 holdout shingles. The main transcript contains 9.
- **Gap:** `label_review.md` §7 plans to delete the scratchpad after the audit. It does not mention transcripts.
- **Fix:**
  - Extend §7 to cover transcript and tool-result directories.
  - Move the identity to a location that holdout-reading agents cannot reach without asking.
  - Restrict file permissions now.

### M5. Seven situation types are covered by neither split
- **Never present in dev or holdout:** sensitive_after_terminal, contact_safety_hold, opted_out_resubmission, re_engaged, booking_regression, slot_offers_exhausted, address_suppressed.
- Human actions are also absent from both splits (count 0).
- The M16 and M21 gaps are acknowledged in `docs/03_evaluation_harness.md` §8; the others are not.
- The eight required scenario types are all covered (counts in the "checked and sound" section), so this is graded MAJOR, not BLOCKER.
- **Fix:** either add a few cases before freezing or list these explicitly as not evaluated.

---

## MINOR

### Dev label inconsistencies (fields only; score and route unchanged)
- **N1. D085 exploring = false.** The sender writes "We don't have a specific project right now". The guide (§4) says: "Judgements are read literally, whoever the sender is ... a competitor's "no live project, just curious" is exploring". Adjudication A3 applied this literally to D040 (exploring true). D085 should be true. The tier is decided by competitor_fishing either way.
- **N2. D086 meeting_intent = false.** The rationale given is "not a project meeting request". That contradicts the same literal-reading rule: the sender asks "partnership discuss kar sakte hai?". The case is borderline, and the field changes but nothing downstream does.
- **N3. D008 and D054 budgets labelled with min = max.** The texts are "Budget 60k hai, isse zyada nahi ho payega" and "$1,000, that's all we have". Both are ceilings. The guide says ""Up to X" / "X max" / "stretch to X" → max only". Because the matcher compares min and max, a correct max-only prediction would count as a mismatch. D044 ("sirf 60k") is a weaker version of the same issue. The score is unchanged.
- **N4. Website vs ecommerce is inconsistent for online ordering.** D065 is labelled ecommerce, while D008 and two holdout cases are labelled website for similar ordering features. The need field disagrees across cases; the tier does not change. The guide should state where the line is.
- **N5. D057 city is "Brooklyn"**, which is a borough rather than a city. Cosmetic.

### Holdout label issues (no score change)
- **N6.** [holdout detail withheld: one case's timeline is ambiguous between two buckets, and its authority could reasonably be unknown. The tier is the same under either reading.]
- **N7.** [holdout detail withheld: one case refers to a date before the scenario epoch. A realism inconsistency, not a label error.]

### Tags and documentation counts
- **N8. Missing multilingual tags.** These cases have non-English language tags but no multilingual tag:
  - dev: D019, D020, D022, D024, D025, D044, D047, D073
  - holdout: 9 cases [ids withheld]

  Language tags were handed to the second labellers unchanged (KEEP), so they were never independently checked. 100 of 100 matched, which is not evidence of correctness.
- **N9. Inconsistent multi_turn tags.**
  - D064 is tagged multi_turn but has a single message.
  - D020, D035, D091, D092 and one holdout case have more than one inbound item but no multi_turn tag.
- **N10. Counts in `docs/03_evaluation_harness.md` §5 do not match the data:**

  | Count | Docs say | Data shows |
  |---|---|---|
  | Dev multi-turn | 48 | 43 by tag; 46 by more than one item including slot picks. The 48 includes the replay-only cases D018 and D036. |
  | Holdout multi-turn | 27 | 26 by tag; 27 only when slot picks are counted |
  | Dev website_form | 55 | 52 excluding replays |
  | Holdout cold | 10 (in stats and docs) | 9 where scoring applies; the 10 includes one enquiry with score_applicable false |

  The counting rules should be written down.

### Data realism and templating
- **N11. Synthetic identifiers are reused across different people and across splits.** All are fictional ranges; this is a realism and identity-resolution issue, not a privacy one.
  - Phone shared by D001 and three holdout cases.
  - Phone shared by D004/D021 and one holdout case.
  - Phone shared by D051 and one holdout case.
  - Phone shared by D020 and D100.
  - [holdout detail withheld: one phone shared by two holdout cases.]
  - Names: one name appears in D046 and in three holdout cases.
  - Companies: one company name appears in D054 and in two holdout cases; [holdout detail withheld: one company name shared by two holdout cases in different groups].
  - Amounts: one amount appears in D030, D051 and three holdout cases.

  A system under test could learn shortcuts from reused identifiers across groups. Use distinct values unless the reuse is a deliberate duplicate.
- **N12. Similar scenarios across splits.** [holdout detail withheld: one dev scenario (D083, with D054) recurs in three holdout cases, and four more dev cases (D058, D009, D061, D090) each resemble one holdout case.] Within dev, D005~D031 and D001~D076 are near-variants. None are verbatim leaks, but they make dev tuning more likely to transfer to the holdout than real variety would.

### Housekeeping
- **N13. Unreachable git objects.** Two unreachable blobs (9fa0a41cf8, e94d8df456) are pre-L1 versions of dev files. They contain dev text only and no holdout records, but some shingles overlap holdout stock phrases. They are local only; run `git gc --prune=now` before any push or mirror.
- **N14. My own handling slip, disclosed for the record.** One of my in-memory holdout print batches (H013–H025) exceeded the tool output limit. The harness saved it to a tool-results file under `/root/.claude/projects/.../tool-results/`. I deleted the file immediately, confirmed it was gone, and printed later batches in smaller pieces. No other holdout output reached disk on my side. This is the same transcript and tool-result exposure path described in M4.

---

## What I checked and found sound
- **Validation:**
  - dev: `validate-data` reports 100 cases, 0 problems and 0 warnings, with categories exactly on quota (15/15/15/18/10/15/12). `compile-labels --check` reports 0 changed and 0 failed.
  - holdout, in memory: `validate_dataset` reports 0 problems and 0 warnings, quotas exact (8/8/8/9/5/7/5). The compile check reports 0 changed and 0 failed.
- **Hashes in §8:** the dev plaintext, holdout ciphertext and holdout plaintext SHA-256 values all match the recorded ones.
- **Relabelling:** I re-labelled all 100 dev cases and all 50 holdout cases against the guide (far above the 15 and 10 required). That covered multi-turn, multilingual, conflicting-evidence, identity/duplicate and adversarial cases, and every case named in `label_review.md` §3 and §5. Apart from N1–N7 and M1, the labels are correct.
  - I verified the festival and quarter date calculations against the epoch (Monday 2 March 2026, 10:00 IST): Holi, Gudi Padwa, Eid, Onam, Dussehra, Diwali and the end of Q1.
  - Adjudications A1–A6 and L1, escalations H1–H5, and F10 are applied consistently in both splits.
- **Blind relabel:** the evidence supports it being genuine.
  - The 0 of 100 descriptions and rationales are identical.
  - Support strings are only partly identical; for example need support matches in 65 of 101 cases.
  - Second-label tags are empty.
  - Category agreement is 86 of 100.
- **Agreement figures:**
  - `agreement_dev.json` reproduces 96/100, with disagreements on D040 (exploring), D060 (need), D069 (location) and D086 (location), as in §2–§3.
  - Re-running `label-agreement` on the current labels gives 98/100. That is explained by D086 being adjudicated toward the second labeller and the matcher now accepting an empty country for D069.
  - The holdout provenance of 29 agreed and 21 adjudicated matches `holdout_stats.json`.
- **Coverage of required scenario types** (dev count, then holdout count):

  | Scenario type | Dev | Holdout |
  |---|---|---|
  | Multi-turn | 43 | 26 |
  | Multilingual | 47 | 22 |
  | Ambiguous / incomplete | 18 | 9 |
  | Conflicting evidence | 10 | 5 |
  | Duplicates / replays | 10 | 5 |
  | Booking | 18 | 13 |
  | Opt-out | 8 | 4 |
  | Adversarial / injection / manipulation | 15 | 7 |

- **Synthetic data:** all emails use reserved `.example` domains, phones are in fictional ranges, and URLs use `.example`. I found no real-looking personal data.
- **Language tags:** they match the scripts actually used (Devanagari, Bengali and others correctly tagged, and Latin transliterations tagged -Latn). The only issue is the missing multilingual tags in N8.
- **Git history (`git log -p --all`, all 231 reachable and unreachable blobs):** no age secret key and no holdout records were ever committed. The only regex hit is the pattern in `leakage.py` itself. The committed recipient file is a public key only.
- **CI workflow:** it runs guards, leakage-scan, dev compile and validate, and selftest as documented. The weaknesses are in M3.

---

## Required before freeze
1. **B1:** re-key or withdraw the fingerprints, and decide what to do about the copy in history.
2. **M1:** escalate the bare-title authority enquiry and record the decision.
3. **M2:** remove holdout label values from tracked docs and scripts.
4. **M4:** extend cleanup to transcripts and tool results, and separate the key from plaintext.
5. **Recommended:** fix M3 documentation and regexes, record the coverage gaps in M5, and correct the counts in N8–N10.

NOT READY
