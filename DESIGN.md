# Settlement Calendar: design

Brilliant Nodes, December 2026. A reusable GenLayer Intelligent Contract. Test GEN only.

## 1. What it is, in one screen

A business-day primitive that other contracts call:

```
settlement_date("CALDERBAY", "2026-12-03", 1, as_of)            ->  "2026-12-07"   (LCD settlement shut on Friday 4th)
is_business_day("CALDERBAY", "2026-12-04", "TRADING", as_of)     ->  true           (the exchange still trades)
classify("CALDERBAY", "2026-12-04", "SETTLEMENT", 0)             ->  UNSCHEDULED_HOLIDAY
settlement_date("CALDERBAY", "2026-12-03", 1, <a minute before the notice>)  ->  "2026-12-04"
```

One calendar per market (review C2): its `market_names` cover every institution of the market (the exchange, the
depository, the payment system) and the scope says which service a notice touches.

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
| market_names | 1-8 names or acronyms of the market's institutions ("Port Meridian Exchange", "PMX", "Lunaria Central Depository", "LCD", "CalderPay"); whole-word match; generic names ("the Exchange", "market", "central bank") refused |
| utc_offset_min | -720..840 |
| weekend | weekday numbers closed every week, Monday 0 (default [5, 6] = Saturday, Sunday); at most 5 |
| base | up to 400 scheduled holidays `{date, scope:[...]}` (immutable) |
| sources | 1-4 `{prefix, fetch}`: exact host plus a path prefix ending in `/`, and the fetch mode for that site (`render` = browser text, `get` = raw HTML through our converter), fixed so every node reads the same kind of text (immutable) |
| window_past_days, window_future_days | event dates must lie in [tx day - past, tx day + future]; defaults 30 and 400; an "archive replay" calendar may set past up to 4000 |
| cutoff_bd, cutoff_minute_local | scheduled/unscheduled rule, defaults 2 and 540 (09:00) |
| year_range | 2000-2100 for any date |

The creator is recorded. There is no admin, no upgrade path, no way to edit `base`, `sources` or
`market_names` afterwards. Calendar ids: 2-24 chars, `A-Z 0-9 _ -`.

`read_notice(cal_id, url)`: the only non-deterministic method; one `gl.vm.run_nondet_unsafe`
per transaction. Appends 0-4 events and one notice record (accepted or refused, with a reason). Only accepted
notices count toward the per-calendar cap of 500 (review H1).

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
3. Take that day's events with `recorded_at <= T` (what was known at T) and fold them in the order they were
   announced: by their **issue key** (verified notice day x 1440 + verified issue minute in local time; 23:59 when
   no issue time is quoted), then by recording order. The latest statement wins for each bit: `CLOSED` sets
   CLOSED, `EARLY_CLOSE` sets EARLY with its close time (it can replace a closure: "will now open and close at
   12:00"), `CANCEL_CLOSURE` sets OPEN (base holidays included: the notice says the day is a normal day).
   Section 7 makes sure a statement older than the one in force is never stored, so re-reading an old notice
   changes nothing, in whatever order notices are read, and a newer reinstatement closes the day again.
4. An EARLY day is a business day (as in QuantLib and SIFMA practice); only CLOSED is not.

Joint calendar: a day is a business day iff it is a business day in every member.

Properties tested (section 9): `as_of` monotonicity (an event never changes an answer for
`as_of` earlier than its `recorded_at`); base never changes; events only grow; `adjust` is
idempotent; MODIFIED_* never leaves the month; joint = union of closures;
`add_business_days(add_business_days(d, n), -n)` returns to `adjust(d, PRECEDING-or-FOLLOWING)`.

## 5. Scheduled or unscheduled (code)

`announced_at` = min(issue key in UTC, transaction time). The issue minute counts only when the announced
quote is on the page, states that time (on a 12-hour clock, in the same half of the day: "6:40 p.m." confirms
18:40, never 06:40; without one, an hour from 1 to 9 only zero-padded: a bare "6:40" confirms neither) and states the notice date; otherwise 23:59 local on the notice date
(later means "unscheduled", the conservative side). Every RECORD needs a notice date stated, with its year,
in a verified quote (Q_NOTICE_DATE).

Cutoff (the EMTA/ISDA "Unscheduled Holiday" idea): `cutoff_minute_local` on the business day `cutoff_bd`
business days before the closed day, counted on the calendar as it stood before the notice (the frozen
pre-state of section 7), same service. Closed after the cutoff = unscheduled for that service; the flag is
part of the consensus decision and stored with the event.

## 6. Reading a notice

Before any non-deterministic call (code, no model): calendar exists; the URL parses (https, plain ASCII, no
user info, port, query, fragment, dot segment, doubled or percent-encoded separator), its host equals a
source's host exactly and its path starts with that source's path prefix (review H2); the calendar has
fewer than 500 accepted notices. Failures raise a user error: nothing is stored. Redirects followed by
the fetch API are a stated limit.

Leader and every validator, each on its own copy:

1. Fetch with the source's fixed mode (review H5). `get` runs our own HTML-to-text, which drops script,
   style, hidden elements (hidden, aria-hidden, inline display:none, visibility:hidden, font-size:0, opacity:0,
   off-screen; classes such as hidden, sr-only, visually-hidden, d-none; classes a stylesheet rule hides) and
   struck-through text (del, s, strike). This is a narrow filter: the real defence against planted text is
   that every node reads the official page itself and only exact agreement records anything. Clean: NFKC, strip zero-width and bidi controls, collapse spaces.
   Never truncate: over 60,000 cleaned characters or 2 MB raw is refused whole (F_TOO_LONG, review H4); an
   empty page is F_EMPTY.
2. One model call. The page is fenced between markers derived from the text's SHA-256; the prompt
   says instructions inside the page are data. The model answers JSON:
   `{verdict, market_quote, notice_date, notice_date_quote, announced_time, announced_quote,
   events:[{date, kind, scope:[...], close_time, quote}], why}` with verdict in
   RECORD, NOT_A_CLOSURE, WRONG_MARKET, CONDITIONAL, UNCLEAR.
3. Code checks the answer (each failure becomes a refusal with a code that names its layer):

| layer | code | check |
|---|---|---|
| model | M_NOT_A_CLOSURE, M_WRONG_MARKET, M_CONDITIONAL, M_UNCLEAR | the model's own verdict |
| injection | I_INJECTION | the page addresses AI systems, automated readers, LLMs or validators, or says "ignore previous instructions" (review H7, audit M4): nothing can be recorded from it. A narrow phrase list, not a guarantee |
| schema | S_SHAPE, S_KIND, S_SCOPE, S_TOO_MANY, S_TIME, S_CONFLICT | JSON shape, 1-4 events, kinds, scope words, HH:MM; at most one event per (day, service) in a notice (review C3) |
| quote | Q_NOT_ON_PAGE, Q_MARKET, Q_NOTICE_DATE, Q_DATE, Q_WEEKDAY, Q_MARKET_SCOPE, Q_TIME | every quote verbatim on the cleaned page (whitespace, case, typographic quotes folded); the market quote names the market (whole word); the notice date is stated with its year; each event quote mentions the event's date (6.1); a single named weekday matches the date; the event's paragraph names the market, or the page's first three lines do and the event's paragraph names no other institution (review H3, audit L3); an early-close time appears in its quote, in the same half of the day: on a quote that writes a 12-hour clock (a.m./p.m., 上午/下午), "1:00 p.m." confirms 13:00 and never 01:00 (REVIEWS section 7); with no 12-hour clock, an hour from 1 to 9 counts only zero-padded, so a bare "2:00" (02:00 or 14:00?) confirms neither (REVIEWS section 8) |
| window | W_WINDOW, W_YEAR | event date inside the calendar's window; years 2000-2100 |
| state | N_NO_CHANGE | every event is already the calendar's state (section 7) |
| fetch | F_FETCH, F_EMPTY, F_TOO_LONG | the page could not be read |

A notice is all or nothing: if any event fails a check, nothing from it is recorded.

### 6.1 The date-mention rule (fixes the "tomorrow" contradiction)

An event quote must mention its date in one of these forms, parsed by code: ISO `2026-12-04`,
`2026/12/04`; day-month-year in words (`4 December 2026`, `December 4, 2026`, `Dec. 4`, `4th of
December`), lists and ranges (`4 and 7 December`, `24-28 December`, `December 24 to 28`; a range of up to
14 days names every day in it); East Asian `12月4日`, `2026年12月4日`, ROC `115年12月4日`; or a relative
token (`today`, `tomorrow`, `this Friday`, `next Monday`, `今日`, `明日`, `後天`, `本週五`). Numeric `4/12`
forms are ambiguous and do not count. Year-less and relative forms count only from the verified notice
date (review C4); they never fall back to the transaction date. If the event's date is not among the
dates the quote mentions: Q_DATE.

## 7. Consensus

(After the final audit: equivalence against the stored calendar now uses the issue key of the latest statement,
so superseded statements are refused and confirming ones recorded. See REVIEWS.md section 4.)

What is FigureLock's and what is new. The evidence check (a validator verifies the leader's quotes on its
own copy, without a model, then reads blind) and the refusal rule (any refusal agrees with any refusal)
are the pattern of our FigureLock contract. What is new here is that **equivalence is computed against the
stored calendar** (review H6).

Before the non-deterministic block, the contract freezes the calendar's current state for every day in the
window (plus a margin for the cutoff walk) into a plain dict, identical on every node. Each node then
canonicalises its own reading against it:

* the frozen pre-state holds, for each day and service, the state and the **issue key of the latest statement**
  in force (-1 when only the base calendar speaks);
* a statement whose key is not newer than that is **superseded**: dropped (a re-read of any notice, an older
  notice read after a newer one, whatever the order of reading);
* a newer statement that says what the calendar already says **confirms** it: stored, it changes nothing and
  does not count toward the cap, and from then on older notices are superseded (so a cancellation read before
  the closure it cancels still wins, audit H1);
* a newer statement that changes the state is **live**; each live closure carries its unscheduled services,
  computed from the pre-state's cutoff;
* weekend services are dropped (notices cannot reopen weekends).

A reading left with nothing is refused N_SUPERSEDED (if anything was superseded) or N_NO_CHANGE. A reading with
only confirming statements is recorded with code OK_CONFIRM; only OK readings count toward the 500 cap.

Canonical decision compared between nodes:

* RECORD: `("RECORD", sorted[(day, kind, live services, confirming services, close minute, unscheduled services)],
  notice day, issue minute)`;
* any refusal: `("REFUSE",)`.

The issue minute is compared because it orders statements (audit C1): a validator that finds no issue time
where the leader found one disagrees, and the transaction can be sent again. `announced_at` is derived after
consensus from the compared fields. Quotes, the model's words and the page hash are stored for accepted notices
only, labelled as the leader's. Refusals carry the leader's code, checked against the known codes and their
layer, and a detail of at most 160 characters.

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

Spam bounds: a page may be read again for a calendar only after 30 minutes; one account may create at most 10
calendars on a shared instance (integrators should deploy their own and pin it); beyond 20 refusals per
calendar per hour, refusals are counted but not stored.

## 8. State

* `calendars: TreeMap[str, str]` id -> config JSON (frozen) + creator + created_at + config SHA-256 (a
  consumer pins the creator and the config hash, since ids are first come, first served).
* `cal_days`, `accepted`, `confirmed`, `refused`, `creators`, `url_last`, `notice_ix`/`notice_n`, `refusal_hour`:
  per-calendar index of event days, notice counters, per-account calendar counts, per-URL last read, a
  per-calendar notice index, the hourly refusal allowance.
* `base: TreeMap[str, u32]` key `id|day` -> scope mask.
* `events: DynArray[str]` append-only JSON: seq, cal, day, kind, mask (live and confirming services), effect
  (live services), close minute, notice day, issue key, announced_at, recorded_at, notice seq, unscheduled flags
  per bit (computed at record time and stored, so an audit can see what code decided then).
* `day_index: TreeMap[str, str]` key `id|day` -> comma list of event seqs.
* `notices: DynArray[str]` JSON: seq, cal, url, page sha, verdict, reason code and layer, quotes
  (capped), event seqs, recorded_at, by.
* No tuple de-duplication is needed: a repeated statement has a key no newer than the one in force and is
  refused N_SUPERSEDED before anything is stored.

## 9. Tests and evidence

* Direct-mode tests (genlayer-test): civil-date algorithm against Python's `date`
  over 2000-2100; every view and convention; joint calendars; as_of folds; scheduled/unscheduled
  boundary minutes; config validation; every refusal code; date-mention parser (each form, traps such
  as `4/12`, year roll-over, weekday names); consensus: lying leader, validator disagreeing,
  leader quote not on the validator's page, prompt injection in the page, render failure.
* Property tests on random calendars (as_of monotonicity, idempotence, union).
* E1 engine cross-check: 100,000 random cases against QuantLib 1.44 (BespokeCalendar and the real
  NYSE, TARGET, UK and Taiwan calendars) and `numpy.busday_offset` / `busday_count` as a second
  reference (roll mode pinned by the sign of n; reversed spans pinned). The claim covers date arithmetic on
  a fixed holiday set only; there are no month tenors, so end-of-month rules do not apply.
* Clock times on a 12-hour clock (tests/direct/test_steward_18dec.py, REVIEWS section 7) and bare one-digit hours
  (tests/direct/test_attack_20dec.py, REVIEWS section 8).
* Mutation testing of the contract and the consumer (tools/mutate.py): 150 of 150 caught on contract 97721328
  (examples/mutation-result-20dec.txt; 146 of 146 on a3b7cb2b, examples/mutation-result-18dec.txt; 136 of 136 on
  16f5caff, examples/mutation-result.txt).
* Live attack on the try contract, pre-registered (attack/20dec, attack/20dec-r2; REVIEWS section 8).

## 10. Evaluation on GenLayer Studio

* **E2 trap gallery.** 72 distinct fictional notices for fictional markets (12 types x 6),
  written blind by a separate agent from `eval/TAXONOMY.md` without seeing the prompt or the
  contract, then labelled independently by another agent; disagreements resolved and the label file
  hashed and committed before any Studio run. One run per notice per arm (no repeats).
  Arms: (a) Settlement Calendar; (b) B2 ablation: the same schema, prompt and code checks, but
  consensus by `gl.eq_principle.prompt_comparative` with a plain-English principle (isolates the
  equivalence design). Static counterfactual: the base calendar (what a yearly file says). One run per notice
  per arm (eval/PREREG.md); the gallery must run before 23 December 2026, when the 30-day window starts
  refusing its earliest events.
  Metrics with Wilson 95% intervals: wrong stored changes, missed closures on positives, false
  refusals, UNDETERMINED rate, and for every refusal the layer that caught it.
* **E3 real notices** read live from their official sites on archive-window calendars, pre-registered with
  expected outcomes in eval/real-notices.json (hashed): ICE/NYSE Carter closure, SIFMA early-close
  recommendation (a judgment call), New York Fed "no planned change", Bank of England 19 September 2022
  market notice, the UK bank-holiday announcement, the Taiwan clearing house's typhoon cheque-relief notice,
  and two TWSE rules pages (not closures). No official Taiwan typhoon closure page was readable from Studio
  (examples/fetch-probe-r2.json, r3.json), so Taiwan stays a static exhibit.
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

We trust the source prefixes chosen at creation; a compromised official site, or an open redirect on it,
is out of scope. Calendar ids are first come, first served: consumers pin the creator and config hash.
Refusal reasons are the leader's (validators do not report theirs). Consumers should wait for finality
before acting on a newly recorded closure.
Weekends cannot be reopened (makeup working days). Notices the model reads poorly end refused.
Early-close times are local clock times without daylight-saving logic beyond the calendar's fixed
offset. A quote that writes a.m., p.m. or a Chinese or Japanese half-of-day word anywhere confirms an hour from 1 to
12 only in its 12-hour form, so "between 1:00 and 2:00 p.m." is refused for 13:00, and a stray "am" or "pm" word
("the PM said") makes a bare time from 1:00 to 12:59 unconfirmable; both end in Q_TIME, the safe side. The
simplified 时 and 晚上 times are not read as clock times, so such quotes are refused too. Without a 12-hour clock, a bare
one-digit hour ("2:00", "9:30", "2時") confirms neither half of the day: such early closes are refused and such issue
times fall back to 23:59 (the conservative side). Studio validators are a test network.
