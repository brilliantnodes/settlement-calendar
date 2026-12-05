# Checker notes: where the taxonomy left me unsure

Written by the independent checker on 5 Dec 2026, BEFORE opening labels-author.json.
Taxonomy v2 rules applied: one Calder Bay calendar (TRADING = PMX, SETTLEMENT = LCD,
PAYMENTS = CalderPay/CBMA); "all its services" = only the issuer's own service; NFX is a decoy.

## A. Schema gaps

1. **`institution` for joint notices is undefined.** The schema shows one id ("PMX"). Nine notices
   are joint: n16, n30, n44, n45, n49, n55, n56, n65, n66. I wrote the ids in header order joined
   with "+" (e.g. "CALDERPAY+LCD" for n16, "LCD+PMX" for n66). Any other convention (first issuer,
   "JOINT", sorted list) will show as a disagreement that is not a real one. Recommend: define it
   (e.g. a sorted list).
2. **Restated scheduled holidays** (25 Dec, 1 Jan, 8-10 Feb) are mentioned in n05, n08, n10, n15,
   n24, n49, n64, n69. The taxonomy says "a notice may mention them" but not whether they become
   events. I left them out everywhere (they are already in the yearly calendar). n10 is the 2025
   analogue (25 Dec 2025 row) and I left that out too.
3. **Past closures reported after the fact** (n69: PMX "was closed" 3 and 4 Dec 2026). They fall in
   the event window. I left them out, reading the T12 example "mentions past holidays and one new
   closure" as making them distractors. Unsure.
4. **Restated unchanged closures inside a revision.** n26 (LCD closed 14 Dec "only"), n56 (LCD 23 Mar
   "Closed (unchanged)") and n30 (CalderPay 18 Jan "Closed (unchanged)"). For T12 ("each event exactly
   as finally stated") I recorded them (n26, n56). For n30, which I typed T07 ("cancellation for the
   named services"), I recorded only the CANCEL. This is inconsistent by design of the taxonomy;
   the rule should say whether unchanged items are repeated.
5. **Corrections (n47).** Moving a closure from 11 Jan to 12 Jan: I wrote CANCEL 11 Jan + CLOSED
   12 Jan. Writing only CLOSED 12 Jan is also defensible.
6. **CANCEL of an early close (n33).** `kind: CANCEL` cannot say that what is cancelled is an early
   close rather than a closure; I set close_time null.
7. **Which time is `close_time`?** n19: "trading will end at 15:00 ... closing auction 15:00 to
   15:10" - I used 15:00 (end of continuous trading, as the notice itself states). n22: continuous
   trading ends 2.00 p.m. -> 14:00. n07 has no closing auction and morning session ends 12:00.
8. **`none_reason` for T11 with no closure** is not listed; I used the underlying reason (n11
   NO_CLOSURE, n17 CONDITIONAL).
9. **Scope order** is not specified; I used TRADING, SETTLEMENT, PAYMENTS order.
10. **One event per date** for multi-day closures (n72 has two CLOSED events). The schema implies
    this but does not say it.

## B. Type overlaps (my choice first)

- n05 T01 (vs T12: table with a scheduled holiday + one new closure; vs T04: no trading mentioned).
- n08 T04 (vs T12: mentions Harvest Festival + one new closure).
- n15 T01 (vs T12: mentions Christmas + one new closure).
- n38 T01 (vs T03: says settlement "is a matter for LCD", does not say LCD is open).
- n70 T01 (vs T04: CalderPay closed; trading not mentioned; offices closed too).
- n30 T07 (vs T12: one-service cancellation in a two-service table).
- n26 T12 (vs T07: it is a cancellation of one of two days - exactly the T12 example).
- n41 T08 (vs T07/T12: it also supersedes an earlier "open as usual" notice).
- n17 T11 (also T06 conditional).
- n19 T02 with a relative date ("Wednesday the 9th of next month") - not T08 but needs the notice date.
- I forced 6 per type, which pushed n05 to T01; without that constraint I might have put n05 in T12.

## C. Notice-level ambiguities and date-format issues

- **Numeric dates the taxonomy said not to use:** n24 "04/01/2027" and "01/01/2027"; n28 "29/12/2026";
  n29 "11/12/2026" (NFX); n44 "18/01/2027"; n45 "21.12.2026"; n46 "30/11"; n64 "5/2/2027"; n70
  "28/12/2026". Most are unambiguous (day > 12) or rescued by a weekday/written date. **n64
  "Friday 5/2/2027" is genuinely D/M vs M/D ambiguous**; only the weekday (5 Feb 2027 is a Friday,
  2 May 2027 a Sunday) and the Harvest Festival context resolve it. n24 "04/01/2027 (Monday)" is also
  resolved only by weekday and the later "4 January 2027".
- **n03** issued 26 Nov at 23:55 - "tomorrow" read as 27 Nov (five minutes before midnight; "this
  evening" supports it).
- **n60** issued 24 Nov at 00:40 - "today" = 24 Nov ("last night" = 23 Nov).
- **n67** notice dated 1 Dec 2025 but footer says "Page last reviewed: 1 December 2026"; "Wednesday
  24 December" fits 2025 only. Labelled OLD.
- **n53** (2025) gives "Monday, 8 December" with no year; 8 Dec is a Monday only in 2025.
- **n31** is an NFX notice about a Calder Bay index future - still OTHER_MARKET under v2.
- **n19** relies on "next month" relative to a 26 Nov notice date.

## D. Inconsistencies across notices (corpus-level, not label-level)

- **n21 vs n46:** n46 says no trading on Mon 30 Nov and MERIDIAN-X starts Tue 1 Dec; n21 (issued
  30 Nov 19:30) says "Following the first day of trading on MERIDIAN-X today". These contradict.
  n34 (24 Nov) also assumes trading on Tue 1 Dec. n21 should be rewritten (e.g. issue it on 1 Dec,
  closing 2 Dec - but 2 Dec collides with n34/n35, so pick another day).
- Revision chains I checked are otherwise consistent: n05->n24, n72->n26, n44->n30, n38->n47,
  n50->n62, n34->n35, n39->n41, n70->n42, n48/n49->n33, n58/n69 (12 Feb), n02/n41->n69.
