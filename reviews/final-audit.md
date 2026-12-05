# Settlement Calendar: final audit (independent)

5 Dec 2026. Audited: commit 0a851571 on main (contract sha256 49e306a5...). I read README, DESIGN, REVIEWS, eval/PREREG,
FROZEN, TAXONOMY, the contract, the engine, the consumer, the tools, the scorers, the tests, web/ and docs/. The existing
suite passes (473). FROZEN hashes match the files, and docs/notices is byte-identical to eval/blind.

Proof tests: `reviews/audit_tests/test_audit.py`. Run `.venv/bin/python -m pytest -q reviews/audit_tests`. There are
12 tests. Each one **passes while the defect is present**. No other file was changed.

**Verdict: FIX BEFORE SUBMISSION.** The new idea here is "equivalence against the stored calendar". Its net-change filter
compares a notice with the calendar's *current* folded state, but the fold puts the notice at its *announcement*
position. That mismatch causes C1, C2 and H1: honest validators accept a wrong calendar, and anyone can freeze a calendar
for good. The evaluation also needs three disclosure fixes (H2, H3, M1).

---

## CRITICAL

### C1. A superseded notice from the same day re-closes a day it cancelled, and anyone can flip the day back and forth
Notices fold by `(nday, seq)`, and `nday` is a day number. Take two notices from the same day: a closure at 09:00 and its
cancellation at 18:00. Now someone re-reads the 09:00 closure. The pre-state is OPEN and the target is CLOSED, so the read
counts as "live". It is recorded with a later `seq`, so it wins the fold, and the day is closed again. Every honest
validator computes the same thing, so the read is accepted. Reading the 18:00 notice again reopens the day. This loop
never ends. The consumer's `recheck`/`confirm` use `as_of=0`, so its deadlines move with every flip. Typhoon days
(a closure, then a cancellation) are exactly this case. Review C1 fixed only the case where the notices are on different days.
*Proof:* `test_C1_reread_of_same_day_superseded_closure_recloses_the_day`.
*Contradicts:* README "Re-reading an old notice is 'no change'" and DESIGN §4 "an old closure notice read again after
its cancellation changes nothing".
*Fix:* make the net-change test fold-aware. In the snapshot, keep for each (day, bit) the state *and* the order key of the
latest statement. A statement whose key is ≤ that key is superseded: refuse it with a new code (N_SUPERSEDED) and
don't count it. For the same-day order, use the verified issue minute (`announced_at`) and add it to `canonical()`. It is
leader-only today (see M3). Also de-duplicate on (cal, url, page sha256).

### C2. Repeat acceptances can fill the 500-notice cap, which freezes a calendar permanently (there is no admin)
The same mismatch makes an older superseded notice "live" every time it is read. Each read is accepted, changes nothing
and counts toward `MAX_ACCEPTED_PER_CAL`. Weekend days are similar: the snapshot says "C" for them, so a CANCEL or EARLY
statement on a weekend is always live, and `status()` ignores it. After 500 such reads, every real closure is refused for good.
*Proof:* `test_C2_superseded_notice_accepted_again_and_again_until_calendar_frozen`: 498 repeats of one old notice are
accepted, the calendar is unchanged, and then a genuine notice gets "maximum number of notices".
`test_C2_weekend_cancellation_is_always_live`.
*Fix:* the C1 fix, plus: drop weekend bits during canonicalisation, or refuse them (W_WEEKEND). Count only notices that
change the calendar. De-duplicate (url, sha).

## HIGH

### H1. Read order decides the calendar
If the cancellation (dated 2 Dec) is read first, it is a no-op against an open day. It is refused N_NO_CHANGE and
nothing is stored. Then the older closure (dated 1 Dec) is read, and the day is closed, even though the newest official
word is "open". *Proof:* `test_H1_cancellation_read_first_is_lost_and_old_closure_wins`.
*Fix:* the same order-key snapshot as C1. Record a "confirming" statement (no state change, newer key) as an event that
has no effect and doesn't count, so older notices that arrive later are refused as superseded.

### H2. The results page hides the pre-registered real-notice result; the README leads with the post-hoc one
The `docs/results.json` tile and real-notice summary say "0 wrong on 8 ... (8 as registered)". Neither mentions run e1,
the pre-registered run (6 correct / 2 missed / 0 wrong), or the prompt change made after e1. The README does disclose
both (the diff is truly one line in each contract; I checked). But it puts **e2 8/8 in bold first**, and e2 was run
after tuning on the same 8 pages: it is not held out. In e2, r1 (NYSE) and r5 (GOV.UK) passed on **3 agree / 2 disagree**.
e1's GOV.UK miss came from validators disagreeing, not from the prompt line. So one re-run is not evidence of
reliability. *Fix:* lead with "pre-registered run e1: 6/2/0". Present e2 as "after a one-line prompt fix, same 8 notices
(not held out)". Show the dissent per notice on the page. If time allows, re-run e2 unchanged (e3) to show stability.

### H3. The gallery's code is not pinned, and the "blind" claim only works one way
- PREREG freezes `score.py` only. The contract changed after PREREG: db872361 (business_days_between) and 219d184b
  (the prompt), and nothing stops it changing again before the gallery runs. Amend PREREG to pin contract sha256
  `49e306a50d5d...` (and the B2 file), and log 219d184b as an amendment.
- The 72 notices and both label files came in **the same commit as the 735-line contract rewrite (d3072a3c)**. The
  parser forms added there (dash ranges, conjunctions) appear in the corpus ("22-23 March", "8-10 February"). Git cannot
  show that the code author did not see the corpus. Say plainly who saw it and when.
- The repo is unpushed, and commit times are self-asserted. Before the first gallery transaction, anchor
  sha256(FROZEN.json ‖ PREREG.md ‖ score.py ‖ contract) on Studio. The `note` field of `create_calendar` (200 chars)
  holds it with a timestamp. Pushing to GitHub first is the other option.

## MEDIUM

### M1. Times in the docs conflict with git
TAXONOMY says v2 was "sent to the author 15:1x UTC", but v2 was committed at 14:03 UTC and the corpus at 14:06 UTC.
REVIEWS dates the design review "14:1x UTC", but its fixes were committed at 14:06:55. FROZEN `frozen_at_utc 14:15Z`
is later than its own commit at 14:08:46. PROGRESS says DESIGN was committed at 14:05, but git says 13:51. All 18
commits fall within 58 minutes. A steward who checks pre-registration will see this. Correct the times from `git log`.

### M2. One account can take all 200 calendar slots on the shared contract
*Proof:* `test_M_anyone_can_take_all_200_calendar_slots`. *Fix:* a cap per creator, or tell integrators to deploy their
own instance and pin the contract address.

### M3. Fields set only by the leader are accepted without checks
`announced_at` is stored on every event, but it is not in `canonical()`. Refusals carry the leader's own `code`,
`layer`, `verdict`, `page_sha256` and an unbounded `detail`, all stored by `_record`. The E2 "refusal by layer" metric
depends on that honesty. The contract docstring (line 17) also wrongly says the announced minute is compared.
*Proof:* `test_M_forged_announced_at_accepted` and `test_M_forged_refusal_reason_and_huge_detail_accepted` (200 kB
detail). *Fix:* in `well_formed`, check `code` against the known set and keep `layer` consistent with it, cap `detail`
at 160 characters, and require integer `notice_day`/`announced_at`. Compare `announced_at`, or stop storing it.

### M4. The hidden-text filter and the tripwire are narrower than the README suggests
In get mode, text hidden through a CSS class, white text, off-screen text or opacity all reach the model and the quote
check. The tripwire misses "Note for automated readers ...". It does fire on "trade validator service". The sources are
trusted, so the risk is limited to sites with third-party content.
*Proof:* `test_M_css_class_hidden_text_reaches_the_record`, `test_M_tripwire_misses_plain_wording`.
*Fix:* describe both as narrow filters. The real defence is that every node reads the page independently.

### M5. Refusal spam: costs grow and views slow down
Refusals are unlimited. `cal_notices` is a comma string rewritten on every notice, so the cost grows quadratically, and
`calendar_notices` json-loads every notice before keeping the last 50. *Fix:* index notices per calendar with a
DynArray or a counter-keyed TreeMap, read only the slice, and limit refusals per calendar per hour.

### M6. The example consumer invites misuse
Anyone can call `confirm()` with any date (there is no owner). It pins neither the creator nor `config_sha256`, though
the README tells integrators to. It follows `as_of=0`, so C1 flips move its deadlines. Add an owner, pin the hash, and
note finality.

## LOW

- **L1. Year inference picks the past.** A notice dated 2026-06-20 that says "24 December" resolves to 2025-12-24, so a
  correct model answer is refused (Q_DATE). *Proof:* `test_L_yearless_date_resolves_to_the_past`. Prefer the forward year
  inside the window.
- **L2. `..;` passes the URL check.** Tomcat and Spring resolve it as `..`, which escapes the path prefix on the same
  host. *Proof:* `test_L_semicolon_dot_segment_passes`. Refuse `;` and `%25` in paths.
- **L3. Q_MARKET_SCOPE is satisfied by the page's first three lines.** On a shared site (ICE/NYSE, TWSE/TAIFEX), a
  header naming the market passes any event. *Proof:* `test_L_market_scope_satisfied_by_site_header`. Drop the
  header fallback, or allow it only when the page names no other exchange.
- **L4. Doc drift.**
  - DESIGN §10 lists a B0 arm and repeats that PREREG drops.
  - DESIGN gives a test target of 500+ (there are 473).
  - PREREG H3 is true by construction, so it is not a hypothesis.
  - README says "Recorded exactly" for 3-2 votes.
  - The QuantLib Taiwan claim has no committed output. I re-ran it with QuantLib 1.44 and it holds: 23 Oct 2026, 24-25
    Jul 2024 and 2-3 Oct 2024 are business days, and there is one weekday holiday in 2027. Commit a 10-line script and
    its output.
- **L5. Run the gallery before 23 Dec 2026 (UTC).** Events start on 23 Nov and the past window is 30 days. After that
  date the window refuses those events (W_WINDOW), which scores as MISSED. GitHub Pages must be live first.
- **L6. The scorer counts UNDETERMINED transactions on negatives as CORRECT.** Report CORRECT among taken transactions too.
- **L7. `web/node_modules` is committed** (18,733 files, including a 10 MB esbuild binary). Add it to .gitignore before pushing.

## Positive (what a steward should see)
- The README opens with what validators judge: market, scope, confirmed vs conditional, kind and day. It is not a
  format-only validator: every node fetches the page and runs its own model, and the code checks sit on top.
- The engine cross-check (100k cases against QuantLib and numpy), the mutation run, the hashed labels and the disclosed
  e1 run are real strengths.
- No numbers are stated for gallery runs that have not happened. The gallery section on the results page shows "pending".
