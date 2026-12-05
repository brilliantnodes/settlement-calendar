#!/usr/bin/env python3
"""Keep the contract's copy of the engine block byte-identical to lib/calendar_engine.py.

    python tools/sync_engine.py          # copy lib -> contracts (all contracts carrying the block)
    python tools/sync_engine.py --check  # exit 1 if any copy differs
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BEGIN, END = "# ==== calendar_engine: begin", "# ==== calendar_engine: end ===="
TARGETS = [ROOT / "contracts" / "settlement_calendar.py", ROOT / "contracts" / "eval" / "settlement_calendar_comparative.py"]


def block(s: str) -> str:
    return s[s.index(BEGIN):s.index(END) + len(END)]


def main():
    lib = block((ROOT / "lib" / "calendar_engine.py").read_text())
    bad = 0
    for t in TARGETS:
        if not t.exists():
            continue
        s = t.read_text()
        if block(s) != lib:
            if "--check" in sys.argv:
                print(f"DIFFERS: {t.relative_to(ROOT)}")
                bad = 1
            else:
                t.write_text(s.replace(block(s), lib))
                print(f"synced: {t.relative_to(ROOT)}")
    sys.exit(bad)


if __name__ == "__main__":
    main()
