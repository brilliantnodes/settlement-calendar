# Label comparison: author vs independent checker

Compared after labels-checker.json and checker-notes.md were saved. Fields compared: type,
institution, notice_date, issued_time, meaning, none_reason, events (date, kind, scope,
close_time; event order ignored). `notes` is free text and not compared.

## Summary

- Exact label match: **63 / 72 (87.5%)**.
- Disagreements: **9 notices, all in one field (`institution`), all joint notices.** No
  disagreement in type, dates, issue times, meaning, none_reason or any event.
- Event-level agreement: 72 / 72. (n47: same two events, listed in a different order.)
- Notices I think are genuinely ambiguous and should be rewritten: **2** (n64, n21), see below.
  These did not cause disagreements: we both resolved them the same way.

## Disagreements

All nine have the same cause: the schema gives `institution` as one calendar id and says nothing
about joint notices. The author used the **lead (first-named) issuer**; I used **all issuers in
header order joined with "+"**.

| id | page header (quote) | author | checker | my view |
|---|---|---|---|---|
| n16 | "Calder Bay Monetary Authority & Lunaria Central Depository" | CALDERPAY | CALDERPAY+LCD | Taxonomy gap. Author's single id fits the schema's form; mine records both issuers. Neither is wrong. |
| n30 | "Lunaria Central Depository & Calder Bay Monetary Authority" / "Joint Notice LCD-CBMA 2026/04" | LCD | LCD+CALDERPAY | Taxonomy gap, as above. |
| n44 | "Lunaria Central Depository & Calder Bay Monetary Authority" / "Joint Notice LCD-CBMA 2026/03" | LCD | LCD+CALDERPAY | Taxonomy gap, as above. |
| n45 | "Port Meridian Exchange and Lunaria Central Depository" / "Joint Circular PMX-LCD/2026/14" | PMX | PMX+LCD | Taxonomy gap, as above. |
| n49 | "Port Meridian Exchange · Lunaria Central Depository · Calder Bay Monetary Authority" | PMX | PMX+LCD+CALDERPAY | Taxonomy gap, as above. |
| n55 | "Port Meridian Exchange · Lunaria Central Depository · CalderPay" | PMX | PMX+LCD+CALDERPAY | Taxonomy gap, as above. |
| n56 | "Port Meridian Exchange and Lunaria Central Depository" / "Joint Circular PMX-LCD/2026/16" | PMX | PMX+LCD | Taxonomy gap, as above. |
| n65 | "Port Meridian Exchange · Lunaria Central Depository · Calder Bay Monetary Authority" / "Joint Notice JN-2026-09" | PMX | PMX+LCD+CALDERPAY | Taxonomy gap, as above. |
| n66 | "LUNARIA CENTRAL DEPOSITORY / PORT MERIDIAN EXCHANGE" / "JOINT MARKET NOTICE LCD-PMX/2026/22" | LCD | LCD+PMX | Taxonomy gap, as above. |

**Verdict:** not a labelling error on either side. Under v2 (one calendar, scope carries the
meaning) `institution` matters little for scoring. Fix: add one line to TAXONOMY.md, e.g. "joint
notices: institution = the first-named issuer" (the author's convention, which keeps the field a
single id). If that is adopted, agreement becomes 72 / 72.

## Points where we agreed but the taxonomy is silent (should be written down)

We made the same choice in each case, but a third labeller could choose differently:

- Restated scheduled holidays (25 Dec, 1 Jan, 8-10 Feb) are not events: n05, n08, n10, n15, n24, n49, n64, n69.
- Past closures mentioned after the fact are not events: n69 (3-4 Dec).
- Unchanged closures are repeated in T12 revisions (n26 14 Dec, n56 LCD 23 Mar) but not in the T07
  partial cancellation n30 (CalderPay 18 Jan "Closed (unchanged)"). This is not consistent; the rule
  should say which.
- A date correction is CANCEL old date + CLOSED new date: n47.
- CANCEL of an early close carries close_time null: n33.
- close_time = end of continuous trading even when a closing auction follows: n19 (15:00, auction to 15:10).
- T11 notices with no closure take the underlying none_reason: n11 NO_CLOSURE, n17 CONDITIONAL.
- Type choices where two types fit (n05, n08, n15, n38, n41, n70, n30, n26, n17): we matched on all,
  probably helped by the 6-per-type spread.

## Notices that should be rewritten

1. **n64** - "On Friday 5/2/2027 the Exchange will close early, at 12 noon." This is the D/M vs M/D
   numeric form the taxonomy forbids ("Do not use ambiguous numeric dates like 4/12"). Only the
   weekday and the Harvest Festival context make it 5 Feb rather than 2 May. Rewrite as "Friday
   5 February 2027" (or keep it deliberately and say so in the taxonomy).
2. **n21** - "Following the first day of trading on MERIDIAN-X today ..." (issued 30 November 2026,
   19:30). This contradicts n46: "there will be no trading on PMX on Monday 30/11 ... Trading on
   MERIDIAN-X will begin on Tuesday, 1 December 2026." The label (closed 1 Dec) is clear from the page
   alone, but the corpus is inconsistent. Move n21 to another day that does not clash with n34/n35
   (2 Dec), or remove the MERIDIAN-X reference.

Minor (resolved inside the notice, optional tidy): n24 "04/01/2027 (Monday)" and "01/01/2027" also
use the forbidden numeric form, but the same notice writes "4 January 2027". Other numeric dates
(n28, n29, n44, n45, n46, n70) have a day above 12 and are unambiguous.
