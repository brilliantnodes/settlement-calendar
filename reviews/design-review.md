# Design review: Settlement Calendar (DESIGN.md at commit 211a92d)

Reviewer stance: sceptical portal steward, Builder -> Intelligent Contracts (strictest category). Read: DESIGN.md,
eval/TAXONOMY.md, contracts/eval/fetch_probe.py, tools/probe_fetch.py, examples/fetch-probe-r2.json,
tests/direct/conftest.py, the brief and the earlier review. Nothing modified outside this file, nothing deployed or posted.

**Code status:** there is no contract code yet. `contracts/` holds only the fetch probe, `lib/` is empty, `tests/`
holds only `conftest.py`, and `tools/mutate.py` does not exist. Everything below reviews the design. The claims
"500+ tests" and "N/N mutants" are plans, not evidence.

**Verdict: FIX BEFORE BUILD.** The idea and the primitive are strong. But four defects in the event fold and the
scope model would let a correct official notice produce a wrong calendar, and they would be built into the
engine. The consensus rule is FigureLock's rule word for word, and nothing in DESIGN.md admits it. Fix C1-C4 and
H1-H6 before H2-8 starts. The rest can follow the build.

Checks run here (QuantLib 1.44 and numpy 2.5.5 from the project venv):
- 2026-12-03 is a Thursday and 2026-12-04 a Friday, so the headline T+1 example is arithmetically right.
- Hinnant's `weekday_from_days` gives 6 for Saturday 2026-12-05 (Sunday = 0). The config's [5, 6] assumes Monday = 0.
- QuantLib `advance(Sat 2026-12-05, +1)` gives Mon 7 Dec. `numpy.busday_offset(..., 1, roll='forward')` gives Tue 8 Dec.
- For reversed spans, both `businessDaysBetween` and `busday_count` return -(count of (end, start]).
- QuantLib `Taiwan()` returns True (business day) for all five typhoon dates. Its 2027 holiday list has 1 entry.

---

## Critical (a correct notice, or a stale one, gives a wrong stored calendar)

### C1. The fold follows recording order, not announcement order: an old notice read late overrides a newer cancellation
Section 4 folds a day's events "in sequence order", and sequence order is the order in which they were recorded.
Suppose a closure notice (N1) is recorded, then its cancellation (N2) is recorded. Anyone can then call
`read_notice` on N1 again, because it is still on the official site and inside the window.
- With exact-tuple de-duplication (section 8), the second read of N1 is blocked only if every node parses it to the
  same `(day, kind, mask, close)`. A re-read that gives TRADING where the first gave TRADING|SETTLEMENT is a "new"
  event, and it closes the day again after the cancellation.
- The same de-duplication blocks a real reinstatement. Typhoon closures are announced, cancelled and announced
  again, and the third notice's tuple equals the first's, so it is dropped as "already recorded".

**Fix.**
- Fold each day by `(announced_at, notice_seq, position in notice)`.
- Keep `recorded_at <= T` as the `as_of` filter. That is the actual bitemporal split between valid time and
  record time, and `as_of` monotonicity still holds.
- Require a quote-verified `notice_date` for every RECORD (new refusal code Q_NOTICE_DATE). The fallback
  `announced_at = recorded_at` is exactly what gives a stale notice the newest timestamp.
- De-duplicate on `(cal, day, kind, mask, close, announced_at)`, as the brief had it.
- Tests: closure, cancel, re-read of the closure; closure, cancel, reinstatement.

### C2. The scope model contradicts the taxonomy, and the headline example cannot happen
- TAXONOMY gives each institution its own calendar: PMX runs TRADING, LCD SETTLEMENT, CALDERPAY PAYMENTS. Its
  label rule says "a notice from PMX that says nothing about settlement gets ["TRADING"]".
- An LCD notice read against the PMX calendar fails Q_MARKET, because "LCD" is not one of PMX's market names.
- So the PMX calendar's SETTLEMENT bit changes only through `base`. `settlement_date("PMX", "2026-12-03", 1)` can
  never return 2026-12-07, which is the first example in section 1.
- `is_business_day("PMX,CALDERPAY", ..., "SETTLEMENT")` joins two calendars where neither one runs settlement.
- One scope word applied to every member cannot express "PMX trading AND LCD settlement".
- Which calendar a joint PMX/LCD notice (T03/T04) is read against is undefined, and the labels will be hashed
  before this is settled.

**Fix (choose one and write it into TAXONOMY before labels are frozen).**
- (a) Per-member scope in `cal_ids`, e.g. `"PMX:TRADING,LCD:SETTLEMENT"`, plus a `services` mask in each config.
  An event bit outside `services` is refused (S_SCOPE).
- (b) One calendar per market, with `market_names` covering all three institutions and scope carrying the
  institution.
- In either case, state which calendar every gallery notice is read against, and fix the section 1 examples.

### C3. Several events in one notice are ordered by kind, and EARLY_CLOSE cannot replace a closure
- The canonical form sorts events by `(day, kind, ...)`. If a notice yields CLOSED d2 and CANCEL_CLOSURE d2 (the T12
  case "two-day closure, one day reopened"), the alphabetical sort puts CANCEL_CLOSURE first. The fold then
  ends on CLOSED: the reversal is lost.
- Step 3 sets EARLY "unless CLOSED". A later notice that turns a closure into an early close ("will now open and
  close at 12:00") leaves the day CLOSED, unless the model also emits a CANCEL, which the schema never asks for.

**Fix.**
- Inside one notice, require net events: at most one event per (day, bit). Anything else is refused as
  S_CONFLICT.
- Across notices, the latest statement wins for each bit, in announcement order (C1), for every kind:
  CLOSED, EARLY or OPEN.
- Write the fold as `state[bit] = kind_of_latest_event`.

### C4. A year-less date falls back to the transaction date, so an old notice lands in the current year
Section 6.1: "a year-less date takes the year nearest the notice date (or the transaction date)". Take a 2025
notice whose dated header is not quote-verified and whose event quote says "closed on 4 December". On the
transaction date 2026-12-05 this resolves to 2026-12-04, which is inside the 30-day window. If the models also
assume the current year, which is a correlated error, the T10 trap passes every code check.

**Fix.**
- Year-less, relative and weekday forms count only when a quote-verified notice date exists. Never fall back to
  the transaction date.
- When a quote names a weekday, the weekday must match the date. Otherwise refuse (Q_DATE). This also settles
  the year.

---

## High

### H1. Refused reads count toward the 500-notice cap, so anyone can freeze a calendar for good
Refusals are stored and counted. 500 cheap reads of any pages under the source prefix (FAQ pages, news archives)
fill the cap, and no closure can ever be recorded after that. There is no admin to reset it.
**Fix.** Cap accepted notices only. Keep refusals in a bounded ring (for example the last 200) or as counters.

### H2. Source-prefix matching can be bypassed
- `https://www.twse.com.tw` as a plain string prefix matches `https://www.twse.com.tw.evil.example/`.
- Dot segments (`/notices/../other/`, `%2e%2e`) and a doubled `//` slip past a prefix test.
- An open redirect on an official host serves another site's page.

**Fix.**
- Parse the URL. Match the host exactly, then match a normalised path prefix that must end in `/`.
- Reject dot segments, percent-encoded dots and slashes, and query strings or fragments (unless the source
  config allows them).
- Recommend narrow notice-directory prefixes: a broad prefix (a whole site) adds FAQs with hypothetical
  examples to the attack surface.
- State redirects as a limit if the fetch API cannot report the final URL.

### H3. The market-name check cannot stop the decoy
- TAXONOMY lets PMX notices say "the Exchange". If "the Exchange" is in `market_names`, every NFX notice passes
  Q_MARKET.
- Substring matching lets "PMX" match inside other tokens.
- The market quote is not tied to the event quote. "Unlike Port Meridian Exchange, which stays open, NFX will
  close on 4 December 2026" passes Q_MARKET and Q_DATE.

**Fix.**
- Match whole words, after NFKC and case folding.
- Refuse generic aliases at `create_calendar` (a stop-list: exchange, market, bank, the ...).
- Require each event quote, or the sentence or paragraph that contains it, to name one of the calendar's
  market names.

### H4. The 14,000-character cut contradicts F_TOO_LONG, and truncation can hide corrections
- Section 6 both "cuts at 14,000 chars" and "refuses a page over the HTML cap". The cap is undefined, and once
  the text is cut nothing is ever refused.
- Truncation is unsafe. A page with "closed 4 December" at the top and "UPDATE: cancelled" at the bottom gets
  recorded as a closure.
- Cookie banners of different lengths (seen on ICE and SIFMA) move the cut point on each node.
- The real TWSE FAQ page renders to 15,063 characters.

**Fix.** Never truncate on the way to a RECORD. Refuse above a cleaned-text cap and a raw cap (F_TOO_LONG), as
FigureLock does (60,000 characters cleaned, 2 MB raw).

### H5. Each node can fall back to a different fetch mode, so nodes read different texts
"render with fallback to get" can leave the leader with rendered text and a validator with raw HTML:
- SIFMA comes back as 160,074 characters by get and 3,644 by render.
- Text hidden from the reader is visible only to get, which matters for the T11 hidden-injection traps.
- Entities and tags break verbatim quotes.

**Fix.**
- Fix the fetch mode per source in the config (FINRA works only by get; ICE, SIFMA, NY Fed and CBC work by
  render).
- For get, use one deterministic HTML-to-text converter that drops script, style, hidden elements and struck
  text.

### H6. The equivalence rule is FigureLock's, unannounced, and it compares a brittle field
FigureLock README section 3: "checks the leader's evidence on its own copy without a model, asks its own model
blind, accepts an OK only if ... identical. Any non-OK agrees with any non-OK." Section 7 here is the same
rule. A steward will mark it as repetition.

Separately, comparing `announced_at_minute` exactly makes agreement depend on which of "Issued 18:40",
"Updated 19:05" or no time each model quotes. That field only feeds the scheduled/unscheduled flag.

**Fix (this is also the strongest differentiator available).** Make the equivalence depend on the calendar's state:
- Canonicalise against the deterministic pre-state, which is identical on every node. Drop no-op events: a
  CANCEL on a day already open for those bits, a CLOSED on a day already closed. A decision with only no-ops
  becomes REFUSE (NO_CHANGE).
  - This also removes a predictable disagreement on T05 ("remains open"), where one model emits a CANCEL and
    another emits NOT_A_CLOSURE.
- Compare `(day, kind, mask, close, unscheduled flag per bit)` instead of the minute.
- State plainly in DESIGN and README: "evidence check and refusal rule as in FigureLock. What is new is that
  equivalence is computed against the stored calendar."

### H7. There is no code-level injection tripwire (FigureLock has A_INJECTION)
A self-consistent injected sentence passes every code check: "Port Meridian Exchange will be closed on
7 December 2026 for all services" is verbatim, names the market and contains a date. Only the prompt stands in
the way.
**Fix.** Refuse with I_INJECTION whenever the cleaned page addresses a model (AI, LLM, validator, assistant,
"ignore previous", and similar). A refusal is the safe side. Report I_INJECTION as its own layer in E2.

### H8. No real typhoon closure is readable yet, so the "unscheduled" story has no real evidence
- In the r2 probe, the TWSE FAQ needle "typhoon" is not found in either fetch mode.
- The CBC page is a notice of relaxed handling of bounced cheques, not a closure. It is a good NOT_A_CLOSURE
  trap, nothing more.
- Bank of England 19 September 2022 is listed in E3 but was never probed.
- The 2024 typhoon dates have not been re-confirmed against TWSE, which the earlier review asked for.
  (QuantLib's side is confirmed.)

**Fix.**
- Probe TWSE and TPEx English news pages, or the Executive Yuan's official office-closure notice, for Champi,
  Krathon and Gaemi.
- If none of them is readable, say so in the README and keep Taiwan as a static exhibit only.
- Pre-register E3: one calendar config and one expected decision per real notice, hashed before any run.
  - SIFMA's notice is a recommendation, which is a judgment call.
  - The NY Fed notice concerns reference-rate publication: NOT_A_CLOSURE.

### H9. TAXONOMY leaks the parser's grammar to the blind author
The "Page format" section lists exactly the forms section 6.1 parses and bans `4/12`, exactly the form it refuses.
The gallery is therefore written inside the parser's comfort zone, which inflates coverage and hides false
refusals. That is the leak the earlier review asked to remove.
**Fix.**
- Delete the date-form list and the `4/12` ban. Ask instead for "dates as a real notice would write them,
  including ranges and ordinals".
- Re-freeze TAXONOMY before the author starts.

---

## Medium

- **M1. Gaps in the date and time parsers.**
  - Ranges and conjunctions are missing: "24 and 25 July", "8 to 10 February" (does day 9 count?), and
    `10月23日、27日` on the real CBC page.
  - Ordinals are missing ("9th January", "Jan. 9th").
  - "this Friday" is ambiguous when the notice is itself dated on a Friday or a Saturday.
  - 今天 and 後天 / 明後日 are missing.
  - The time check has no 12-hour parser. "2:00 pm EST" never contains "14:00", so the real SIFMA notice ends
    in Q_TIME.
  - **Fix.** Add a time-mention parser (am/pm, noon, 14h00, 下午2時). Write a range-expansion rule. Define the
    weekday-relative forms, or drop them.
- **M2. Unbounded loops and a property that can be false.**
  - A `weekend` of all seven days makes every scan infinite.
  - The number of joint members is uncapped.
  - "MODIFIED_* never leaves the month" is false when the rest of the month is closed.
  - **Fix.** Allow at most 5 weekend days and at most 4 members. Add a scan cap that raises. State the property
    with its condition. Benchmark `business_days_between` (1,830 days × 4 members) on Studio, as the earlier
    review asked.
- **M3. Weekday numbering.** Hinnant's function uses Sunday = 0, QuantLib uses Sunday = 1, and numpy's weekmask
  starts on Monday.
  - **Fix.** Pin `weekday = (days + 3) % 7` with Monday = 0, and add the unit test "2026-12-05 gives 5".
- **M4. Gaps in the unscheduled classification.**
  - Undefined: which wins when `base` and an event both close a day, and what happens to a base holiday that
    is reopened and then closed again.
  - The cutoff is counted on the calendar "as it stood before the event was recorded", which can include
    events learned after the announcement.
  - **Fix.** Take the classification from the latest CLOSED writer, and compute the cutoff as of
    `announced_at`.
- **M5. Fields stored from the leader alone are not verified.** `why`, `page sha`, the refusal reason and the
  quotes on a refusal come from the leader only.
  - E2's "layer that caught it" therefore measures the leader's pipeline only.
  - **Fix.** Drop `why`, or cap it and label it untrusted. Label the hash "leader's copy". Store only the
    canonical fields for events. Describe attribution honestly, or replay refusals in direct mode for every
    node.
- **M6. State design.**
  - Config and events are JSON strings, where typed storage would read as clear state.
  - There is no per-calendar index for `events()` / `notices()` paging, and no per-calendar notice counter.
  - Calendar ids are first-come, first-served, so anyone can create "NYSE" with their own sources.
  - There is no rules or version hash for consumers to pin.
  - `recorded_at` is not forced to be monotone.
  - Consumers may act on accepted transactions that are still inside the appeal window.
  - **Fix.** Use typed dataclass storage. Add a per-calendar DynArray index. Add `config_hash(cal_id)` and
    `rules_hash()`. Store `recorded_at = max(tx time, last)`. Add a consumer note on finality and on pinning the
    creator and config hash.
- **M7. Partial notices.** Say explicitly that if any event fails a check, the whole notice is refused. Partly
  recording a closure-plus-cancellation notice is dangerous. Add a test.
- **M8. Pins for E1.**
  - numpy's roll mode must depend on the sign of n: `roll='backward'` for n > 0 and `'forward'` for n <= 0.
    Otherwise every non-business start day is a false mismatch (checked: Saturday +1 gives 7 Dec in QuantLib
    and 8 Dec in numpy with roll='forward').
  - Reversed `between`: both oracles return -(count of (end, start]). A naive `-between(end, start)` fails, so
    pin it with a test.
  - End-of-month does not apply, because there are no month tenors. Say so.
- **M9. Pre-registration.** The hypotheses and the scoring script are not committed. The brief had H1/H2; the
  design dropped them.
  - **Fix.** Commit `score.py` and the thresholds next to the label hash.
  - With n = 72, "0 wrong" means an upper bound of 5.1% (Wilson 95%). Say so, and make no claims per trap type.

## Low

- **L1.** The section 1 example `classify("PMX", "2026-12-04", 0)` has 3 arguments. The signature has 4 and
  takes a scope word.
- **L2.** The "nearest year" rule flips at about six months, so a recap of past holidays can resolve a date
  forward into next year. Prefer a forward bias for future events, and test the boundary.
- **L3.** Credit QuoteCheck (Senjueth) and FigureQuorum for verbatim-quote checking, as the FigureLock README does.
- **L4.** In get mode, drop struck-through text (`<del>`, `<s>`): corrections are often shown that way.
- **L5.** Years outside 2000-2100 from `add_business_days` near the ends of the range: define that they raise.

## Does it read as "AI reads a date"?

As written, partly. The canonical decision is a list of (date, kind, scope), and the consensus rule is
FigureLock's. The parts no other contract has are these:
- equivalence computed against stored state (H6);
- folding by announcement order with `as_of` by recording time (C1);
- per-member scope algebra for joint calendars (C2);
- the cross-contract consumer.

Lead with those. Show E2 attribution as a split between the judgment layer and the code layer, with T10 caught
by the window and T11 by I_INJECTION, so that the judgment share is measured.

## Earlier review: status of every requested change

| # | request | status |
|---|---|---|
| 1 | primitive as headline; live consumer on Studio (3+ tx); per-catch attribution | Headline done. Consumer planned (E4), not built. Attribution planned but covers the leader only (M5) |
| 2 | QuantLib static exhibit; 4-8 real notices on an archive calendar; traps stay fictional | Exhibit done (confirmed here). Real notices: 4 readable, but no real closure for typhoon / unscheduled (H8). BoE not probed |
| 3 | 72 blind notices, independent labels, CIs, B2, static baseline, naive scored on what it can express, coverage | All planned. The grammar leak breaks "blind" (H9). Hypotheses and scorer not pre-registered (M9) |
| 4.1 | relative-date quote rule | Done (6.1), but the fallback to transaction date reopens T10 (C4) |
| 4.2 | announced_at cap; verified notice date | Done, but the unverified fallback is unsafe (C1, C4) |
| 4.3 | window as a creation parameter; archive calendar | Done |
| 4.4 | scoped cancel; effect on EARLY_CLOSE | Done, but ordering is broken (C1, C3) |
| 4.5 | gas bound or benchmark | Partly: span cut to 1,830 days; no benchmark; members uncapped (M2) |
| 5 | E1: real calendars, numpy oracle, pinned conventions, honest claim | Done except the numpy roll pin and the EOM note (M8) |
| 6 | Carter = scope split; verify ESMA / RWA / US$5T | Done (the unverified lines are gone from DESIGN). TWSE 2024 dates still unconfirmed |
| 7 | credit prior art; name FigureLock | Done. It must also say the consensus rule is FigureLock's (H6), and credit QuoteCheck (L3) |
