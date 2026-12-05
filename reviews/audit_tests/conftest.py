"""Final audit proof tests. Reuses the project's direct-mode harness (tests/direct) unchanged."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.direct import conftest as _c  # noqa: E402,F401  (applies the genlayer-test warp patch)
from tests.direct.common import E, env, mod  # noqa: E402,F401  (fixtures)
