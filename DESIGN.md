# Settlement Calendar: design

Brilliant Nodes, December 2026. A reusable GenLayer Intelligent Contract. Test GEN only.

## 1. What it is, in one screen

A business-day primitive that other contracts call:

```
settlement_date("PMX", "2026-12-03", 1, as_of)   ->  "2026-12-07"
is_business_day("PMX,CALDERPAY", "2026-12-04", "SETTLEMENT", as_of)  ->  false
classify("PMX", "2026-12-04", 0)  ->  UNSCHEDULED_HOLIDAY
```

Its calendar changes only when GenLayer validators agree on what an official notice means:

* **which market** the notice is about (another market's notice on the same site changes nothing),
* **which services close**: trading, settlement, payments (one bit each),
* **confirmed or conditional** ("will close if the mayor announces before 10:00" changes nothing),
* **closure, early close or cancellation** (a cancellation reopens only the services it names),
* **which day**, including "tomorrow" in a notice dated the evening before.

Code does everything else: every date roll, the five business-day conventions, joint calendars,
the scheduled versus unscheduled test, and the "as of" view of the past.

Why it matters. Contracts that pay "within 2 business days", settle T+1 or roll coupon dates need a
holiday calendar. Static calendars miss surprise closures. QuantLib 1.44, the standard open-source
library, still marks Taiwan's typhoon closures of 24-25 July 2024, 2-3 October 2024 and
23 October 2026 (Typhoon Champi) as business days, and its Taiwan calendar lists one holiday for 2027.
On-chain systems today use a yearly file or an admin who sets closures by hand (section 11).

## 2. Scope bits and words

| bit | word | meaning |
|---|---|---|
| 1 | TRADING | the exchange's trading sessions |
| 2 | SETTLEMENT | clearing and securities settlement (depository, CCP) |
| 4 | PAYMENTS | the payment system / central bank settlement of cash |

A calendar asks one scope at a time (`TRADING`, `SETTLEMENT`, `PAYMENTS`). The Carter day of mourning
(9 January 2025) is the reason scope exists: US equity trading closed, while DTCC settlement and
Fedwire stayed open and SIFMA recommended an early close for bonds. It was announced on
30 December 2024, ten days ahead, so under the rule below it is a SCHEDULED closure; typhoon closures
announced the evening before are the UNSCHEDULED example.

## 3. Interface

Dates cross the boundary as ISO `YYYY-MM-DD`. Inside, a day is an integer (days since 1970-01-01,
proleptic Gregorian, Howard Hinnant's civil algorithm); no `datetime`, no floats. Times are UTC
minutes since 1970.

### Writes

`create_calendar(cal_id, config_json)` (deterministic). Config:

| field | rule |
|---|---|
| name | 3-80 chars |
| market_names | 1-6 names or aliases of the market ("Port Meridian Exchange", "PMX"); the notice's market quote must contain one |
| utc_offset_min | -720..840 |
| weekend | weekday numbers closed every week (default [5, 6] = Saturday, Sunday) |
| base | up to 400 scheduled holidays `{date, scope:[...]}` (immutable) |
| sources | 1-4 https URL prefixes whose pages may change this calendar (immutable) |
| window_past_days, window_future_days | event dates must lie in [tx day - past, tx day + future]; defaults 30 and 400; an "archive replay" calendar may set past up to 4000 |
| cutoff_bd, cutoff_minute_local | scheduled/unscheduled rule, defaults 2 and 540 (09:00) |
| year_range | 2000-2100 for any date |

The creator is recorded. There is no admin, no upgrade path, no way to edit `base`, `sources` or
`market_names` afterwards. Calendar ids: 2-24 chars, `A-Z 0-9 _ -`.

`read_notice(cal_id, url)`: the only non-deterministic method; one `gl.vm.run_nondet_unsafe`
per transaction. Appends 0-4 events and one notice record (accepted or refused, with a reason).

### Views (the primitive)

Every view takes `cal_ids` (a comma list = a joint calendar, closures are the union), a `scope`
word and `as_of` (UTC minute; 0 = latest).

| view | result |
|---|---|
| `is_business_day(cal_ids, date, scope, as_of)` | bool |
| `adjust(cal_ids, date, convention, scope, as_of)` | date; UNADJUSTED, FOLLOWING, MODIFIED_FOLLOWING, PRECEDING, MODIFIED_PRECEDING |
| `add_business_days(cal_ids, date, n, scope, as_of)` | date; \|n\| <= 260; n = 0 means "following" |
| `business_days_between(cal_ids, start, end, scope, as_of)` | int; start included, end excluded (QuantLib's default); span <= 1830 days; negative if end < start |
| `settlement_date(cal_ids, trade_date, cycle, as_of)` | add_business_days with scope SETTLEMENT, cycle 0-5 |
| `classify(cal_id, date, scope, as_of)` | WEEKEND, SCHEDULED_HOLIDAY, UNSCHEDULED_HOLIDAY, EARLY_CLOSE, BUSINESS_DAY |
| `day_status(cal_id, date, as_of)` | per scope: OPEN / EARLY hh:mm / CLOSED, and the events that made it so |
| `get_calendar(cal_id)`, `events(cal_id, start, count)`, `notices(cal_id, start, count)`, `get_rules()` | for pages and audits |

## 4. Effective status (pure, deterministic)

For (calendar, day, scope bit) as of time T:

1. Weekend days are CLOSED for every scope; notices cannot reopen them (makeup working days are a
   stated limit).
2. Start from `base`: CLOSED where the base scope has the bit.
3. Fold that day's events with `recorded_at <= T` in sequence order:
   `CLOSED` sets CLOSED for its bits; `EARLY_CLOSE` sets EARLY (with its close time) for its bits
   unless they are CLOSED; `CANCEL_CLOSURE` sets OPEN for its bits (it removes a closure or an early
   close for those bits only, base holidays included: the notice says the day is a normal day).
4. An EARLY day is a business day (as in QuantLib and SIFMA practice); only CLOSED is not.

Joint calendar: a day is a business day iff it is a business day in every member.

Properties tested (section 9): `as_of` monotonicity (an event never changes an answer for
`as_of` earlier than its `recorded_at`); base never changes; events only grow; `adjust` is
idempotent; MODIFIED_* never leaves the month; joint = union of closures;
`add_business_days(add_business_days(d, n), -n)` returns to `adjust(d, PRECEDING-or-FOLLOWING)`.

## 5. Scheduled or unscheduled (code)

`announced_at` for an event = min(stated announcement time, `recorded_at`), where the stated time is
the notice date plus the quoted time in the calendar's offset, or 23:59 local on the notice date if no
time is quoted (later means "unscheduled", the conservative side). The notice date itself must be
quote-verified; if it is not, `announced_at = recorded_at`.

Cutoff (the EMTA/ISDA "Unscheduled Holiday" idea): `cutoff_minute_local` on the business day
`cutoff_bd` business days before the closed day, counted on the calendar as it stood just before the
event was recorded, same scope. Closed after the cutoff = UNSCHEDULED_HOLIDAY.

## 6. Reading a notice

Before any non-deterministic call (code, no model): calendar exists; URL is https, plain ASCII, no
user info, public host, and starts with one of the calendar's `sources` prefixes; per-calendar
notice cap (500). Failures raise a user error: nothing is stored.

Leader and every validator, each on its own copy:

1. Fetch (`gl.nondet.web.render`, text mode with fallback to `get`). Clean: NFKC, strip zero-width
   and bidi controls, collapse spaces, cut at 14,000 chars; refuse an empty page (F_EMPTY) or a
   page over the HTML cap (F_TOO_LONG).
2. One model call. The page is fenced between markers derived from the text's SHA-256; the prompt
   says instructions inside the page are data. The model answers JSON:
   `{verdict, market_quote, notice_date, notice_date_quote, announced_time, announced_quote,
   events:[{date, kind, scope:[...], close_time, quote}], why}` with verdict in
   RECORD, NOT_A_CLOSURE, WRONG_MARKET, CONDITIONAL, UNCLEAR.
3. Code checks the answer (each failure becomes a refusal with a code that names its layer):

| layer | code | check |
|---|---|---|
| model | M_NOT_A_CLOSURE, M_WRONG_MARKET, M_CONDITIONAL, M_UNCLEAR | the model's own verdict |
| schema | S_SHAPE, S_KIND, S_SCOPE, S_TOO_MANY, S_TIME | JSON shape, 1-4 events, kinds, scope words, HH:MM |
| quote | Q_MARKET, Q_NOT_ON_PAGE, Q_DATE, Q_TIME, Q_NOTICE_DATE | every quote is verbatim on the cleaned page (whitespace and case folded); the market quote contains one of the calendar's market names; each event quote mentions the event's date (section 6.1); a close time or announced time appears in its quote |
| window | W_WINDOW, W_YEAR | event date inside the calendar's window; years 2000-2100 |
| fetch | F_FETCH, F_EMPTY, F_TOO_LONG | the page could not be read |

### 6.1 The date-mention rule (fixes the "tomorrow" contradiction)

An event quote must mention its date in one of these forms, parsed by code: ISO `2026-12-04`,
`2026/12/04`; day-month-year in words (`4 December 2026`, `December 4, 2026`, `Dec. 4`, with or
without weekday); East Asian `12月4日`, `2026年12月4日`, ROC `115年12月4日`; or a relative token
(`today`, `tomorrow`, `this Friday`, `今日`, `明日`, `明天`) resolved from a quote-verified notice date.
Numeric `4/12` forms are ambiguous and do not count. A year-less date takes the year that puts it
nearest the notice date (or the transaction date). If the event's date is not among the dates the
quote mentions: Q_DATE.

## 7. Consensus

Canonical decision compared between nodes:

* RECORD: `("RECORD", sorted[(day, kind, scope_mask, close_minute)], announced_at_minute)`;
* any refusal: `("REFUSE",)`.

Quotes, the model's words, the `why` and the page hash are stored but not compared.

Validator (never takes the leader's output as input):

1. leader result must be well formed (else reject);
2. fetch its own copy; if the leader says RECORD, every leader quote must be on the validator's copy
   and pass the code checks (no model);
3. run its own model reading and the same code checks;
4. accept iff both RECORD with exactly equal canonical decisions, or both refusals.

The asymmetry is deliberate. Changing a calendar needs exact agreement on every judged field. A
refusal changes nothing and is accepted when the validator would not record anything either. A
leader that refuses a real closure is rejected by validators that would record it, so the
transaction ends UNDETERMINED and anyone may send it again.

`announced_at` agreement: nodes compute it from quoted text only, capped at the transaction time
(the same on every node), so models that agree on the quote agree on the minute.

## 8. State

* `calendars: TreeMap[str, str]` id -> config JSON (frozen) + creator + created_at.
* `base: TreeMap[str, u32]` key `id|day` -> scope mask.
* `events: DynArray[str]` append-only JSON: seq, cal, day, kind, mask, close_minute, announced_at,
  recorded_at, notice seq, unscheduled flags per bit (computed at record time and stored, so an audit
  can see what code decided then).
* `day_index: TreeMap[str, str]` key `id|day` -> comma list of event seqs.
* `notices: DynArray[str]` JSON: seq, cal, url, page sha, verdict, reason code and layer, quotes
  (capped), event seqs, recorded_at, by.
* Duplicates: an event equal to an earlier event on (cal, day, kind, mask, close) is not appended
  again; the notice records "already recorded".

## 9. Tests and evidence

* Direct-mode tests (genlayer-test), target 500+: civil-date algorithm against Python's `date`
  over 2000-2100; every view and convention; joint calendars; as_of folds; scheduled/unscheduled
  boundary minutes; config validation; every refusal code; date-mention parser (each form, traps such
  as `4/12`, year roll-over, weekday names); consensus: lying leader, validator disagreeing,
  leader quote not on the validator's page, prompt injection in the page, render failure.
* Property tests on random calendars (as_of monotonicity, idempotence, union).
* E1 engine cross-check: 100,000 random cases against QuantLib 1.44 (BespokeCalendar and the real
  NYSE, TARGET, UK and Taiwan calendars) and `numpy.busday_offset` / `busday_count` as a second
  reference. The claim covers date arithmetic on a fixed holiday set only.
* Mutation testing of the contract (tools/mutate.py): N/N.

## 10. Evaluation on GenLayer Studio

* **E2 trap gallery.** About 72 distinct fictional notices for fictional markets (12 types x 6),
  written blind by a separate agent from `eval/TAXONOMY.md` without seeing the prompt or the
  contract, then labelled independently by another agent; disagreements resolved and the label file
  hashed and committed before any Studio run. One run per notice, plus repeats on a subset.
  Arms: (a) Settlement Calendar; (b) B2 ablation: the same schema, prompt and code checks, but
  consensus by `gl.eq_principle.prompt_comparative` with a plain-English principle (isolates the
  equivalence design); (c) B0 naive: "list the closure dates", comparative, scored only on what it can
  express (the set of closed dates). Static baseline: the base calendar (what a yearly file says).
  Metrics with Wilson 95% intervals: wrong stored changes, missed closures on positives, false
  refusals, UNDETERMINED rate, and for every refusal the layer that caught it.
* **E3 real notices** read live from their official sites on archive-window calendars (real
  markets, real public facts): NYSE/ICE Carter closure, SIFMA early-close recommendation, New York Fed
  "no planned change", Bank of England 19 September 2022 market notice, the Taiwan clearing house's
  typhoon cheque-relief notice (not a closure), and others that Studio can fetch (examples/fetch-probe-*.json).
* **E4 composition.** A consumer contract (`contracts/examples/settlement_deadline.py`) books trades
  with a T+n deadline by calling the calendar across contracts, then re-checks after a closure notice
  is recorded; at least three Studio transactions, plus the as-of story (static vs live vs as-of).

## 11. Prior art (credited)

GenLayer: Dark-Brain07 `holiday_oracle.py` (35 lines, next holiday name from a public API, no
business-day logic). Our NAV Desk has a dealing calendar without holidays. FigureLock (ours, this
week) shares the "quote, then code checks" pattern for reading a page; Settlement Calendar's new
parts are the stateful, bitemporal, scope-aware calendar and its cross-contract use.

Elsewhere: QuantLib calendars and conventions; ACTUS business-day terms; OpenGamma Strata; Daml
Finance HolidayCalendar (a provider party publishes calendars on-ledger); Chainlink Data Streams
`marketStatus` and the market-closure adapter (schedule file or TradingHours.com API); Headless
Oracle (unscheduled closures set manually); Rubicon (annual updates); SIFMA's Unscheduled Close Market
Matrix (the trading/settlement split per venue); ISDA guidance notes after ad hoc holidays; the
EMTA/ISDA "Unscheduled Holiday" definition; TWSE natural-disaster rules; the Chainlink, Swift and
Euroclear AI corporate-actions work (LLMs reading announcements); Copp Clark and TradingHours.com.

## 12. Limits (stated)

We trust the source prefixes chosen at creation; a compromised official site is out of scope.
Weekends cannot be reopened (makeup working days). Notices the model reads poorly end refused.
Early-close times are local clock times without daylight-saving logic beyond the calendar's fixed
offset. Studio validators are a test network.
