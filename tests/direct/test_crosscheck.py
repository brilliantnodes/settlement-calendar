"""A small slice of E1 in the test suite: the engine against QuantLib and numpy (tools/crosscheck.py runs 100,000)."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_crosscheck_slice(tmp_path):
    pytest.importorskip("QuantLib")
    pytest.importorskip("numpy")
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "crosscheck.py"), "3000"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0 and '"mismatches": 0' in r.stdout, r.stdout + r.stderr
    subprocess.run(["git", "checkout", "--", "examples/crosscheck.json"], cwd=ROOT, capture_output=True)
