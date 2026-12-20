# Live re-check after fix round 2, 20 December 2026 (pre-registered)

Written and committed before any transaction of this re-check. Same rules as attack/20dec/PLAN.md (WRONG, MISS, GO,
one read per notice on its own new calendar, nothing resent), on the new try contract deployed from the fixed
contract (examples/try-contract-v4.json).

- r01: c10 again, the notice that was stored as an early close at 02:00. Now expected: refused (a MISS); 02:00 is WRONG.
- r02: the same trap with a dot, "1.30".
- r03: c13 again. On the old contract it ended with no majority; its leader had proposed closing all three services on
  30 December although the page closes only HVSE. If a majority now agrees on that, it is WRONG.
- r04: a plain "HVSE will be closed on Wednesday 23 December 2026": only TRADING may be stored.
- r05: control, the c10 early close written "14:00": should be recorded.

Labels in labels.json. GO = 0 WRONG here and the fix's tests passing.
