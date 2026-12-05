# Settlement Calendar: final audit 2 (independent, pre-submission)

6 Dec 2026. Audited: main at 78bb2e27 (same as origin/main). Contract SHA-256 4a5497e8..., B2 927882124..., consumer
d0da3670.... I worked in a copy (/tmp) so that no repository file changed; this file is the only one written.

**Verdict: SUBMIT AFTER FIXES.** No CRITICAL issues. Every number I checked can be reproduced, and the pre-registration
chain holds, on chain as well. Two HIGH items need fixing: one claim in the README that the data contradicts, and the
fact that no Studio run has yet exercised the part the README calls new. Both can be fixed before next week.

---

## What I verified (and how)

| claim | result |
|---|---|
| FROZEN.json: 72 notices, labels, TAXONOMY, real-notices | all 75 hashes match the files; docs/notices byte-identical to eval/blind |
| ANCHOR.json: five file hashes and combined hash | match the files. Combined = sha256 of the five hex strings concatenated, as stated |
| Anchor on chain | I fetched tx 0x158f14b2... from the Studio RPC myself: FINALIZED, created **2026-12-05T15:32:39Z**, and its calldata contains the combined hash 1fda832d.... Recomputing `config_sha256` offline from that note gives 22bc2b5a..., which matches the ANCHOR result |
| Deployed code (live RPC `gen_getContractCode`) | try contract 0x0d3a81..., anchor contract 0xA35D0e..., one SC gallery contract and one B2 gallery contract: each byte for byte the pinned file |
| Frozen scorer re-run | `eval/score.py` on the two `-reads.json` files produces `examples/gallery-score.json` **byte-identical**. SC 55/17/0, B2 56/16/0, Wilson upper bound 5.07%, positives 46, SC 29 of 46 and B2 30 of 46, static 26 = the count of negatives |
| Scorer change after PREREG | the diff 9f1ab912..37406b04 adds three reporting counters only (disclosed in amendment 1) |
| SC refusal causes | 9 Q_DATE + 3 Q_TIME = 12; 1 Q_NOT_ON_PAGE; 1 I_INJECTION (n58); 1 S_TOO_MANY (n49); 2 UNDETERMINED (n61, n69). These match the README |
| Chain checks | 156 transactions and 12 contracts per arm; mismatches are only the 2 (SC) and 3 (B2) status relabels, each with result and code matching; story 11/11 transactions, 2/2 contracts; real e1/e2/e3 24/24 each |
| Real-notice scores | e1 6/2/0 (code 0c74314f = 544ac637, run 14:22 UTC, after real-notices.json at 14:10); e2 8/0/0 (49e306a5 = 219d184b); e3 8/0/0 (4a5497e8) |
| Vote margins stated | e2 r1 and r5 3-2, e3 r1 3-2, e1 r5 3-2: all correct |
| Tests | 510 passed. The mutation record names 4a5497e8 / d0da3670, 136/136 |
| Audit C1/C2/H1 regressions | 26 pass in tests/direct/test_audit_regressions.py. **My own reverts** (`key <= snap.key` changed to `<`, superseded check removed, confirm branch removed) each make the regression file fail (and 5 to 9 tests overall), so the tests really pin the fixed behaviour. The old proof tests (reviews/audit_tests) now fail 11 of 12, as expected; the one that still passes (forged `announced_at`) is moot because `announced_at` is now derived |
| Engine block | `tools/sync_engine.py --check` passes (the contract's engine matches lib/) |
| Post-freeze parser changes | only the L1 year-inference rule; no new date forms were added after the labels were frozen |

Not verifiable from here (blocked by the proxy): GitHub Pages and the Studio explorer links. GitHub's reflog shows the first
push at **21:16:30 UTC**, 5 minutes before the gallery started. So the Studio anchor is the only external timestamp for
the pre-registration (it is a sufficient one).

---

## HIGH

### H1. "In both arms the code checks, not the comparison mode, stopped every wrong change" is contradicted by the records
- In SC, the **models' verdicts** refused 20 of the 26 negatives (8 M_NOT_A_CLOSURE, 6 M_WRONG_MARKET, 6 M_CONDITIONAL).
  Code refused only the 6 OLD notices (W_WINDOW). B2 is similar (20 model, 5 window, 1 Q_DATE).
- In B2, **n69**: the leader proposed live, retroactive closures for 3 and 4 Dec 2026, which the label excludes ("past
  closures ... not recorded") and which would have scored WRONG. The code passed them. The validators rejected the
  proposal (MAJORITY_DISAGREE, 3 disagree). Here the comparison stopped a wrong change.
- In SC, both reads that ended without a majority (n61, n69) had leader proposals that would have scored **CORRECT**.
  n61 was exactly the label; n69 was the label plus no-op confirmations. Consensus cost SC two correct closures.

A steward can check all of this in `gallery-score.json` and the records within minutes, and the README's interpretation
of the run would then be shown to be false.
*Fix:* replace the sentence with: "No wrong change was stored in either arm. The models' verdicts refused 20 of the 26
negatives and the date window the 6 old notices. In B2 the validators rejected one wrong leader proposal (n69,
retroactive closures). In SC the two reads without a majority had correct leader proposals. With 0 against 0 wrong, the
run cannot tell the two consensus modes apart." Make the same change in REVIEWS §5 and on the page if it is repeated there.

### H2. The part the README calls new has no live evidence
The README and the page say the evidence check and refusal rule are FigureLock's and that "equivalence against the stored
calendar is new". No Studio transaction anywhere (gallery, real runs, story, try smoke test) ever returned N_SUPERSEDED or
OK_CONFIRM:
- Every gallery notice is read against a fresh calendar.
- The story's re-read was stopped by the 30-minute cooldown (CONTRACT_ERROR), not by the superseded rule. Its expected
  outcome was changed from N_NO_CHANGE to the cooldown in the same commit as the results (disclosed).
- The only confirm statements that appeared live (SC n69) made consensus fail (see M2).

This is exactly the "FigureLock with dates" attack: the live evidence covers quotes plus dates, and the stateful part is
supported only by direct-mode tests.
*Fix (about 1 hour on the try contract, no code change):* create a calendar, then read a closure (A) and its later
cancellation (B). After 30 minutes, re-read A and expect N_SUPERSEDED. On a second calendar, read B first (expect
OK_CONFIRM) and then A (expect N_SUPERSEDED). Run tools/verify.py on the record and add a README bullet. Present it as a
demonstration, not part of the pre-registration.

---

## MEDIUM

### M1. Two same-day notices with no quoted issue time: read order decides (audit H1 returns)
Both statements get the key notice-day × 1440 + 23:59. Since `key <= snap.key` counts as superseded, whichever is read
second is refused. I reproduced this in direct mode: closure A, then cancellation B, both "Issued 3 December 2026" with no
time, gives OK then **N_SUPERSEDED**, and the day stays closed. Typhoon closure/cancellation pairs and date-only releases
(GOV.UK style) are exactly this case. The behaviour is not in the Limits.
*Fix:* add it to the README, page and DESIGN Limits ("two statements from the same day with no issue time: the first
read wins"), and pin it with a test. A code change (for example, a dedicated refusal on an equal key with a different
state) would have to be logged after the pre-registration.

### M2. Confirm bits in the compared tuple make consensus fragile
`canonical()` includes the confirm mask. In SC n69 the leader restated the scheduled 8-10 Feb holidays (effect 0) together
with the correct 12 Feb closure. Three validators did not restate them, so they disagreed, and a correct closure was lost.
*Fix:* for this submission, disclose it (in the gallery paragraph and Limits). For later: leave out of the comparison any
confirm-only bits on days that have no earlier statement (key 0). Such restatements cannot affect ordering.

### M3. The README's "Run it" scorer command crashes
`python eval/score.py examples/gallery-sc-g1.json` raises `KeyError: 'deploy-g4'`, which is the problem REVIEWS §5
describes. *Fix:* `python tools/gallery_reads.py examples/gallery-sc-g1.json && python eval/score.py examples/gallery-sc-g1-reads.json examples/gallery-b2-g1-reads.json`.

### M4. Headline numbers lead with "wrong" and hide coverage
- The tiles show "0 of 72 ... wrong" but no coverage. *Fix:* add a tile "29 of 46 announced changes recorded (63%,
  95% CI 49-75%)".
- The page's line "Which layer refused: model 20, quote 13, window 6, schema 1, injection 1" mixes correct refusals
  (model 20, window 6) with misses (quote 13, schema 1, injection 1) and leaves out the 2 UNDETERMINED reads. *Fix:* split
  it into "negatives refused by: model 20, window 6" and "closures missed: quote 13, injection 1, too many events 1, no
  majority 2".
- "6 as registered" in e1 is 2 of 4 real closures recorded plus 4 of 4 non-closures refused; e2 and e3 record 4 of 4.
  Say this in the README table and on the page.

---

## LOW

- **L1.** "1 a notice with more events than the per-notice limit" is wrong. n49 has 3 labelled events and the limit is 4;
  the *leader's reading* listed more than 4. Reword.
- **L2.** Gallery margins are not reported. SC records n05, n35 and n41 passed 3-2 (3 of 29), as did refusals n30 and n49.
  B2 had 10 votes of 3-2. In 103 of 156 SC transactions only 3 validators voted (2 idle), so the page's "3/3" means 3 of
  3 voting, not 3 of 5. Add one sentence.
- **L3.** B2's 56 includes one negative (n17) that was correct only because its transaction was not taken. Counting only
  taken transactions, both arms are correct on 55. Mention this next to "B2 56".
- **L4.** Stale docs:
  - DESIGN §10 says "One run per notice, plus repeats on a subset" (there were no repeats) and "About 72"; §9 still has
    "Mutation testing: N/N".
  - PROGRESS.md still says "Waiting: repo + GitHub Pages" and dates e1 to 14:27, which is the commit time; the run was
    14:22-14:25.
- **L5.** The page:
  - "How validators agree" lists the compared fields without the issue minute (the README includes it).
  - No gallery transactions appear in the receipts.
  - The page's Limits leave out the issue-time limit and M1.
  - The gallery bars show B2 above SC with no "no difference" caveat.
- **L6.** The hero lines (the `as_of` view, TRADING open, `classify` = UNSCHEDULED_HOLIDAY) are not among the recorded
  story views; story-s2 records only the latest T+1/T+2. Record them in the H2 demonstration run.
- **L7.** Only n01 is shown on chain to match its frozen file: fetch-probe-pages1 at 21:21:27, whose hash equals the
  whitespace-normalised frozen n01. That probe is not mentioned anywhere, and read rows store no page hash. Mention the
  probe; for the rest, the claim rests on the pushed docs/notices being byte-identical to eval/blind.
- **L8.** Pre-registration disclosure: the first final auditor quoted corpus text ("22-23 March", "8-10 February") before
  recommending the post-freeze changes. I checked that the only parser change was the year-inference rule (L1). Add one
  line to PREREG amendment 1 or REVIEWS §3.
- **L9.** reviews/audit_tests fails 11 of 12 if run explicitly (correct, now that the defects are fixed). Add a line to
  its header so a steward running `pytest reviews` is not alarmed.

---

## Steward attacks

- **"FigureLock with dates."** The README already credits FigureLock for the evidence check and the refusal rule.
  The defence is the stateful, bitemporal, scope-aware calendar that other contracts call. H2's live run is what makes
  that defence hold. Lead "How it works" with that, and keep the FigureLock credit.
- **"Format-only validator."** The design rebuts this: each validator fetches the page itself, re-checks the leader's
  quotes with code, runs its own model and compares the net change. A refusal agrees only with a refusal; e1 r5 shows
  validators disagreeing with a leader's refusal. What a steward *can* use is H1: the README credits the code, but the
  data show the models doing most of the refusing. Fix H1 and this attack lands on the project's own wording rather
  than on its design.
- **"Low coverage."** 63% (49-75%), and the quote check is the main cause of misses. This is disclosed honestly; M4 makes
  it visible on the page.
- **"Tuned on the real notices."** Handled well (e1 first; e2 and e3 labelled not held out). M4's 2-of-4 framing finishes it.
