"""The contract carries a byte-identical copy of lib/calendar_engine.py; the B2 ablation differs only in its
consensus constant and docstring."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_engine_block_in_sync():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "sync_engine.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_ablation_differs_only_in_consensus():
    a = (ROOT / "contracts" / "settlement_calendar.py").read_text().splitlines()
    b = (ROOT / "contracts" / "eval" / "settlement_calendar_comparative.py").read_text().splitlines()
    diff = [(x, y) for x, y in zip(a, b) if x != y]
    assert len(a) == len(b) and len(diff) == 2
    assert diff[1] == ('CONSENSUS = "exact"  # tools/make_ablation.py writes the B2 ablation with "comparative"',
                       'CONSENSUS = "comparative"  # tools/make_ablation.py writes the B2 ablation with "comparative"')


def test_lib_imports_without_genlayer():
    sys.path.insert(0, str(ROOT / "lib"))
    import calendar_engine  # noqa: F401
    assert calendar_engine.iso(0) == "1970-01-01"
