#!/usr/bin/env python3
"""What a static calendar says: QuantLib 1.44 on days markets were closed at short notice. Writes examples/static-exhibit.json."""
import json
from pathlib import Path

import QuantLib as ql

ROOT = Path(__file__).resolve().parents[1]
tw, nyse = ql.Taiwan(), ql.UnitedStates(ql.UnitedStates.NYSE)
settle, gov = ql.UnitedStates(ql.UnitedStates.Settlement), ql.UnitedStates(ql.UnitedStates.GovernmentBond)
days = {"2024-07-24": "Typhoon Gaemi", "2024-07-25": "Typhoon Gaemi", "2024-10-02": "Typhoon Krathon", "2024-10-03": "Typhoon Krathon",
        "2026-10-23": "Typhoon Champi"}
q = lambda s: ql.Date(int(s[8:]), int(s[5:7]), int(s[:4]))  # noqa: E731
out = {"quantlib": ql.__version__,
       "taiwan_typhoon_closures": {d: {"event": e, "quantlib_business_day": tw.isBusinessDay(q(d))} for d, e in days.items()},
       "taiwan_weekday_holidays_listed": {y: [str(x) for x in ql.Calendar.holidayList(tw, ql.Date(1, 1, y), ql.Date(31, 12, y))] for y in (2026, 2027, 2028)},
       "carter_2025_01_09": {"NYSE_business_day": nyse.isBusinessDay(q("2025-01-09")), "US_Settlement_business_day": settle.isBusinessDay(q("2025-01-09")),
                             "US_GovernmentBond_business_day": gov.isBusinessDay(q("2025-01-09"))}}
(ROOT / "examples" / "static-exhibit.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
