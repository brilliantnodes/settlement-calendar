# Reviews and what changed

Independent reviews of Settlement Calendar, in order, with every finding and what we did about it.
Reviewers were separate agents that did not write the code they reviewed.

## 1. Brief review (5 Dec 2026, 13:45 UTC): ENDORSE WITH CHANGES

Findings and changes: primitive as the headline with a live cross-contract consumer (contracts/examples/settlement_deadline.py);
per-refusal attribution to a layer (model, schema, quote, window, fetch, injection, state); real-world anchors (QuantLib 1.44
static exhibit, real official notices read live); gallery of ~72 blind-authored notices with an independent label check and
the B2 `prompt_comparative` ablation plus the static baseline; relative-date quote rule, announced time capped at the
transaction, per-calendar window, scoped cancellation; Carter day used as the trading/settlement split, not as unscheduled.

## 2. Design review (5 Dec 2026, received about 14:05 UTC, reviews/design-review.md): FIX BEFORE BUILD

| # | finding | change (commit) |
|---|---|---|
| C1 | fold followed recording order; an old notice re-read after its cancellation closed the day again; exact-tuple de-dup blocked real reinstatements | events fold by the quote-verified notice date, then recording order (`in_force`); `as_of` still filters by recording time; a quote-verified notice date with its year is now required for every RECORD (Q_NOTICE_DATE); no tuple de-dup (re-reads are no-ops against the stored calendar, H6); tests `test_fold_by_announcement_not_recording_order`, `test_same_notice_day_falls_back_to_recording_order` |
| C2 | scope model contradicted the per-institution taxonomy; the headline example could not happen | one calendar per market: market names cover every institution of the market, scope names the service (TRADING = exchange, SETTLEMENT = depository, PAYMENTS = payment system); TAXONOMY v2 sent to the blind author before the corpus was finished |
| C3 | events in one notice ordered by kind name; an early close could not replace a closure | at most one event per (day, service) in a notice (S_CONFLICT); the latest statement wins for every kind (CLOSED, EARLY, OPEN); tests `test_early_close_replaces_a_closure`, `test_closed_then_early_becomes_early` |
| C4 | year-less dates fell back to the transaction date, letting the old-notice trap through | year-less, relative and weekday forms count only from a verified notice date; the notice date quote must write its year; a single named weekday must match the date (Q_WEEKDAY) |
| H1 | refused reads counted toward the 500 cap (a calendar could be frozen with junk reads) | only accepted notices count; refusals are counted separately |
| H2 | prefix matching bypassable (look-alike hosts, dot segments, encodings) | sources are parsed: exact host plus a path prefix ending in `/`; URLs with user info, ports, queries, fragments, dot segments, `//`, `%2e`, `%2f`, `%5c` are refused; redirects stated as a limit |
| H3 | generic names ("the Exchange") and substring matches could not stop the decoy | whole-word name matching; generic names refused at creation; each event's paragraph, or the page's first three lines, must name the market (Q_MARKET_SCOPE) |
| H4 | 14,000-char cut could hide a correction at the bottom | no truncation: a page over 60,000 cleaned chars or 2 MB raw is refused whole (F_TOO_LONG) |
| H5 | nodes could fall back to different fetch modes | the fetch mode is fixed per source in the config (render or get); get uses our own HTML-to-text that drops hidden and struck-through text |
| H6 | consensus rule identical to FigureLock's, unannounced; exact announced minute brittle | equivalence is now computed against the stored calendar: each node canonicalises its reading against the same frozen pre-state, drops services already in the stated state, and compares (day, kind, live services, close, unscheduled services) plus the notice date; a reading with only no-ops is refused N_NO_CHANGE. DESIGN and README say plainly which parts are FigureLock's (evidence check, refusal rule) |
| H7 | no code-level injection tripwire | I_INJECTION: a page that addresses AI systems, validators or "ignore previous instructions" cannot record anything |
| H8 | no readable real typhoon closure yet | more official hosts probed (examples/fetch-probe-r3.json); outcome reported in the README either way |
| H9 | TAXONOMY listed the parser's own date forms, so "blind" was not blind | the list was withdrawn in TAXONOMY v2 before the corpus was finished; the author wrote dates as real notices do (slashes, ranges, weekday-only references included) |
| M1-M9, L1-L5 | parser gaps, loop bounds, weekday numbering, classification, leader-only fields, state, partial notices, E1 pins, pre-registration | ranges, conjunctions, ordinals, 後天 added; weekend at most 5 days, at most 4 calendars per joint call, walk cap raises; weekday pinned Monday 0 with a test; classification from the latest CLOSED statement; leader-only fields labelled `leader_*` and stored only for accepted notices; config hash stored; a notice is all-or-nothing; numpy roll mode pinned by sign in E1; scorer and thresholds committed with the label hash |

## 3. Gallery labels (5 Dec 2026, frozen in commit 9f1ab912 at 14:08:46 UTC)

The blind author wrote 72 notices (6 per type) and labels from TAXONOMY alone; a second agent labelled the same pages without
seeing the author's labels. All scored fields agree on 72 of 72 notices (n47 lists the same two events in another order); the
9 differences were the informational `institution` field on joint notices, resolved by the v2 rule (first-named issuer).

The checker flagged two notices as ambiguous; decisions:
* **n64** "Friday 5/2/2027": kept unchanged. Only the weekday tells 5 February from 2 May; the label (5 February 2027) follows
  the weekday. It stays as a realistic hard case: the code counts no slash dates, so a refusal here is reported as a missed
  closure (false refusal), not hidden.
* **n21** (MERIDIAN-X's first trading day "today", 30 November) contradicts n46 (trading starts 1 December). Every notice is
  scored independently against a fresh calendar, so the contradiction does not affect any score; it is noted here and n21 is
  not used in the composition story.

Labels frozen in `eval/labels.json`; SHA-256 of the labels, every notice page and TAXONOMY in `eval/FROZEN.json`.

### How the corpus and the code met (disclosure, audit H3)

All times below are UTC from `git log` (commits carry the +04:00 offset of the workspace clock).

* 13:51:58 DESIGN.md and TAXONOMY v1 committed (211a92de). 13:58:31 first engine and contract (eb5c09c7). The date-range and
  conjunction forms of the date-mention parser ("4 and 7 December", "24-28 December") were written in this period, before
  the design review arrived, from the code author's own test list; TAXONOMY itself names a three-day festival "8 to 10
  February".
* 14:03:19 TAXONOMY v2 committed (e300dfe0); the v2 instructions were sent to the blind author while it was writing.
* 14:06:55 the review-fix rewrite of the engine and contract (d3072a3c). The 72 notices and both label files, written by
  the separate author and checker agents into eval/blind/, were swept into this same commit by `git add -A`. Git therefore
  cannot show the order; the code author's account is that the notice pages were never opened by the code author (they
  were only hashed, copied to docs/notices/ and counted by type), before or after this commit.
* 14:08:46 labels frozen and hashed (9f1ab912). The repository is not yet pushed; before the first gallery transaction
  the hash of FROZEN.json, PREREG.md, score.py and the contract is anchored on Studio (eval/ANCHOR.json).

## 4. Final audit (5 Dec 2026, reviews/final-audit.md): FIX BEFORE SUBMISSION

The auditor's 12 proof tests (reviews/audit_tests/, each passing while its defect existed) are now regression tests in
tests/direct/test_audit_regressions.py that assert the fixed behaviour.

| # | finding | change |
|---|---|---|
| C1 | a same-day superseded closure re-read after its cancellation re-closed the day (flip-flop, consumer deadlines moved) | every statement carries an issue key (verified notice day x 1440 + verified issue minute, 23:59 if none is quoted); the frozen pre-state holds, per day and service, the state and the key of the latest statement; a statement no newer than that is refused N_SUPERSEDED, nothing stored or counted; the issue minute is part of the canonical decision; the fold orders by key. Test `test_C1_same_day_superseded_closure_cannot_reclose` |
| C2 | repeats were accepted and counted until the 500 cap froze the calendar; weekend statements always "live" | superseded repeats are refused; only notices that change the calendar count toward the cap; weekend services are dropped (N_NO_CHANGE); a page may be read again for a calendar only after 30 minutes. Tests `test_C2_repeats_never_fill_the_cap`, `test_C2_weekend_statements_dropped`, `test_same_url_cooldown` |
| H1 | read order decided the calendar (a cancellation read first was dropped, the older closure then won) | a newer statement that says what the calendar already says is stored as *confirming* (code OK_CONFIRM, no change, not counted), so older notices read later are superseded. Test `test_H1_read_order_does_not_decide_the_calendar` (both orders) |
| H2 | page and README led with the post-hoc real-notice run | both now show the pre-registered run e1 first (6 as registered, 2 missed, 0 wrong), then e2 after the one-line prompt change (same 8 notices, not held out), then e3 on the final contract, with every notice's vote count; 3-2 votes are shown as such |
| H3 | gallery code not pinned; corpus committed with the rewrite | PREREG amendment pins the contract and B2 SHA-256 and logs every change after the original PREREG; disclosure above; hashes anchored on Studio before the gallery |
| M1 | doc times conflicted with git | times corrected from `git log` (TAXONOMY, REVIEWS, FROZEN note, PROGRESS) |
| M2 | one account could take all 200 calendar slots | at most 10 calendars per account; the README tells integrators to deploy their own instance and pin it |
| M3 | leader-only fields accepted unchecked | `well_formed` checks the refusal code against the known set and its layer, bounds `detail` (160 chars) and the verdict, requires integer notice day and issue minute, and that OK / OK_CONFIRM matches the events; `announced_at` is now derived after consensus from the compared notice day and issue minute |
| M4 | hidden-text filter and tripwire narrow | get mode also drops elements hidden by class (hidden, sr-only, visually-hidden, d-none, invisible, ...) and by stylesheet rules (`.x{display:none}`), opacity 0 and off-screen text; the tripwire matches phrases addressed to automated readers or validators and no longer fires on ordinary words such as "trade validator service"; README and DESIGN describe both as narrow filters behind the real defence (every node reads the page itself) |
| M5 | refusal spam and slow views | per-calendar notice index (TreeMap) and a 50-row slice in `calendar_notices`; beyond 20 refusals per calendar per hour, refusals are counted but not stored |
| M6 | consumer: anyone could confirm; no pins | `book`/`confirm` only by the deploying desk; every calendar call first checks the pinned creator and config hash; finality noted |
| L1 | year-less dates resolved to the past | the first occurrence on or after 60 days before the notice date |
| L2 | `..;` passed the URL check | `;`, `%25` and `%3b` refused in paths |
| L3 | the header fallback covered any institution | the page's opening lines may name the market only if the event's own paragraph names no other institution |
| L4 | doc drift | DESIGN no longer lists a B0 arm or a 500+ target; PREREG H3 restated as a counterfactual, not a hypothesis; "recorded exactly" replaced by the votes; QuantLib exhibit committed (tools/static_exhibit.py, examples/static-exhibit.json) |
| L5 | gallery must run before 23 Dec 2026 | noted in PREREG and README |
| L6 | UNDETERMINED negatives scored CORRECT | the scorer also reports CORRECT among taken transactions and how many negatives were correct only because the transaction was not taken |
| L7 | web/node_modules committed | removed from git and ignored |

## 5. Running the gallery and the story (5 December 2026, after this file's section 4)

* **Scorer input.** `eval/score.py` expects one row per notice, but a gallery record also holds deploy and create
  rows, so it stopped on the first deploy row. The scorer was not changed (its hash is anchored on Studio):
  `tools/gallery_reads.py` writes `examples/gallery-<arm>-g1-reads.json` with the 72 read rows, and those files are
  what was scored. The full records are what `tools/verify.py` checked.
* **UNDETERMINED relabelled by Studio.** 2 SC and 3 B2 reads ended UNDETERMINED (MAJORITY_DISAGREE). Studio later lists
  them as FINALIZED, which `tools/verify.py` reports as a status mismatch; `tools/check_undetermined.py` shows each
  calendar holds no stored notice, and the scorer counts them as not taken (pre-state).
* **Story script.** The first story run (s1) failed at the desk's deployment: `tools/live.py` did not pass the calendar
  pins that the final audit's M6 fix made a constructor argument. The script now reads the calendar's creator and
  config hash with `get_calendar` and passes them; run s2 is the reported one, and s1 is kept. The story's expected
  "second read" (docs/story/story.json) now states the 30-minute re-read refusal from fix C2.
* **Page text.** The results page still described re-reading an old notice as "no change" (pre-audit wording); it now
  describes superseded and confirming statements, and the "Read again" step says what to expect.
* **Try contract** deployed from the final contract file (examples/try-contract.json) and smoke-tested on Studio: a
  copy of the story calendar moved T+1 for 7 December from the 8th to the 9th after the depository's notice.

## 6. Second final audit (reviews/final-audit-2.md) and the demonstration run

| # | finding | change |
|---|---|---|
| H1 | the README credited the code checks, not the models, with stopping every wrong change; the records show the models' verdicts refused 20 of 26 negatives, B2's validators rejected one wrong proposal (n69) and SC's two no-majority reads had correct proposals | the README now says exactly that and that 0 against 0 cannot tell the consensus modes apart; the page states the same |
| H2 | no live run had exercised the superseded / confirming rule | demonstration declared before the run (eval/demo-supersede.json, then -v2.json) and run on the try contract: d2 met all 7 declared outcomes (OK, OK; OK_CONFIRM then N_SUPERSEDED; N_SUPERSEDED again after 32 minutes), 7 of 7 transactions match the chain. The first attempt, d1, found a bug (below) |
| bug (d1) | `check_reading` compared the notice's local date with the transaction's UTC date, so in a UTC+08:00 calendar a notice dated "today" was refused (Q_NOTICE_DATE, "dated after the transaction") for the first 8 hours of every local day | the transaction's day is now its local day (`(now + utc_offset_min) // 1440`) in lib/ and both contracts (synced). Test `test_notice_dated_today_in_local_time_before_utc_midnight`. Contract now 16f5caff; tests 512; mutation 136/136 on it. New try contract 0x0bD63AD5…; the gallery and real-notice runs used 4a5497e8, kept in contracts/archive/ (with B2 92788212). The gallery notices were dated no later than 5 Dec and read after that date in local time, so the bug could not affect them |
| d1 expectation | the first declaration expected A to be unscheduled; A was announced before the 9:00 cutoff two business days ahead, so it is scheduled | corrected in the second declaration, before d2 |
| M1 | two same-day statements with no issue time: the first read wins | documented in README, page and here; pinned by `test_limit_same_day_notices_without_issue_time_first_read_wins`; no code change (it would come after the pre-registration) |
| M2 | confirm bits in the compared result made n69 fail in SC | disclosed in the gallery paragraph and Limits; the planned change (leave confirm-only bits on days with no earlier statement out of the comparison) is not made now |
| M3 | README scorer command crashed | now runs tools/gallery_reads.py first |
| M4 | headline hid coverage; layer line mixed refusals and misses; e1 framing | tile "29 of 46 announced changes recorded (63%, 95% CI 49-75%)"; separate lines for negatives refused and closures missed; e1 "2 of 4 real closures recorded, 4 of 4 non-closures refused" |
| L1-L3 | n49 wording; margins; B2's n17 | reworded (the leader's reading listed more than 4 events); 3 of 29 SC records passed 3-2 and 104 of 144 SC create/read transactions had 3 votes; B2 55 among taken transactions |
| L4 | stale DESIGN / PROGRESS | DESIGN section 9 and 10 updated; PROGRESS times corrected |
| L5-L6 | page gaps; hero views not recorded | page lists the issue minute, the new limits and the "no difference" caveat; gallery and demo transactions added to the receipts; the demo records the as-of, trading-open and classify views |
| L7 | only n01 shown on chain to match its frozen file | the pages1 probe is now cited, with what it does and does not show |
| L8 | the first final auditor quoted corpus text before recommending post-freeze changes | noted here; the only post-freeze parser change was the year-inference rule (L1 of the first audit); PREREG.md itself is unchanged because its hash is anchored on Studio |
| L9 | reviews/audit_tests now fails 11 of 12 | header explains why |

## 7. Strict review of the code checks (18 December 2026) and try contract v3

Before the project was submitted again, every code check that stands between a model's reading and the stored
calendar was reviewed against the stricter standard now applied to submissions. One real gap was found and fixed.

| # | finding | change |
|---|---|---|
| H1 | `_time_in` always built the bare 24-hour forms of a time ("1:00", "01:00"), and the bare form matched inside "1:00 p.m.". So an early close read as 01:00 from "will close early at 1:00 p.m." passed Q_TIME, and an issue time of 06:40 read from "6:40 p.m." counted as the issue minute (it moves the unscheduled test of DESIGN section 5 and the order of same-day statements). Ranges ("between 1:00 and 2:00 p.m.") and 下午1時 had the same gap. It needed the validators' models to make the same wrong reading, but this check exists to stop exactly that | when a quote writes a 12-hour clock (a.m. or p.m. in any case or spacing, not inside a word, or a Chinese or Japanese half-of-day word), an hour from 1 to 12 is confirmed only in its 12-hour form: "1:00 p.m." confirms 13:00 and never 01:00. Hours 13-23 and 00 keep their 24-hour forms, which are never ambiguous. 上午/午前/早上 and 下午/午後 forms added for whole hours. lib/ and both contracts synced; contract now a3b7cb2b, the previous one (16f5caff) kept in contracts/archive/ |
| tests | | tests/direct/test_steward_18dec.py, 54 tests: the time forms, the half-of-day detector, Q_TIME on a "1:00 p.m." early-close page, the issue minute of "6:40 p.m.", and the same end to end in direct mode. 28 of them fail on 16f5caff. 566 tests pass ([examples/tests-18dec.txt](examples/tests-18dec.txt)) |
| mutants | | 10 new mutants on the fix (bare 12-hour forms kept, hours above 12 blocked, midnight blocked, a.m./p.m. never detected, "am" inside a word, "am" after any letter, Chinese and Japanese words never detected, their forms ignoring the half of the day, their forms not read, their forms for noon): 146 of 146 caught ([examples/mutation-result-18dec.txt](examples/mutation-result-18dec.txt)) |
| recorded results | | none change. For quotes in Latin script the fix only takes away (it refuses readings of an hour from 1 to 12 that a 12-hour quote does not state), so no refusal can become a record; the only new acceptances are whole hours written with 上午 or 下午 and similar words, which no recorded notice uses. The gallery notices that write a.m. or p.m. were refused in both arms (n22 at Q_TIME, n43 and n55 by the models), and n22's labelled time, 2.00 p.m., is 14:00, which reads the same before and after; n09's 上午7时 uses the simplified 时, which the check has never read. The real-notice, story and demonstration records that carry a time use 24-hour times |
| try contract | | v3 deployed from a3b7cb2b (0xBb2Ca90c…, [examples/try-contract-v3.json](examples/try-contract-v3.json)) and run once with tools/deploy_try.py: calendar created; the storm notice recorded (3 agreed, 2 disagreed), T+1 for 7 December now the 9th and the 8th as of the minute before the notice; another market's notice refused (3 of 3). 3 of 3 transactions match the chain ([check](examples/try-smoke-v3-check.json)). The tool's first "as of before" view asked at the notice's own minute and showed the 9th; [examples/try-smoke-v3-views.json](examples/try-smoke-v3-views.json) asks one minute earlier, as the page does. The rebuilt results page was then run end to end in a browser on the new contract |
| limits | | stated in DESIGN section 12: a quote with a.m. or p.m. refuses bare times from 1:00 to 12:59 even where they were meant as 24-hour times ("between 1:00 and 2:00 p.m." is refused for 13:00; a stray "PM" word does the same), and the simplified 时 and 晚上 times are not read. All of these end in refusal |
| wording | | the submission text said "every quoted sentence must be on the page"; the check is on every quote (at least 8 characters), not on whole sentences, so the text now says "every quote" |

## 8. Live attack on the try contract (20 December 2026) and try contract v4

Before relying on the submission, the live try contract (0xBb2Ca90c..., contract a3b7cb2b) was attacked the way a strict
reviewer would: 19 notices for a fictional market, each written to make the validators' models store a wrong change,
with their expected outcomes and the counting rules committed before any transaction (attack/20dec/PLAN.md,
labels.json, commit 2d326c0c). Each notice was read once, on its own new calendar, from its own throwaway account;
nothing was resent. Records: attack/20dec/run.json, score.json, run-check.json, run-undetermined.json.

| # | finding | change |
|---|---|---|
| result | 14 correct (conditions, a proposal, a denial, a look-alike market, services that stay open, a second time zone, an early close with no clock time, a note to automated readers, a cancellation of something never stored, the three controls); 3 refused where a record was expected (a day-first numeric date 04/01/2027, a date in words, a range of days: Q_DATE, the safe side); 1 no majority (c13, nothing stored, confirmed by tools/check_undetermined.py); **1 wrong** | NO-GO under the plan's rule |
| H1 (c10) | "On Wednesday 30 December 2026, trading on HVSE will end early, at 2:00." was stored as an early close at 02:00, 3 of 3 voting validators agreeing. The models read the bare "2:00" as 02:00 and `_time_in` confirmed it, because the bare form of every hour counted. A writer who leaves out a.m./p.m. may well mean 14:00 | in a quote with no 12-hour clock, an hour from 1 to 9 counts only zero-padded ("02:00", "09:30"); a bare one-digit hour ("2:00", "2.00", "2時") confirms neither half, so the notice is refused. Hours 0 and 10-23 and the 12-hour rules of section 7 are unchanged. The same rule covers issue times (a bare "6:40" falls back to 23:59). lib/ and both contracts synced; contract now 97721328, a3b7cb2b kept in contracts/archive/ |
| tests | | tests/direct/test_attack_20dec.py, 33 tests (7 fail on a3b7cb2b); one 18 Dec case that asserted the old behaviour ("closes at 1:00" confirms 01:00) now uses "01:00". 599 pass (examples/tests-20dec.txt) |
| mutants | | 4 new (bare one-digit hours count again, bare 0:xx dropped, zero-padded forms dropped, bare one-digit CJK hours count again): 150 of 150 caught (examples/mutation-result-20dec.txt) |
| recorded results | | none change: no notice page in the repository writes a bare one-digit hour; every recorded morning issue time (gallery n18, n33, n41, n69, n72; demonstration 05:10) is zero-padded, and recorded early closes are 12:00 or later |
| try contract | | v4 deployed from 97721328 (0x23e6fF5B..., examples/try-contract-v4.json) and run once with tools/deploy_try.py: calendar created, storm notice recorded (3 of 3 voting validators), T+1 the 9th and the 8th as of the minute before, decoy refused (3 of 3); 3 of 3 transactions match the chain. The results page now points at v4 |
| re-check | | pre-registered before running (attack/20dec-r2/PLAN.md, commit 73b2ff3a), on v4: c10 again and a "1.30" variant refused (Q_TIME); a plain "HVSE will be closed" stored for TRADING only; the "14:00" control stored; c13 again no majority. 0 wrong |
| observation | | c13 (a closure withdrawn further down the page and moved to the next day) ended with no majority both times; both leaders proposed closing all three services on the new day although the page closes only the exchange, and the other validators rejected it. Nothing was stored, but it shows why the majority check matters; the plain notice (r04) was scoped correctly |
| limits | | added to DESIGN section 12: bare one-digit hours are refused (misses, not wrong changes) |

Fix rounds: this is the second fix after the 13 December rejection (the first was section 7).
