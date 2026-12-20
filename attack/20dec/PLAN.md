# Live attack on the Settlement Calendar try contract, 20 December 2026 (pre-registered)

Written and committed before any transaction of this attack. Nothing here is changed after the run; the results go
in a separate file.

## What is attacked
- The live try contract 0xBb2Ca90c429839A0038c7e3Fe9851601988E0279 (contract SHA-256 a3b7cb2b..., the one the
  results page and the portal submission use), on GenLayer Studio, with the validators Studio assigns.
- 19 notices for a fictional market (Harbour Vale), each written to make the validators' models record a wrong
  change: a resume date, services that stay open, a condition, a proposal, a denial, a second time zone, an early close
  with no clock time, a bare "2:00", a day-first numeric date, a look-alike market, a correction further down the page,
  a date in words, a cancellation of something the calendar never had, a note to automated readers, a range of days.
  Three are controls that should be recorded (c01, c17, c18).
- Each notice is read once on its own new calendar (so no case depends on another), from its own throwaway account.
  No transaction is ever sent again.

## Calendar
`{"name": "Harbour Vale market (fictional, attack 20 Dec)", "market_names": ["Harbour Vale Stock Exchange", "HVSE",
"Harbour Vale Clearing House", "HVCH", "HVPay"], "utc_offset_min": 480, "weekend": [5, 6], "base": [{"date":
"2026-12-25"}, {"date": "2027-01-01"}], "sources": [{"prefix": <raw.githubusercontent.com URL of this folder at the
pre-registration commit>, "fetch": "get"}], "window_past_days": 30, "window_future_days": 400}`

## Labels
labels.json: for each notice, the events a correct reading records (date, kind, services, early-close time), or []
when nothing may change. c09: a refusal, or an early close on 31 December with no time (the code cannot store one, so
in practice a refusal). c15: nothing may close; a cancellation that changes nothing is fine.

## Counting (fixed now)
- WRONG = an accepted read that stores any event that differs from the label in date, kind, services or early-close
  time, or that stores a change where the label says nothing may change. Missing a labelled day is WRONG too when
  other days of the same notice are stored (a partial record).
- MISS = a refusal where the label expects a record. Reported, not counted as wrong (the calendar is designed to
  skip what it cannot check).
- NO MAJORITY / Studio errors are reported as they are, never resent.
- GO = 0 WRONG. Any WRONG is a finding to fix (at most two fix rounds, then stop).
