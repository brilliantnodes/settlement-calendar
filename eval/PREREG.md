# Pre-registration: notice gallery (committed with the label hash, before any gallery run)

Corpus: 72 notices in eval/blind/ (12 types x 6), written blind from TAXONOMY v2; labels in eval/labels.json
(SHA-256 in eval/FROZEN.json), checked by an independent labeller (72/72 on scored fields).

Arms (one Studio run per notice per arm, same pages, same calendar config from eval/score.py):
* SC: Settlement Calendar (contracts/settlement_calendar.py).
* B2: the same contract with consensus by gl.eq_principle.prompt_comparative (contracts/eval/settlement_calendar_comparative.py).
* Static: the calendar's base only (what a yearly file says); computed, no Studio run.

Scoring: eval/score.py, unchanged after this commit. Outcomes per notice: CORRECT, WRONG (a stored change the label does not
give), MISSED (a labelled change absent). Reported with Wilson 95% intervals, pooled over all 72 notices; per-type counts are
shown but no per-type claims are made (6 per type is too few).

Hypotheses (report whatever happens):
* H1: SC makes at most 1 WRONG in 72 (upper 95% bound about 7.5% at 1/72; 5.1% at 0/72).
* H2: B2 makes at least as many WRONG as SC.
* H3 (withdrawn as a hypothesis by the amendment below; it is true by construction): the static calendar misses every
  positive notice, so it is reported as a counterfactual.
Also reported, without a threshold: SC coverage on the 46 positives (52 RECORD labels less the 6 OLD), false refusals by
layer, UNDETERMINED rate, and which layer (model, quote, window, injection, state, schema, fetch) caught each refusal.
Refusal attribution comes from the leader's reading as stored on chain (validators' reasons are not stored).

## Amendment 1 (after the final audit, before any gallery transaction)

Changes to the code since this file was first committed (9f1ab912, 14:08:46 UTC), in order:

1. 544ac637: `business_days_between` counts a reversed span as minus the business days in (end, start], as QuantLib
   and numpy do (found by the E1 cross-check).
2. 219d184b: one prompt line (the market quote must contain one of the calendar's names), after the first real-notice
   run e1.
3. The final-audit fixes (REVIEWS.md section 4): statements ordered by issue key, superseded statements refused and
   confirming ones recorded, the issue minute compared, weekend services dropped, spam bounds, stricter
   `well_formed`, wider hidden-text filter, tripwire wording, forward year-less dates, URL `;` refusal, the
   institution check for the header fallback.

The scorer (`eval/score.py`) changed only in what it reports: it adds CORRECT among taken transactions and the number
of negatives that were correct only because the transaction was not taken (audit L6). Outcomes and hypotheses H1 and
H2 are unchanged.

The gallery runs on exactly these files (SHA-256):

* contracts/settlement_calendar.py `4a5497e8650c84b86e747984d9d11349dffc5e7f9697103920f8068c195db2c3`
* contracts/eval/settlement_calendar_comparative.py `927882124565a47495af6211cea3c6091e03c68e9a2d3a4e22d5e49a78d9d5c1`

Each gallery record stores the SHA-256 of the contract it deployed, and tools/verify.py checks every deployed
contract byte for byte. Before the first gallery transaction, the SHA-256 of FROZEN.json, PREREG.md, score.py and both
contract files is written on Studio in the `note` of a calendar created for that purpose (eval/ANCHOR.json records the
transaction). The gallery must run before 23 December 2026 (UTC), after which the 30-day window refuses its earliest
events. Times in TAXONOMY.md's v2 header are wrong (see eval/FROZEN.json `time_correction`); the file is unchanged so
its hash still matches.
