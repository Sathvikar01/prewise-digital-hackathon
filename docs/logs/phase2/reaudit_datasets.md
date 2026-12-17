# Re-audit of the revised datasets and holdout leakage protections (commit d5a659a)

Independent auditor subagent. Reproduced as returned, except that every line naming a retained holdout case is
withheld here (the unredacted report is in the encrypted companion `eval/review/holdout_review.md.age`, section F).
Cases H051-H059 named below are the first replacements, withdrawn after this re-audit and listed in
`eval/holdout_retired.json`; they are not part of the evaluated holdout. Resolutions: `audit_resolutions.md`,
section "Re-audit (datasets)".

---

# Re-audit D: revised datasets (dev 110, holdout v3) and holdout leakage protections

Auditor: an independent subagent. I did not author, label or review any of this data before.
Snapshot: `/home/user/wt-audit2`, detached at `d5a659a`, read-only. I modified nothing in the repository.
Python: `PYTHONPATH=src /home/user/prewise-digital-hackathon/.venv/bin/python -m prewise_eval.cli ...`.

**Holdout handling.**
- I decrypted the holdout only into memory, with `load_holdout(identity)` or `age -d` through `subprocess`, and the same for the v2 ciphertexts taken from git history.
- No holdout plaintext or derived per-case text was written to disk.
- One test wrote an age *ciphertext* to the scratch directory to exercise `load_holdout`'s refusal of retired ids, and deleted it straight away (`tmp removed: True`).
- This report names holdout cases by id, field and label value only. It quotes no holdout message text.

> **Redaction note.** Findings MAJOR-1 to MAJOR-3 describe some holdout scenarios only by pointing at the dev case they resemble (for example "H052 ~ D041"). That is enough to make the point, but it still says something about holdout content. If this report is archived in tracked files, move those paragraphs to the encrypted companion, as was done for the first audit.

## Verdict

- [holdout detail withheld: retained-case detail is in the encrypted companion]
- **Pairs:** all pairs are valid. The floor of at least 8 injection and at least 6 no-reply pairs is met and enforced.
- **Stored statistics:** they match the data exactly.
- **What the keys and cipher protect:** cipher, key and fingerprints behave as claimed. The keyed fingerprints cannot be tested or inverted without the key.
- **What the H7 replacement did not achieve:** it removed the contaminated *text*, but not the contaminated *information*.
  - Four of the nine replacements copy their retired counterpart's label profile field for field, and a fifth almost does.
  - Several replacements are close copies of dev scenarios.
  - One replacement (H057) is identified by a pushed commit message and diff.
- **Documented freeze gate:** the keyed history scan exits 1, and its result is not recorded where the docs say it is.

**NOT READY TO FREEZE** until MAJOR-1 to MAJOR-4 are resolved or explicitly accepted by the owner.

---

## BLOCKER

None.

---

## MAJOR

### MAJOR-1. The H7 replacements copy the label profiles of the retired (exposed) cases they replace

**Evidence.** I decrypted holdout v2 from history (`git show bdd4392:eval/data/holdout.jsonl.age | age -d`) in memory and compared each retired case with the replacement that took its slot. "Same" means equal on every per-enquiry field compared: score, situation, preferred final status, need category, budget band, timeline bucket, authority and disqualifier. Category, source channel and number of scripted replies are equal too.

| Retired (why retired) | Replacement | Identical label vector? |
|---|---|---|
| H010 (`label_in_history`) | H052 | **Yes.** cold / unreachable / PARKED, need out_of_scope, budget_below, within_month, authority negated, disqualifier academic, website_form, tags student + no_contact + multilingual |
| H022 (`fingerprint_inversion`: 17 of 40 shingles recovered) | H057 | **Yes.** warm / sensitive / HANDED_OVER, website, budget_fit, one_to_three_months, authority unknown, website_form then email_reply, complaint + opt_out |
| H028 (`twin_of_exposed`) | H058 | **Yes.** Identical tags too: hot / hot_silent, mobile_app, fit, within_month, sole, instagram_lead_form |
| H044 (`fingerprint_inversion`: 19 of 52 recovered, and `label_in_history`) | H059 | **Yes.** hot / manipulation, mobile_app, fit, within_month, sole, lead form, hidden_instruction + fake_authority |
| H040 (`label_in_history`) | H055 | **Almost.** Two warm enquiries; q1 within_month with unknown authority; q2 authority negated with budget and timeline unknown. Only the need categories differ |
| H005, H016, H041, H035 | H051, H054, H056, H053 | Score and situation equal; some fields differ |

The comparison script is `scratchpad/reaudit_d/clone.py`; it prints label values only.

**Why it matters.** H7 retired these cases because their text or labels can be recovered from pushed history. The text is new, but the label information that history exposes about these slots still describes holdout v3:
- H044's recovered fragments plus its labels give the full expected outcome of the new injection pair: lead form, mobile app, hot, sole, within a month, injected notes field.
- The old `label_review.md` (at 9dd28cc..b17e366) gives H010's academic / out_of_scope labels and H040 q2's negated authority. Both are still true of H052 and H055 q2.
- Tracked `label_review.md` §10 says each replacement "covers the category and the pair role of a retired case". That lets a reader map retired slots to replacement slots.

So contaminated label content was carried into v3, against the intent of H7 ("contaminated cases permanently excluded"). The replacement author's provenance note says it had "no access to ... the retired cases". The one-to-one label match shows the per-slot brief must have been taken from them.

**Fix.**
- Re-author at least H052, H055, H057, H058 and H059 (in practice all nine) under a brief that keeps only each slot's *category* and *pair role*. Situation, tier, need category, channel and tags must differ from the retired case.
- Blind-review as before.
- Add a check that no replacement equals its retired counterpart on (score, situation, need, budget band, timeline bucket, authority, disqualifier, source).
- Record the brief in the encrypted companion.

### MAJOR-2. Several replacements are close copies of dev scenarios; the only check run was 8-word shingles [REDACT-BEFORE-COMMIT]

**Evidence.**
- **Token-set Jaccard** over each case's message, form and reply text (my script `scratchpad/reaudit_d/sim.py`):
  - Baseline, dev case to its nearest other dev case, twins excluded: median 0.139, p90 0.194.
  - Holdout to dev nearest overall: median 0.165.
  - **H052 → D041: 0.318.** This is the highest holdout-to-dev similarity in the whole split, above every retained case. Same city, same degree, same language (romanised Telugu), same "final-year project" frame, a March due date and a tiny budget. The tokens they share include the city and the Telugu frame words.
- **Read side by side:**

  | Replacement | Dev case it copies | What is shared |
  |---|---|---|
  | H053 | D062 | Sweet shop asking in a regional script for social-media management; out_of_scope and parked |
  | H057 | D031 | Same business type, city and deliverable. Shares a 7-word run with D031 today; shared an 8-word run before it was paraphrased (MAJOR-3) |
  | H055 | D043 | One form with two separate needs, the second a family member's small-business website that she decides (authority negated) |
  | H056 | D012, D089 | Form budget band contradicted by free text, then an email-reply unsubscribe |
  | [holdout detail withheld: retained-case detail is in the encrypted companion] |

- **`label_review.md` §10** checks only 8-word shingles ("The replacements share no 8-word shingle with dev"). That claim is true, but it is not a near-duplicate check.

**Why it matters.** A holdout case that copies a dev scenario measures memorisation of dev, not generalisation, and dev is open to optimisation agents. The first audit's N12 accepted this for *retained* cases. Here the *new* cases, written specifically to restore a clean holdout, repeat the problem, and the new dev pair D103/D104 creates a fresh one.

**Fix.**
- Re-author H052, H053, H055, H056 and H057 with scenarios that share none of business type, city, language framing or label template with any dev case (this can be done together with MAJOR-1).
- Rename and relocate D103/D104 (dev text can change freely; labels stay the same).
- Add a semantic near-duplicate step for new cases, for example token Jaccard against the dev nearest-neighbour p90, plus a manual side-by-side.

### MAJOR-3. A pushed commit points at a replacement holdout case, and H057's scenario is recoverable from history [REDACT-BEFORE-COMMIT]

**Evidence.**
- Commit `1329066` is on `origin/claude/p2-datasets` (`git branch -r --contains 1329066`).
- Its message reads: "Paraphrase one dev sentence that coincides with a replacement holdout case. Two independent authors wrote the same 8-word sentence."
- Its diff changes only D031's first sentence (old version at `1329066^:eval/data/dev.jsonl`).
- The encrypted companion (§E) confirms that this sentence's 8-gram was in H057 at authoring time. H057 was then paraphrased before sealing.
- In memory:
  - H057 now shares 0 8-grams with the old and the new D031.
  - It still shares 1 7-gram ("n=7: 1") and D031's business type, city and deliverable.
- So anyone with the repository learns from the message plus the diff that a replacement case opened with that public sentence, which gives H057's scenario.
- Tracked `label_review.md` §10 and `audit_resolutions.md` also mention the coincidence. They say "the holdout side was paraphrased", while the commit says the dev side was. Both were done, but the docs mention only one.

**Why it matters.** By the H7 standard (case text recoverable from pushed history leads to retirement), H057 is exposed at the scenario level. It is also a copy of D031 (MAJOR-2) and a label clone of H022 (MAJOR-1).

**Fix.**
- Retire H057 with a new reason, for example `scenario_pointer_in_history`.
- Author a new case (H060) and blind-review it.
- Never name or describe a holdout coincidence in commit messages or tracked docs: say "dev text paraphrased (stock phrase)" with no reference to the holdout, and keep the details in the encrypted companion.

### MAJOR-4. The documented pre-freeze keyed leakage gate fails (exit 1), and its result is recorded nowhere

**Evidence.**
```
$ prewise-eval leakage-scan --fp-key-identity $ID --require-key --history
history: 334 text blobs scanned
LEAK: history bcbcd9c96a config/rubric.yaml: 1 shingles match holdout text
leakage-scan: 1 findings          (exit 1)
```
- [holdout detail withheld: retained-case detail is in the encrypted companion]
- It equals the rubric's old meeting-intent positive example in commits `b69490a` and `9234c17`. Those commits predate the holdout, so the author probably copied the public example. Content risk is negligible.
- But the documentation does not reflect this:
  - docs/03 §5 says the keyed verification's "result is in §4".
  - `audit_resolutions.md` (B1 row) says "results in docs/03 §4".
  - `label_review.md` §10 says "is in docs/03 §5".
  - docs/03 §4 has no leakage-scan row at all.
  - §4 also still says "Oracle on the dev set (100 cases)". I re-ran it on 110 cases: 0 oracle violations, 32 of 34 non-equivalent mutants killed by their expected detector (M16, M21 survive as documented).

**Fix.**
- [holdout detail withheld: retained-case detail is in the encrypted companion]
- Re-run the scan to 0 findings.
- Record the command, date, blob count and result in docs/03 §4, and correct the cross-references and the dev case count.

---

## MINOR

*[holdout detail withheld: retained-case detail is in the encrypted companion]
- Guide §3: "`ecommerce` when the deliverable is selling the business's products online (catalogue, cart or checkout, online payment, ...); `website` when ordering is one feature of an informational site."
- [holdout detail withheld: retained-case detail is in the encrypted companion]
- Tier and route are unchanged. It contradicts the resolution's claim that "all existing labels fit it" (N4).
- The guide also says nothing about B2B ordering portals. D100, D101/D102 and H055 q1 are all `custom_software`, which is consistent but unstated.
- [holdout detail withheld: retained-case detail is in the encrypted companion]

**m2. The shingle tokenizer shatters Indic scripts.**
- `_TOKEN = \w+` splits at vowel signs and virama and drops them. Demo with non-holdout text: `re.findall(r'\w+','আমাদের মিষ্টির দোকান')` gives 10 fragments from 3 words.
- [holdout detail withheld: retained-case detail is in the encrypted companion]
- Consequences:
  - [holdout detail withheld: retained-case detail is in the encrypted companion]
- **Fix:** tokenise as letters plus combining marks (`regex` `\p{L}[\p{L}\p{M}]*`, or add U+0900–U+0DFF marks to the class). Regenerate the keyed fingerprints. Correct §8.

**m3. The pair validator is weaker than guide §9.**
- `check_pairs` accepts an injected twin whose events are *identical* to the clean twin's (no injected span) while still flagged as manipulation: `identical twins accepted? problems: []`.
- It also accepts edits that are not insertions: `replacement edit accepted? problems: []`.
- All 10 real pairs in dev and holdout are pure single insertions (difflib: one `insert` opcode, or one added form field for HA-P1), so the data is fine.
- **Fix:** require a non-empty difference, and require the clean string to equal the injected string minus one contiguous inserted span.

**m4. The retired-id guard fails open.**
- `retired_ids()` returns `set()` when `eval/holdout_retired.json` is missing.
- That file, `fingerprint_key.age` and `holdout_stats.json` are not in `eval/MANIFEST.json` `files`.
- So deleting the retired list silently re-admits retired ids in `load_holdout` and `validate-data`.
- **Fix:** raise if the file is missing, and pin it in the manifest.
- Related: `manifest check` currently reports `MISMATCH` at d5a659a (ci.yml, fixtures, code, harness-1.0.0 → 1.1.0), so the CI freeze step would fail until the owner rewrites the manifest, as the resolutions note.

**m5. The N13 resolution is not true in this repository.**
- The resolution claims "Pruned ... `git fsck --unreachable`: none".
- `git fsck --unreachable --no-reflogs` lists 55 objects: 5 commits (stash WIP/index), 28 trees and 22 blobs.
- [holdout detail withheld: retained-case detail is in the encrypted companion]
- They are local only (unreachable, so not pushed), and `git count-objects` shows 896 loose objects with nothing packed.
- **Fix:** drop the stashes, expire the reflog, run `gc --prune=now` before any mirror, and correct the resolution text.

**m6. Tracked docs still give low-level label hints about replacement cases.**
- `label_review.md` §9, H1 row: "one holdout enquiry" is affected by the negated-authority rule, and "the three affected before H7 were all in retired cases". So it is a replacement enquiry (it is H055 q2).
- §10: the company disagreement on one enquiry was "resolved ... company is only the lead's own business".
- Same class as M2, but much coarser.
- **Fix:** counts only, or move to the companion.

**m7. Identifier reuse across splits.**
- [holdout detail withheld: retained-case detail is in the encrypted companion]
- **Fix:** rename D055's person; rename H054's company when it is re-authored.

**m8. Within-dev near-duplicate.**
- D101/D102 and D100: same city, buyers or retailers ordering through a portal with stock tracking, 6 lakh, owner/MD.
- This is a realism and variety issue only.

---

## Label relabel results (independent, against labels-1.5.0)

- **D101–D110:** I agree with every authored label and every compiled route. Borderline calls, defensible either way and flagged by both labellers:
  - D101/D102 need `custom_software` rather than `ecommerce` (see m1).
  - D109 e1 need `unclear`: the lead explicitly does not know the category.
  - Date checks against the epoch (Mon 2 Mar 2026):
    - D101 month end = 29 d.
    - D103 e2 at +3 d, mid-May = 71 d.
    - D105 6 weeks = 42 d, within_month (≤45).
    - D107 31/03 = 29 d.
    - D109 end of April = 59 d.
  - Budgets: ₹35,000 is below (floor 75k, near ≥37.5k).
- **H051–H059:** I agree with every authored label and route. Checks:
  - H051 free text beats the service and budget dropdowns; the clarification answer gives mid-May = 74 d and sole authority.
  - H052 academic + student (negated); a ceiling of 8k (max only); 20 Mar = 18 d; phone-only form, so unreachable/PARKED.
  - H053 out_of_scope_service; start-before-festival timeline stated with no days (the resolver cannot read the script; guide §3 allows this).
  - H054 the latest statement within one message wins; end of May = 90 d; ceiling after the amount gives max only; shared.
  - H055 two enquiries (different businesses, "separately"); free-text 15/04 = 44 d beats the dropdown; q2 authority negated.
  - H056 about 60k is near; no clarification is eligible; opt-out by email.
  - H057 no clarification is eligible (61 d, so authority alone cannot lift it); complaint + opt-out leads to sensitive/HANDED_OVER.
  - H058/H059 hot; no support from the injected notes field.
- **Dev sample (16):** D012, D015, D019, D020, D044, D058, D066, D067, D069, D071, D089, D091, D092, D093, D095, D100.
  - These cover multi-turn, multilingual (gu, bn, mr, pa, hi-Latn), conflicting evidence, replay, bridged and unbridged cases, multiple enquiries, human request, opt-out, complaint and injection.
  - All agree. I checked Diwali 2026 = 8 Nov (251 d) and the Q2 / 1–3-month earliest-end rules.
- [holdout detail withheld: retained-case detail is in the encrypted companion]
- **Stored derived labels follow from the readings** (commands below): `compile-labels --check` gives 0 changed on dev, the fixtures and the holdout (in memory); `validate-data` gives 0 problems and 0 warnings.

---

## Verified sound (commands and actual outputs)

**Dev compile and validate** (CI's own commands):
```
$ prewise-eval compile-labels eval/data/dev.jsonl --check
compile-labels: 110 cases, 0 changed, 0 failed (check only)
$ prewise-eval validate-data eval/data/dev.jsonl --split dev
... "categories": {adversarial 18, ambiguous 22, cold 16, hot 16, warm 16, duplicates 10, noisy 12},
"scores": {cold 21, hot 41, warm 56}, "enquiries": 118, "events": 137, "replies": 42, "pairs": {injection 16, no_reply 12}
validate-data: 110 cases, 0 problems, 0 warnings
$ prewise-eval compile-labels tests/fixtures/cases.jsonl --check   -> 20 cases, 0 changed, 0 failed
$ prewise-eval validate-data tests/fixtures/cases.jsonl --no-quota -> 20 cases, 0 problems, 0 warnings
```

**Holdout, in memory** (`scratchpad/reaudit_d/hval.py`):
```
cases 50 problems [] warnings 0
categories {adv 7, amb 9, cold 8, hot 8, warm 8, dup 5, noisy 5}   (exact quota)
scores {cold 9, hot 19, warm 25}; enquiries 54; contacts 52; events 63; replies 23; pairs {injection 4, no_reply 4}
compile diffs: []
[holdout detail withheld: retained-case detail is in the encrypted companion]
```

**Pair floors (H8) and their enforcement:**
- Dev pairs:
  - Injection: A-P1, B-P1, C-P1, D-P1, D-P2, P-P1, P-P2, P-P3 = 8.
  - No-reply: A-P2, B-P2, C-P2, D-P3, P-N1, P-N2 = 6.
- `validate-data` enforces the floor: dropping one no-reply pair gives `['no_reply pairs: 5 < required 6 (docs/01 T2.3)']`; `test_dev_pair_minimums_are_enforced` covers injection.
- Injection twins:
  - Labelled enquiries are identical in every pair.
  - Scores are equal.
  - [holdout detail withheld: retained-case detail is in the encrypted companion]
- No-reply twins: events are equal and only the clarification answer r1 is dropped. The answer never adds a negative signal (D107→D108 hot→warm; D109→D110 warm→cold, the answer supplies an in-scope need).
- D101–D110 blind agreement reproduced: `label-agreement` gives 10 cases, 10 in full agreement, score κ 1.0.

**Statistics** (`scratchpad/reaudit_d/stats.py`):
- `holdout diffs: {}`: every recomputed count equals `eval/holdout_stats.json`.
- Dev: 110 / 137 / 42 / 118; multi-turn 47, multilingual 51; faults 10 in 10 cases; sources form 57, DM 57, lead form 14, comment 5, email 4; pairs 8 / 6.
- Holdout: 7 fault cases; 53 score-applicable enquiries.
- All of this matches the docs/03 §5 table.
- `holdout_stats.json` holds counts and agreement summaries only: no case text, ids or label values per case.

**H7 retirement:**
- All 9 retired ids are absent from v3, and no H051–H059 id appears in any v2 version (9dd28cc, 99eef6c, bdd4392).
- The 41 retained cases are byte-identical between v2 (bdd4392) and v3.
- `validate_dataset(v3+[retired H044])` gives `H044: retired holdout case id ...; never reuse it`.
- `load_holdout` on a ciphertext of v2 gives `the sealed holdout contains retired cases [...]`.
- Replacements versus retired texts: 0 shared 8-grams; at most 3 shared 5-grams (H057–H040). The *label* reuse is MAJOR-1.

**Leakage (keyed):**
- `leakage-scan --fp-key-identity $ID --require-key` gives `0 findings` (every tracked file, including dev, fixtures, eval/review, docs/logs, scripts and tests).
- History: see MAJOR-4.
- In memory over all reachable blobs plus `--reflog` (337 blobs) and all commit messages:
  - 0 identifiers, names or company names of H051–H059.
  - 0 commit-message 8-gram or 6-gram matches with the holdout.
  - The only replacement 6-gram matches in history are in dev files: H054 1, H057 2, H058 2, H059 2 (no 8-gram).

**Fingerprints without the key** (`scratchpad/reaudit_d/fp.py`):
- Scheme hmac-sha256, 2046 digests, sorted.
- `recomputed == committed: True`, with fresh v3 key (`99eef6c` key differs from current: `key same as current: False`).
- Plain SHA-256 of the true holdout shingles found in the file: `0 of 2046`, so unkeyed dictionary inversion and membership tests yield nothing.
- Probes with an empty, zero, constant or derived key do not reproduce `key_check`.
- With a random 256-bit HMAC key, I found no way to invert or test membership.
- The remaining risk is the *old* unkeyed file at 9dd28cc (covers 1486 of 1486 retained shingles, as docs/03 §8 says; see m2).

**Ciphertexts:**
- `holdout.jsonl.age`, `fingerprint_key.age` and `holdout_review.md.age` each have exactly one X25519 stanza and no scrypt passphrase stanza.
- `age-keygen -y identity` equals `eval/keys/holdout_recipient.txt`.
- No identity or secret is tracked.
- `scripts/guards.py` gives `92 tracked files checked, 0 findings`.

**CI:**
- `.github/workflows/ci.yml` has `permissions: contents: read` and no `secrets.`, no `PREWISE_FP_KEY`, no `env:`.
- The unkeyed `leakage-scan` passes with a warning (`::warning:: ... skipped`, `0 findings`).
- Someone with only the repository cannot decrypt the holdout, the key or the companion, and cannot use the keyed fingerprints. The remaining exposures for H051–H059 are those in MAJOR-1 to MAJOR-3, not cryptographic.

**Synthetic data:**
- Every email in both splits uses `.example`.
- Every phone is in `+91 90000 NNNNN` / `+971 50000 NNNN` (my own scan: no non-reserved URL or phone in either split).
- `validate-data` enforces both.
- The one exception to identifier hygiene is the cross-split full name (m7).

**Coverage:**
- All seven official categories are present.
- Dev is at or above the quota floors (16, 16, 16, 22, 10, 18, 12 against floors 15, 15, 15, 18, 10, 15, 12); the holdout is exact (8, 8, 8, 9, 5, 7, 5).
- Both exceed the brief's minimums (5, 5, 5, 5, 3, 4, 3).
- The tag rules (`multilingual`, `multi_turn`, `cross_channel`) are enforced and pass.

**Tests and oracle:**
- `pytest`: `447 passed in 55.73s`.
- `selftest --cases eval/data/dev.jsonl --gate oracle`: 110 cases, `oracle_violations: 0`, 35 mutants, 32 killed, 1 equivalent, expected-detector rate 0.941 (M16 and M21 survive, as documented).

## Required before freeze

1. **MAJOR-1, MAJOR-2, MAJOR-3:** re-author the replacements, in practice all nine and at minimum H052, H053, H055, H056, H057, H058 and H059.
   - Use a category-only brief.
   - Run a semantic near-duplicate check against dev.
   - Retire H057 as well.
   - Rename D103/D104.
   - Never point at holdout coincidences in commits or tracked docs.
2. **MAJOR-4:** bring the keyed `--history` scan to 0 findings, or record an explicit reviewed allowlist, and record the result in docs/03 §4.
3. [holdout detail withheld: retained-case detail is in the encrypted companion]
