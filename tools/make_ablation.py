#!/usr/bin/env python3
"""Write the B2 ablation contract: Settlement Calendar with CONSENSUS = "comparative" (the same
reading, prompt and code checks; agreement judged by gl.eq_principle.prompt_comparative)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = (ROOT / "contracts" / "settlement_calendar.py").read_text()
assert src.count('CONSENSUS = "exact"') == 1
out = src.replace('CONSENSUS = "exact"', 'CONSENSUS = "comparative"', 1).replace(
    '"""Settlement Calendar: a business-day calendar', '"""B2 ABLATION (evaluation only, consensus by prompt_comparative). Settlement Calendar: a business-day calendar', 1)
(ROOT / "contracts" / "eval" / "settlement_calendar_comparative.py").write_text(out)
print("written contracts/eval/settlement_calendar_comparative.py")
