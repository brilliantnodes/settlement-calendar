#!/usr/bin/env python3
"""E1: the engine's date arithmetic against two independent references, QuantLib 1.44 and numpy.

    .venv/bin/python tools/crosscheck.py [N]     # default N = 100000; writes examples/crosscheck.json

Calendars: three random fictional holiday sets (BespokeCalendar) plus four real QuantLib calendars
(NYSE, TARGET, UK settlement, Taiwan) whose holiday lists for 2025-2030 are loaded into the engine as base
holidays. For each case: is_business_day, adjust (FOLLOWING, MODIFIED_FOLLOWING, PRECEDING,
MODIFIED_PRECEDING), add_business_days (n in -60..60) and business_days_between (spans up to +/-400 days),
compared with QuantLib (advance, adjust, businessDaysBetween with includeFirst=True, includeLast=False)
and with numpy (busday_offset with roll 'backward' for n > 0 and 'forward' for n <= 0; busday_count).
Joint calendars (two members) are checked against QuantLib JointCalendar.

What this covers: arithmetic on a fixed holiday set. It does not test notices, scopes or the as-of fold
(those have their own tests).
"""
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import QuantLib as ql

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
import calendar_engine as E  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 100000
LO, HI = E.parse_iso("2025-01-01"), E.parse_iso("2030-12-31")
QL_CONV = {"FOLLOWING": ql.Following, "MODIFIED_FOLLOWING": ql.ModifiedFollowing, "PRECEDING": ql.Preceding,
           "MODIFIED_PRECEDING": ql.ModifiedPreceding}
EPOCH = np.datetime64("1970-01-01")


def qd(day):
    y, m, d = E.civil_from_days(day)
    return ql.Date(d, m, y)


def from_qd(q):
    return E.days_from_civil(q.year(), q.month(), q.dayOfMonth())


def bespoke(name, holidays):
    c = ql.BespokeCalendar(name)
    c.addWeekend(ql.Saturday)
    c.addWeekend(ql.Sunday)
    for h in holidays:
        c.addHoliday(qd(h))
    return c


def real(cal):
    hs = set()
    for q in ql.Calendar.holidayList(cal, qd(LO - 400), qd(HI + 400)):  # weekends excluded by default
        hs.add(from_qd(q))
    return hs


def main():
    rnd = random.Random(20261205)
    cals = {}
    for k in range(3):
        hs = {rnd.randint(LO - 400, HI + 400) for _ in range(rnd.choice((15, 60, 200)))}
        hs = {h for h in hs if E.weekday(h) < 5}
        cals[f"F{k}"] = (bespoke(f"F{k}", hs), hs)
    for name, c in (("NYSE", ql.UnitedStates(ql.UnitedStates.NYSE)), ("TARGET", ql.TARGET()),
                    ("UK", ql.UnitedKingdom(ql.UnitedKingdom.Settlement)), ("TAIWAN", ql.Taiwan())):
        cals[name] = (c, real(c))
    src = E.MemorySource()
    for name, (_c, hs) in cals.items():
        src.add_calendar(name, base={h: 7 for h in hs})
    npcal = {name: np.busdaycalendar(weekmask="1111100", holidays=[EPOCH + np.timedelta64(h, "D") for h in sorted(hs)])
             for name, (_c, hs) in cals.items()}
    names = list(cals)
    stats = {"cases": 0, "checks": 0, "mismatches": 0, "by_kind": {}, "examples": []}

    def check(kind, ours, theirs, ctx):
        stats["checks"] += 1
        b = stats["by_kind"].setdefault(kind, [0, 0])
        b[0] += 1
        if ours != theirs:
            b[1] += 1
            stats["mismatches"] += 1
            if len(stats["examples"]) < 20:
                stats["examples"].append({"kind": kind, "ours": ours, "theirs": theirs, **ctx})

    t0 = time.time()
    for i in range(N):
        stats["cases"] += 1
        joint = rnd.random() < 0.15
        members = rnd.sample(names, 2) if joint else [rnd.choice(names)]
        qcal = ql.JointCalendar(cals[members[0]][0], cals[members[1]][0]) if joint else cals[members[0]][0]
        d = rnd.randint(LO, HI)
        ctx = {"cal": "+".join(members), "date": E.iso(d)}
        op = rnd.randrange(4)
        if op == 0:
            check("is_business_day", E.is_business_day(src, members, d, 1, 0), bool(qcal.isBusinessDay(qd(d))), ctx)
            if not joint:
                check("is_business_day/numpy", E.is_business_day(src, members, d, 1, 0), bool(np.is_busday(EPOCH + np.timedelta64(d, "D"), busdaycal=npcal[members[0]])), ctx)
        elif op == 1:
            conv = rnd.choice(list(QL_CONV))
            ctx["conv"] = conv
            check("adjust/" + conv, E.adjust(src, members, d, conv, 1, 0), from_qd(qcal.adjust(qd(d), QL_CONV[conv])), ctx)
        elif op == 2:
            n = rnd.randint(-60, 60)
            ctx["n"] = n
            ours = E.add_business_days(src, members, d, n, 1, 0)
            check("add_business_days", ours, from_qd(qcal.advance(qd(d), n, ql.Days)), ctx)
            if not joint:
                roll = "backward" if n > 0 else "forward"
                theirs = int((np.busday_offset(EPOCH + np.timedelta64(d, "D"), n, roll=roll, busdaycal=npcal[members[0]]) - EPOCH).astype(int))
                check("add_business_days/numpy", ours, theirs, ctx)
        else:
            e = d + rnd.randint(-400, 400)
            ctx["end"] = E.iso(e)
            ours = E.business_days_between(src, members, d, e, 1, 0)
            if e >= d:
                theirs = qcal.businessDaysBetween(qd(d), qd(e), True, False)
            else:  # both references count (end, start] for a reversed span
                theirs = -qcal.businessDaysBetween(qd(e), qd(d), False, True)
            check("business_days_between", ours, theirs, ctx)
            if not joint:
                a, b = (d, e) if e >= d else (e + 1, d + 1)
                cnt = int(np.busday_count(EPOCH + np.timedelta64(a, "D"), EPOCH + np.timedelta64(b, "D"), busdaycal=npcal[members[0]]))
                check("business_days_between/numpy", ours, cnt if e >= d else -cnt, ctx)
    out = {"run_at_utc": time.strftime("%Y-%m-%d %H:%M", time.gmtime()), "quantlib": ql.__version__, "numpy": np.__version__,
           "seconds": round(time.time() - t0, 1), "calendars": {k: len(v[1]) for k, v in cals.items()},
           "scope_of_claim": "date arithmetic on fixed holiday sets (no notices, scopes or as-of folds)", **stats}
    (ROOT / "examples" / "crosscheck.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in ("cases", "checks", "mismatches", "seconds")}), json.dumps(out["by_kind"]))
    if stats["examples"]:
        print(json.dumps(stats["examples"][:5], indent=1))


if __name__ == "__main__":
    main()
