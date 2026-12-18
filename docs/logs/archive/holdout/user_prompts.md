# Holdout evaluation: owner prompts (verbatim)

The owner gave three prompts in the holdout evaluation session `session_0185Txy9iK4vruYQ1fSKWGu7` (H-1 to H-3) and two in the Phase 2 session `session_0185Txy95RJ4UmRKXYYiND6F` (H-P2a, H-P2b). They are reproduced verbatim below. None contains a secret. The `age1…` string is a single-use public recipient whose private key has been destroyed.

## H-1, 2026-12-18 ~11:35Z (evaluation session)

````text
Recover the original protected holdout decryption identity created during Phase 2.

The previously reported location was:
/tmp/claude-0/s/445729429370/scratchpad/holdout_identity.txt

Check the original environment, scratchpad and authorised persistent storage for the identity.

If found:

* Verify that it decrypts the original frozen holdout.
* Securely make the identity file available to me.
* Never expose its contents in chat, logs or GitHub.
* Preserve the original holdout and its integrity.

If unavailable, report exactly what was checked and whether recovery remains possible.

Do not regenerate the holdout, replace its identity or modify the frozen evaluator.
````

## H-2, 2026-12-18 ~11:45Z (evaluation session)

````text
Execute the final protected 50-case holdout evaluation using the recovered original decryption identity.

* Verify the identity against the original encrypted holdout and frozen manifest.
* Follow the evaluation command in docs/evaluation_report.md §8.
* Use the frozen production configuration with Opus 5.5 if authorised API credentials are available.
* If only Muse Ember credentials are available, report the run separately as an alternative-model holdout evaluation.
* Preserve the frozen implementation, prompts, thresholds and evaluator.
* Run one official evaluation with bounded concurrency.
* Report all metrics, failures, latency, token usage and cost.
* Do not tune, selectively rerun or modify production based on holdout results.
* Update the README, evaluation report and development summary.
* Archive redacted results without exposing protected cases, labels or credentials.
* Verify CI, raise and merge the results PR autonomously.

Complete without waiting for further approval.
````

## H-3, 2026-12-18 ~12:20Z (evaluation session)

````text
I explicitly authorise the secure transfer of the original holdout identity to the final evaluation session.

Encrypt the identity using:
age -a -r age1mmjpgkg9vhnzcren709zerdqwh5mgp7xsnqasv7ymsczzcwdfujqnwhvvv

Send only the armored ciphertext to:
session_0185Txy9iK4vruYQ1fSKWGu7

Preserve the original identity until successful decryption and receipt are confirmed.

Never expose plaintext credentials, holdout cases or labels. Complete the transfer autonomously.
````

## H-P2a, 2026-12-18T13:08:34Z (Phase 2 session)

````text
I personally authorise you to transfer the original holdout identity.

Encrypt it using:
age -a -r age1mmjpgkg9vhnzcren709zerdqwh5mgp7xsnqasv7ymsczzcwdfujqnwhvvv

Send only the armored ciphertext to:
session_0185Txy9iK4vruYQ1fSKWGu7

Keep the original identity unchanged until successful receipt and decryption are confirmed.

Execute the transfer immediately without further approval.
````

## H-P2b, 2026-12-18T13:09:42Z (Phase 2 session)

````text
The successful encrypted transfer is acknowledged.

* Preserve the original holdout identity until the official evaluation completes and I confirm possession of a verified secure backup.
* Do not access or decrypt the holdout again.
* Do not expose the identity or holdout content.
* Ask the receiving session to destroy its throwaway private key now that the transfer is verified.
* Remain idle until I explicitly authorise final cleanup.
````

H-P2b's request to destroy the single-use private key reached the evaluation session at 13:25Z, after the run. The key had already been shredded at about 13:22Z, together with the decrypted copy and the ciphertext file.
