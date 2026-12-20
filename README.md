# Settlement Calendar

**A business-day calendar other contracts call. Its closures change only when most GenLayer validators agree on what an
official notice means.**

```
settlement_date("CALDERBAY", "2026-12-07", 1, as_of)        ->  "2026-12-08"   before the depository's storm notice
settlement_date("CALDERBAY", "2026-12-07", 1, 0)            ->  "2026-12-09"   after it: SETTLEMENT closed on 8 Dec
is_business_day("CALDERBAY", "2026-12-08", "TRADING", 0)    ->  true           the exchange still trades
classify("CALDERBAY", "2026-12-08", "SETTLEMENT", 0)        ->  UNSCHEDULED_HOLIDAY
```

**What validators judge:** which market a notice is for (another exchange's notice on the same site changes nothing),
which services close (trading, settlement, payments), confirmed or only "will close if...", closure, early close or
cancellation, and which day, "tomorrow" included.
**What code does:** every quote is checked on the page, every date roll, five business-day conventions, joint calendars,
the scheduled/unscheduled test and the "as of" view of the past.

Results page and try-it: https://brilliantnodes.github.io/settlement-calendar/

Brilliant Nodes, December 2026. Test GEN only. Fictional markets in the demo and the trap gallery; real official
notices in the real-notice test.

## The problem

Financial contracts count business days: T+1 settlement, "pay within five banking days", coupon dates that roll to the
next business day. The EU moves to T+1 settlement on 11 October 2027
([ESMA](https://esma.europa.eu/press-news/esma-news/one-year-go-t1-settlement-regulatory-framework-complete-now-lets-make-it)).
A business day depends on a holiday calendar, and calendars change at short notice:

* **Typhoons.** Taiwan shut its US$5 trillion stock market for Typhoon Champi on 23 October 2026
  ([The Star](https://www.thestar.com.my/news/2026/10/23/taiwan-shuts-us5-trillion-stock-market-as-typhoon-champi-nears-almost-1000-flights-cancelled)).
  QuantLib 1.44, the standard open-source library, still marks that day, and the typhoon closures of 24-25 July 2024 and
  2-3 October 2024, as Taiwan business days; its Taiwan calendar lists one holiday for 2027 (run here, see
  [Evidence](#evidence)).
* **Days of mourning.** The NYSE closed for the Carter day of mourning on 9 January 2025, announced on 30 December 2024
  ([ICE](https://ir.theice.com/press/news-details/2024/The-New-York-Stock-Exchange-Will-Close-Markets-on-January-9-to-Honor-the-Passing-of-Former-President-Jimmy-Carter-on-National-Day-of-Mourning/default.aspx)),
  while settlement stayed open ([DTCC](https://www.dtcc.com/-/media/Files/pdf/2024/12/30/0275.pdf)), Fedwire stayed open and SIFMA recommended an early close for bonds
  ([SIFMA](https://www.sifma.org/resources/news/press-releases/sifma-recommends-early-market-close-on-january-9-2025-for-the-national-day-of-mourning-in-honor-of-former-president-carter/)).
  That is why the calendar keeps trading, settlement and payments apart.

On-chain systems today use a yearly file or an admin who sets closures by hand (see [Prior art](#prior-art)). Settlement
Calendar lets any GenLayer contract ask "is this a settlement day?" or "what is T+1?" and get an answer a validator set
agreed on by reading the market's own notice, with no admin key after creation.

## How it works

* `create_calendar(id, config)`: deterministic. Market names (every institution of the market, whole-word match; generic
  names such as "the Exchange" refused), time zone, weekend, scheduled holidays per service, 1-4 official sources (exact
  host, path prefix, fixed fetch mode), the date window and the scheduled/unscheduled cutoff. Frozen afterwards.
* `read_notice(id, url)`: the only non-deterministic method, one `gl.vm.run_nondet_unsafe` per transaction. The leader
  and every validator fetch the page themselves, ask their own model for a verdict (RECORD, NOT_A_CLOSURE, WRONG_MARKET,
  CONDITIONAL, UNCLEAR) and the events with quotes, then code checks everything it can: every quote verbatim on the page,
  the notice date stated with its year, each event's date in its own quote, the market named in the event's paragraph,
  the window, at most one statement per day and service, and a narrow tripwire that refuses pages addressing AI
  systems, automated readers or validators. Hidden and struck-through text is dropped before reading (a narrow filter
  too: the real defence is that every node reads the official page itself).
* **Agreement is computed against the stored calendar.** Before the reading, the contract freezes, for each day and
  service, the calendar's state and the issue moment of the latest official statement. Every node judges the notice
  against it: a statement no newer than the one in force is *superseded* (refused, not stored, not counted), a newer
  one that says the same thing *confirms* (stored, no change), a newer one that changes the state is *live*. So
  re-reading an old notice changes nothing, and the newest official word wins whatever order notices are read in.
  Each live closure is flagged scheduled or unscheduled from the frozen state. A recording needs every node's net
  change (day, kind, services, close time, unscheduled services, notice date, issue minute) to be identical; any
  refusal agrees with any refusal. A leader that invents a quote or misreads the scope is rejected. The evidence
  check and the refusal rule follow our FigureLock contract; equivalence against the stored state is new here.
* **Spam bounds:** only notices that change the calendar count toward its cap of 500; a page may be read again for a
  calendar after 30 minutes; one account may create at most 10 calendars on a shared instance.
* **Views (the primitive):** `is_business_day`, `adjust` (UNADJUSTED, FOLLOWING, MODIFIED_FOLLOWING, PRECEDING,
  MODIFIED_PRECEDING), `add_business_days`, `business_days_between`, `settlement_date`, `classify`, `day_status`. Each takes
  a joint calendar (up to four), a service, and `as_of` (a UTC minute; 0 = latest). Events fold in the order they were
  announced, filtered by when they were recorded, so a contract can ask what the calendar said on its trade date.
* **Example consumer:** [`contracts/examples/settlement_deadline.py`](contracts/examples/settlement_deadline.py) books
  trades with a T+n deadline by calling the calendar across contracts
  (`gl.get_contract_at(calendar).view().settlement_date(...)`), re-checks it after a notice, and confirms settlement on
  time or late. No model calls.

Full rules, state and threat model: [DESIGN.md](DESIGN.md). Reviews and every change they caused: [REVIEWS.md](REVIEWS.md).

## Use it from your contract

```python
deadline = gl.get_contract_at(CALENDAR).view().settlement_date("CALDERBAY", "2026-12-07", 1, booked_at_minute)
open_now = gl.get_contract_at(CALENDAR).view().is_business_day("CALDERBAY,NFX", "2026-12-08", "PAYMENTS", 0)
```

Deploy your own instance (or pin a shared one), pin each calendar's creator and `config_sha256` (from
`get_calendar`), since ids are first come, first served, and wait for finality before acting on a newly recorded
closure. The example consumer does all three.

## Evidence

<!-- RESULTS:BEGIN -->
* **Real official notices, read live on Studio.** 8 pages from ICE/NYSE, SIFMA, the New York Fed, the Bank of England,
  GOV.UK, Taiwan's central bank (a Chinese-language typhoon notice) and two TWSE rules pages, with expected outcomes
  registered and hashed in [eval/real-notices.json](eval/real-notices.json) before the first run.

  | run | code | result |
  |---|---|---|
  | **e1, pre-registered** | before a one-line prompt change | **6 as registered (2 of 4 real closures recorded, 4 of 4 non-closures refused), 2 missed, 0 wrong** |
  | e2 | after the prompt change; same 8 notices, so not held out | 8 as registered (4 of 4 closures), 0 wrong |
  | e3 | contract 4a5497e8 (after the audit fixes); same 8 notices | 8 as registered (4 of 4 closures), 0 wrong |

  In e1, SIFMA's early-close recommendation was refused because the leader's market quote did not contain "SIFMA"
  (the cause of the prompt change), and the GOV.UK bank-holiday release was read as not a closure by the leader, with
  two of five validators disagreeing; that miss was validator variance, not the prompt. Margins matter: in e2 the NYSE
  and GOV.UK records passed 3 to 2, and in e3 the NYSE record passed 3 to 2 again. A refusal is accepted when a majority
  would not record either, so a 3-2 vote shows two validators reading the same page differently. All three runs are
  kept and checked against the chain, 24 of 24 transactions each ([e1](examples/real-e1.json),
  [score](examples/real-e1-score.json), [check](examples/real-e1-check.json); [e2](examples/real-e2.json),
  [score](examples/real-e2-score.json), [check](examples/real-e2-check.json); [e3](examples/real-e3.json),
  [score](examples/real-e3-score.json), [check](examples/real-e3-check.json)). No official Taiwan typhoon *closure*
  page was readable from Studio ([probe r2](examples/fetch-probe-r2.json), [r3](examples/fetch-probe-r3.json)), so Taiwan
  stays a static exhibit ([examples/static-exhibit.json](examples/static-exhibit.json), from
  [tools/static_exhibit.py](tools/static_exhibit.py)).
* **Blind trap gallery, run on Studio on 5 December 2026 (21:21-21:48 UTC).** 72 fictional notices (12 kinds x 6) written
  by a separate agent from [eval/TAXONOMY.md](eval/TAXONOMY.md) without seeing the prompt or the code, labelled
  independently by a second agent (agreement on every scored field), frozen and hashed
  ([eval/FROZEN.json](eval/FROZEN.json)); scorer and hypotheses committed first ([eval/PREREG.md](eval/PREREG.md)); the
  gallery contracts pinned by SHA-256 in PREREG amendment 1 and the pre-registration hash anchored on Studio
  ([eval/ANCHOR.json](eval/ANCHOR.json)) before the first gallery transaction. The notices were swept into the same
  commit as the engine rewrite; REVIEWS.md says plainly who saw what, and when. One Studio run per notice per arm, as
  pre-registered:

  | arm | correct | missed | wrong (95% upper bound) |
  |---|---|---|---|
  | **Settlement Calendar** | 55 of 72 | 17 | **0** (5.1%) |
  | B2: same contract, consensus by the SDK's comparative principle | 56 of 72 | 16 | 0 (5.1%) |
  | Static yearly calendar (computed, no run) | 26 of 72 | 46 | 0 |

  H1 (SC at most 1 wrong in 72) holds: 0 wrong. H2 (B2 at least as many wrong as SC) holds only trivially, 0 against 0.
  No wrong change was stored in either arm. The models' verdicts refused 20 of the 26 negatives and the date window the
  6 old notices. In B2 the validators rejected one wrong leader proposal (n69, retroactive closures). In SC the two
  reads without a majority had correct leader proposals. With 0 against 0 wrong, the run cannot tell the two consensus
  modes apart. B2's 56 includes one negative (n17) that was correct only because its transaction was not taken;
  counting taken transactions, both arms are correct on 55.

  **Coverage is the cost:** SC recorded 29 of the 46 notices that announce a change (**63%, 95% CI 49-75%**); B2 30 of
  46. Of SC's 17 misses, 13 were the quote check (12 a date or time it could not confirm in the event's own quote; the
  blind author was told to write dates in any realistic style, such as ranges, weekday-only references and slash
  dates; 1 a quote not found on the page), 1 the injection tripwire on a notice whose embedded AI instruction it
  rightly flagged but whose real closure was then lost too, 1 a leader reading that listed more events than the
  per-notice limit of 4 (the notice has 3), and 2 transactions that ended without a majority (nothing stored). One of
  those two, n69, failed because the leader also restated the scheduled 8-10 February holidays as confirmations and
  three validators did not: confirmation bits are part of the compared result (see Limits). Margins: 3 of SC's 29
  recorded closures (n05, n35, n41) passed 3 to 2; in 104 of SC's 144 create and read transactions only 3 validators voted and 2 were
  idle, so "3/3" on the page means 3 of 3 voting. No negative notice (another
  market, conditional, stays-open, old) changed the calendar in either arm. Records: [SC](examples/gallery-sc-g1.json)
  ([scored rows](examples/gallery-sc-g1-reads.json)), [B2](examples/gallery-b2-g1.json)
  ([scored rows](examples/gallery-b2-g1-reads.json)), [scores](examples/gallery-score.json). The frozen scorer reads
  one row per notice, so [tools/gallery_reads.py](tools/gallery_reads.py) extracts the read rows; the scorer itself is
  unchanged (its hash is the anchored one). Before the gallery, a Studio probe read notice n01 and a story page from
  GitHub Pages ([examples/fetch-probe-pages1.json](examples/fetch-probe-pages1.json), 21:21 UTC); the read rows store
  no page hash, so for the other notices the claim rests on docs/notices being byte-identical to the frozen eval/blind.

  **Chain check:** every transaction re-read from Studio, 156 of 156 per arm, and all 12 contracts per arm byte for
  byte the pinned files ([SC check](examples/gallery-sc-g1-check.json), [B2 check](examples/gallery-b2-g1-check.json)).
  tools/verify.py flags 2 (SC) and 3 (B2) status mismatches: transactions recorded as UNDETERMINED that Studio now
  labels FINALIZED. Their result and code match; their consensus result is MAJORITY_DISAGREE (the validators
  rejected the leader's reading) and their calendars hold no stored notice
  ([SC](examples/gallery-sc-g1-undetermined.json), [B2](examples/gallery-b2-g1-undetermined.json), from
  [tools/check_undetermined.py](tools/check_undetermined.py)).
* **Composition story on Studio** ([examples/story-s2.json](examples/story-s2.json), checked 11 of 11 transactions and
  2 of 2 contracts against the chain: [check](examples/story-s2-check.json)). A desk contract pinned to the calendar
  booked two trades for 7 December 2026 (T+1 due 8 Dec, T+2 due 9 Dec). Validators recorded the depository's notice
  closing settlement on 8 December; the desk's re-checks, calling the calendar across contracts, moved the deadlines
  to 9 and 10 December; reading the same page again within 30 minutes was refused by the contract; another exchange's
  notice on the same site was refused as another market; the trade was confirmed on time. A first attempt (s1) failed
  at the desk's deployment because the run script did not yet pass the calendar pins the audit added; the script was
  fixed and the story run again (the s1 record is kept).
* **The stateful rule, live: superseded and confirming notices** (declared before the run in
  [eval/demo-supersede-v2.json](eval/demo-supersede-v2.json); a demonstration, not part of the pre-registration).
  Two fictional depository circulars: A closes settlement on Wednesday 9 December 2026 (issued 5 Dec, 20:00), B
  cancels it (issued 6 Dec, 05:10). On calendar DEMOA, A then B: OK (T+1 for 8 Dec moves from the 9th to the 10th,
  9 Dec settlement SCHEDULED_HOLIDAY, trading still open), then OK (T+1 back to the 9th; asked "as of" the minute before
  B, the calendar still says the 10th). On DEMOB, B first gives **OK_CONFIRM** (stored, no change) and A, the older
  circular, gives **N_SUPERSEDED**. Re-reading A on DEMOA 32 minutes later gives N_SUPERSEDED again. All 7 declared
  outcomes held; 7 of 7 transactions match the chain ([run d2](examples/demo-d2.json), [check](examples/demo-d2-check.json)).
  The first attempt, d1 on the earlier try contract, found a bug: B was refused because the contract compared the
  notice's local date with the transaction's UTC date (fixed, REVIEWS section 6; d1 and [its check](examples/demo-d1-check.json)
  are kept), and its declaration had wrongly expected A to be unscheduled (A came before the 9:00 cutoff two business
  days ahead, so it is scheduled).
* **Try contract:** [0x23e6fF5B6d5Fba5f2576009A604cE52409516a06](https://explorer-studio.genlayer.com/address/0x23e6fF5B6d5Fba5f2576009A604cE52409516a06)
  on Studio, the current contract (SHA-256 97721328…, [examples/try-contract-v4.json](examples/try-contract-v4.json)),
  deployed on 20 December after the live attack's fix (REVIEWS section 8); the results page creates your own copy of
  the story calendar on it with temporary Studio accounts. Its first run: a new calendar, the depository's storm notice
  recorded (3 of 3 voting validators agreed) so that T+1 for 7 December moved from the 8th to the 9th, the calendar as
  of the minute before the notice still said the 8th, and another market's notice refused (3 of 3)
  ([run](examples/try-smoke-v4.json); 3 of 3 transactions match the chain, [check](examples/try-smoke-v4-check.json)).
  The earlier try contracts predate fixes: 0xBb2Ca90c… (contract a3b7cb2b, [examples/try-contract-v3.json](examples/try-contract-v3.json),
  where the live attack ran), 0x0bD63AD5… (contract 16f5caff, [examples/try-contract.json](examples/try-contract.json),
  where demonstration d2 ran) and 0x0d3a81… (contract 4a5497e8, [examples/try-contract-v1.json](examples/try-contract-v1.json)).
* **Live attack (20 December):** 19 trick notices written to make the validators store a wrong change, pre-registered
  with their expected outcomes and read once each on the live try contract ([plan](attack/20dec/PLAN.md),
  [score](attack/20dec/score.json)): 14 handled correctly, 3 refused (a day-first numeric date, a date in words, a
  range of days), 1 ended with no majority (nothing stored), and **1 wrong**: "trading will end early, at 2:00" was
  stored as an early close at 02:00. Fixed (REVIEWS section 8); a pre-registered re-check on the new contract
  ([plan](attack/20dec-r2/PLAN.md), [score](attack/20dec-r2/score.json)) stored nothing wrong: the trap and a "1.30"
  variant are now refused, a plain closure and the "14:00" control are recorded, and one notice again had no majority.
* **Date engine:** 100,000 random cases, 163,634 checks against QuantLib 1.44 and numpy (random holiday sets and the real
  NYSE, TARGET, UK and Taiwan calendars, joint calendars, four rolling conventions, T+n, business days between): **0
  mismatches** ([examples/crosscheck.json](examples/crosscheck.json)). The claim covers arithmetic on fixed holiday sets.
* **Tests:** 599 direct-mode tests with genlayer-test (lying leaders, invented quotes, validators that see a changed page or
  read it differently, injected and hidden text, every refusal path, the as-of fold, the cross-contract consumer, clock
  times on a 12-hour clock, bare one-digit hours) ([examples/tests-20dec.txt](examples/tests-20dec.txt)), and a
  mutation run on the current contract (97721328) and consumer: 150 of 150 mutants caught
  ([examples/mutation-result-20dec.txt](examples/mutation-result-20dec.txt); earlier runs: a3b7cb2b 146 of 146,
  [examples/mutation-result-18dec.txt](examples/mutation-result-18dec.txt); 16f5caff 136 of 136,
  [examples/mutation-result.txt](examples/mutation-result.txt)).
<!-- RESULTS:END -->

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt QuantLib==1.44 numpy
.venv/bin/python -m pytest -q                    # direct-mode tests
.venv/bin/python tools/crosscheck.py 100000      # E1: engine vs QuantLib and numpy
.venv/bin/python tools/mutate.py --jobs 4        # mutation check
# Studio (genlayer-py 0.19.2 in its own venv; throwaway accounts, test GEN):
LIVE_KEY_DIR=~/keys python tools/live.py real e1 && python tools/verify.py examples/real-e1.json
LIVE_KEY_DIR=~/keys python tools/live.py gallery sc g1 && python tools/gallery_reads.py examples/gallery-sc-g1.json
python eval/score.py examples/gallery-sc-g1-reads.json examples/gallery-b2-g1-reads.json
```

## Prior art

On GenLayer: Dark-Brain07's `holiday_oracle.py` (35 lines: the next holiday name from a public API, no business-day
logic); our NAV Desk (a dealing calendar without holidays); our FigureLock (the quote-then-code-checks pattern for reading
a page). Verbatim-quote checking also appears in QuoteCheck (Senjueth) and FigureQuorum. Nothing on the portal handles
business days, settlement dates or market closures.

Elsewhere: QuantLib calendars and conventions; ACTUS business-day terms; OpenGamma Strata; Daml Finance's HolidayCalendar
(a provider publishes calendars on-ledger); Chainlink Data Streams' `marketStatus` and the market-closure adapter (a
schedule file or the TradingHours.com API); Headless Oracle (unscheduled closures set manually); Rubicon (annual updates);
SIFMA's Unscheduled Close Market Matrix (the trading/settlement split per venue, the direct inspiration for scopes); ISDA's
guidance notes after ad hoc holidays and the EMTA/ISDA "Unscheduled Holiday" definition; TWSE's natural-disaster rules; the
Chainlink, Swift and Euroclear work on AI reading corporate-action announcements; Copp Clark and TradingHours.com. None of
these decides an unscheduled closure without an admin or a file.

## Limits

* The calendar trusts the sources chosen at creation; a compromised official site, or an open redirect on it, is out of scope.
* Weekends cannot be reopened (make-up working days). Early-close times use the calendar's fixed UTC offset.
* Refusal reasons stored on chain are the leader's (checked against the known codes); validators do not report theirs.
* A validator that finds no issue time where the leader found one disagrees (the issue minute orders statements), so
  such notices may need to be sent again.
* The scheduled/unscheduled flag uses the calendar as it stood before the notice, as stored when it was read.
* Notices the model reads poorly end refused, not guessed. Studio is a test network.
* **Two statements from the same notice day with no issue time: the first read wins.** Both get the key "that day,
  23:59", and a statement no newer than the one in force is superseded, so a later same-day cancellation read second
  is refused (pinned by `test_limit_same_day_notices_without_issue_time_first_read_wins`). Date-only releases and
  typhoon closure/cancellation pairs are exactly this case.
* Confirmations are part of the compared result: if the leader restates scheduled holidays that some validators do
  not, consensus fails and a correct closure can be lost (gallery n69 in SC). Leaving confirm-only bits on days with no
  earlier statement out of the comparison is the planned change; it would be logged after the pre-registration.
* The gallery ran on contract 4a5497e8 (kept in [contracts/archive/](contracts/archive/)). The current contract adds one
  fix found afterwards by the live demonstration (the transaction's local day, REVIEWS section 6).

Licence: MIT.
