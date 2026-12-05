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
* H3: the static calendar misses every positive notice (it cannot learn), so its CORRECT count equals the negatives.
Also reported, without a threshold: SC coverage on the 46 positives (52 RECORD labels less the 6 OLD), false refusals by
layer, UNDETERMINED rate, and which layer (model, quote, window, injection, state, schema, fetch) caught each refusal.
Refusal attribution comes from the leader's reading as stored on chain (validators' reasons are not stored).
