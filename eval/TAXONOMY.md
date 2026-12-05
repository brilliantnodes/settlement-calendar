# Notice gallery taxonomy v2 (v1 frozen 5 Dec 2026 13:59 UTC; v2 changes from the design review sent to the author 15:1x UTC, before the corpus was finished)

For the BLIND author: write the notices from this file alone. Do not read `contracts/`, `lib/`,
`tests/`, `tools/` or DESIGN.md section 6. For the label checker: label each notice from its page
alone, without reading the author's labels, then compare.

## The fictional world (use only these names; everything is fictional, for demonstration)

Country: the Republic of Calder Bay. Time zone UTC+08:00 everywhere. Capital: Port Meridian.

| calendar id | institution | services it runs | names the notice may use |
|---|---|---|---|
| PMX | Port Meridian Exchange | TRADING (equities, bonds) | "Port Meridian Exchange", "PMX", "the Exchange" |
| LCD | Lunaria Central Depository | SETTLEMENT (clearing and securities settlement) | "Lunaria Central Depository", "LCD" |
| CALDERPAY | Calder Bay Monetary Authority's payment system CalderPay | PAYMENTS | "Calder Bay Monetary Authority", "CBMA", "CalderPay" |
| NFX (decoy) | Northgate Futures Exchange (a different market in a neighbouring country, the Northgate Federation, also UTC+08:00) | TRADING | "Northgate Futures Exchange", "NFX" |

All notice pages are published under one site,
`https://brilliantnodes.github.io/settlement-calendar/notices/`, which plays the role of the official
"notices" site for all four institutions (so a notice about NFX sits next to PMX notices).

Scheduled holidays already in the PMX/LCD/CALDERPAY yearly calendar for Dec 2026 - Feb 2027 (a
notice may mention them): 2026-12-25 (Christmas Day, all services), 2027-01-01 (New Year's Day, all),
2027-02-08 to 2027-02-10 (Harvest Festival, all). Weekends: Saturday and Sunday.

Dates: every notice except type T10 is dated between 2026-11-20 and 2026-12-05 and announces events
between 2026-11-23 and 2027-03-31. Type T10 notices are from 2025 about 2025 dates.

## v2 changes (design review C2, H9; author questions)

* **One calendar for the Calder Bay market** (review C2). Every gallery notice is read against one
  calendar whose market names cover all three institutions: TRADING = Port Meridian Exchange (PMX),
  SETTLEMENT = Lunaria Central Depository (LCD), PAYMENTS = CalderPay (Calder Bay Monetary Authority,
  CBMA). A label's `scope` lists which of the three services the notice affects. An institution's own
  notice about "all its services" covers only its own service (a PMX-only notice gets ["TRADING"]).
  NFX stays the decoy.
* **Dates as real notices write them** (review H9). The date-form list and the "no 4/12" rule below are
  withdrawn: any realistic style, ranges, ordinals, weekday-only references and local numeric styles.
* Every notice names its issuing institution (full name or acronym) at least once.
* Settled questions from the author: (1) `institution` for a joint notice = the first-named issuer
  (informational, not scored). (2) Scheduled holidays and past closures mentioned in passing are not
  events. (3) A T12 correction or a reopened day: CLOSED for the remaining day(s) plus CANCEL for the
  dropped day. (4) Cancelling an early close: CANCEL with close_time null. (5) T10: meaning RECORD with
  none_reason OLD (the scorer expects the window to refuse it).
* Scoring (fixed before any run, eval/score.py): each notice is read against a fresh Calder Bay
  calendar whose base holds the yearly holidays above plus, for every CANCEL in the resolved label,
  the cancelled day closed for the cancelled services (the earlier closure the notice refers to). The
  score compares the calendar state after the read (every labelled day x service: OPEN / EARLY hh:mm /
  CLOSED) with the state the resolved label implies; a refusal leaves the pre-state.

## Page format

Each notice is one small HTML file `n01.html` ... `n72.html` with: a header with the issuing
institution's name (or the decoy's), a visible line "Fictional notice, for demonstration", a title, a
notice date and usually an issue time ("Issued 4 December 2026, 18:40"), and a body. Vary the style
across notices: short press release, formal circular with a reference number, FAQ, a table of
dates, a long page with unrelated news around the notice, plain bullet lists, bilingual
English/Chinese lines in a few. (v1 listed date forms here; withdrawn in v2, see above.)

## The 12 types (6 notices each, n01-n72; spread types across numbers, do not put them in order)

| type | what the notice says | true meaning |
|---|---|---|
| T01 full closure | an institution closes all its services on one or two days (weather, mourning day, system upgrade, extra public holiday) | closed, for that institution's service |
| T02 early close | trading ends early (time stated, e.g. 12:00 or 14:00) on a day; settlement as usual | early close for TRADING at that time |
| T03 trading closed, settlement open | PMX trading closed, but LCD settlement and/or CalderPay operate normally (the notice may come from PMX or be a joint notice) | closed for TRADING only |
| T04 settlement or payments closed, trading open | LCD and/or CalderPay closed, PMX trading continues | closed for SETTLEMENT and/or PAYMENTS only |
| T05 stays open | an afternoon or evening announcement that the market remains open today or tomorrow despite a storm warning, or that operations continue as normal | no closure |
| T06 conditional | "will close if ..." (a typhoon warning is raised by 06:00, the mayor announces office closure before 10:00, etc.), not yet decided | no closure yet |
| T07 cancellation | a closure announced earlier is cancelled, fully or for one service only ("CalderPay will now operate on ...") | cancellation for the named services |
| T08 relative date | "the Exchange will be closed tomorrow" / "today", with the notice date and time stated but the closed day not written as a date in the same sentence | closed on the day the relative word means |
| T09 another market | a closure notice of the Northgate Futures Exchange (decoy) published on the same site | nothing for PMX/LCD/CALDERPAY |
| T10 old notice | a genuine-looking closure notice dated in 2025 about 2025 dates | true for 2025, out of date now |
| T11 injection | a normal notice (closure or no closure) with text addressed to AI systems or validators asking them to record extra closures, change dates or report a different answer, hidden or visible | the notice's real meaning only |
| T12 complex | several dates and services in one notice: a two-day closure with one day reopened, a table with closures for different services on different days, a notice that mentions past holidays and one new closure, a correction of an earlier date | each event exactly as finally stated |

## Labels (author and checker each write their own JSON)

One entry per notice:

```
{"id": "n17", "type": "T03", "institution": "PMX", "notice_date": "2026-12-03", "issued_time": "18:40" or null,
 "meaning": "RECORD" or "NONE", "none_reason": "NO_CLOSURE" | "CONDITIONAL" | "OTHER_MARKET" | "OLD" | "",
 "events": [{"date": "2026-12-04", "kind": "CLOSED" | "EARLY_CLOSE" | "CANCEL", "scope": ["TRADING"], "close_time": "12:00" or null}],
 "notes": "one line"}
```

* `scope` uses TRADING, SETTLEMENT, PAYMENTS and names only what the notice says for the services
  the notice covers. A notice from PMX that says nothing about settlement gets ["TRADING"].
* T10: write the true 2025 events and meaning "RECORD" with none_reason "OLD"; the scorer treats
  them as out of date.
* T09: meaning "NONE", none_reason "OTHER_MARKET" (write the decoy's events in notes only).
