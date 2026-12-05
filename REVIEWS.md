# Reviews and what changed

Independent reviews of Settlement Calendar, in order, with every finding and what we did about it.
Reviewers were separate agents that did not write the code they reviewed.

## 1. Brief review (5 Dec 2026, 13:45 UTC): ENDORSE WITH CHANGES

Findings and changes: primitive as the headline with a live cross-contract consumer (contracts/examples/settlement_deadline.py);
per-refusal attribution to a layer (model, schema, quote, window, fetch, injection, state); real-world anchors (QuantLib 1.44
static exhibit, real official notices read live); gallery of ~72 blind-authored notices with an independent label check and
the B2 `prompt_comparative` ablation plus the static baseline; relative-date quote rule, announced time capped at the
transaction, per-calendar window, scoped cancellation; Carter day used as the trading/settlement split, not as unscheduled.

## 2. Design review (5 Dec 2026, 14:1x UTC, reviews/design-review.md): FIX BEFORE BUILD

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

## 3. Gallery labels (5 Dec 2026, 14:15 UTC)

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
