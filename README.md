# Settlement Calendar

**A business-day calendar other contracts call. Its closures change only when GenLayer validators agree on what an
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
  while settlement and Fedwire stayed open and SIFMA recommended an early close for bonds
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
  the window, at most one statement per day and service, and a tripwire that refuses pages addressing AI systems or
  validators.
* **Agreement is computed against the stored calendar.** Before the reading, the contract freezes the calendar's current
  state; every node judges the notice against it, drops the services already in the stated state, and flags each closure
  scheduled or unscheduled from that state. A recording needs every node's net change (day, kind, services, close time,
  unscheduled services, notice date) to be identical; any refusal agrees with any refusal. Re-reading an old notice is
  "no change"; a leader that invents a quote or misreads the scope is rejected. The evidence check and the refusal rule
  follow our FigureLock contract; equivalence against the stored state is new here.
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

Pin the calendar's creator and `config_sha256` (from `get_calendar`), since ids are first come, first served, and wait
for finality before acting on a newly recorded closure.

## Evidence

<!-- RESULTS:BEGIN -->
* **Real official notices, read live on Studio** (pre-registered and hashed in
  [eval/real-notices.json](eval/real-notices.json) before the first run): 8 pages from ICE/NYSE, SIFMA, the New York Fed,
  the Bank of England, GOV.UK, Taiwan's central bank (a Chinese-language typhoon notice) and two TWSE rules pages.
  **Final code (run e2): 8 of 8 as registered, 0 wrong.** Recorded exactly: the NYSE Carter closure (trading, 9 Jan 2025,
  scheduled), SIFMA's early close at 14:00 for bonds that day, the Bank of England notice (payments closed 19 Sep 2022) and
  the GOV.UK bank holiday (19 Sep 2022). Refused, as registered: the New York Fed "no planned change", the Taiwan
  cheque-relief notice and both rules pages. Records: [examples/real-e2.json](examples/real-e2.json), scored
  [examples/real-e2-score.json](examples/real-e2-score.json), re-checked on chain 24/24
  [examples/real-e2-check.json](examples/real-e2-check.json). The first run on the previous code (e1) gave 6 as
  registered, 2 missed, 0 wrong: SIFMA was refused because the leader's market quote did not contain "SIFMA", and the
  leader read GOV.UK as not a closure (two of five validators disagreed). After e1 the prompt was changed in one line (the
  market quote must contain one of the calendar's names); everything else is unchanged. Both runs are kept
  ([real-e1](examples/real-e1.json), [score](examples/real-e1-score.json), [check](examples/real-e1-check.json)). The
  gallery below ran only on the final code. No official Taiwan typhoon *closure* page was readable from Studio
  ([probe r2](examples/fetch-probe-r2.json), [r3](examples/fetch-probe-r3.json)), so Taiwan stays a static exhibit.
* **Blind trap gallery:** 72 fictional notices (12 kinds x 6) written by a separate agent from
  [eval/TAXONOMY.md](eval/TAXONOMY.md) without seeing the prompt or the code, labelled independently by a second agent
  (72/72 agreement on every scored field), frozen and hashed ([eval/FROZEN.json](eval/FROZEN.json)); scorer and
  hypotheses committed first ([eval/PREREG.md](eval/PREREG.md)). Studio runs pending.
* **Date engine:** 100,000 random cases, 163,634 checks against QuantLib 1.44 and numpy (random holiday sets and the real
  NYSE, TARGET, UK and Taiwan calendars, joint calendars, four rolling conventions, T+n, business days between): **0
  mismatches** ([examples/crosscheck.json](examples/crosscheck.json)). The claim covers arithmetic on fixed holiday sets.
* **Tests:** direct-mode tests with genlayer-test (lying leaders, invented quotes, validators that see a changed page or
  read it differently, injected and hidden text, every refusal path, the as-of fold, the cross-contract consumer), and
  a mutation run ([examples/mutation-result.txt](examples/mutation-result.txt)).
<!-- RESULTS:END -->

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt QuantLib==1.44 numpy
.venv/bin/python -m pytest -q                    # direct-mode tests
.venv/bin/python tools/crosscheck.py 100000      # E1: engine vs QuantLib and numpy
.venv/bin/python tools/mutate.py --jobs 4        # mutation check
# Studio (genlayer-py 0.19.2 in its own venv; throwaway accounts, test GEN):
LIVE_KEY_DIR=~/keys python tools/live.py real e1 && python tools/verify.py examples/real-e1.json
LIVE_KEY_DIR=~/keys python tools/live.py gallery sc g1 && python eval/score.py examples/gallery-sc-g1.json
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
* Refusal reasons stored on chain are the leader's; validators do not report theirs.
* The scheduled/unscheduled flag uses the calendar as it stood before the notice, as stored when it was read.
* Notices the model reads poorly end refused, not guessed. Studio is a test network.

Licence: MIT.
