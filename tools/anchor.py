#!/usr/bin/env python3
"""Anchor the gallery's pre-registration on Studio before any gallery transaction: the SHA-256 of FROZEN.json,
PREREG.md, score.py and both contract files goes into the note of a calendar created for that purpose.

    LIVE_KEY_DIR=... /home/claude/live-venv/bin/python tools/anchor.py
"""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import studio as S  # noqa: E402
from live import deploy, send_wait, CODE  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FILES = ["eval/FROZEN.json", "eval/PREREG.md", "eval/score.py", "contracts/settlement_calendar.py", "contracts/eval/settlement_calendar_comparative.py"]


def main():
    hashes = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in FILES}
    combined = hashlib.sha256("".join(hashes[f] for f in FILES).encode()).hexdigest()
    S.make_accounts("anchor", ["anchor"], fund=20)
    dtx, addr = deploy("anchor", CODE["sc"], [])
    cfg = {"name": "Pre-registration anchor (gallery)", "market_names": ["Anchor"], "sources": ["https://brilliantnodes.github.io/settlement-calendar/notices/"],
           "note": f"gallery prereg sha256 {combined} (FROZEN, PREREG, score.py, contract, B2)"}
    tx, res = send_wait("anchor", addr, "create_calendar", ["ANCHOR", json.dumps(cfg)])
    out = {"files": hashes, "combined_sha256": combined, "how": "sha256 of the five file hashes concatenated in this order", "contract": addr,
           "deploy_tx": dtx, "tx": tx, "status": res.get("status"), "result": res.get("result"), "at": S.utc()}
    (ROOT / "eval" / "ANCHOR.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({k: out[k] for k in ("combined_sha256", "tx", "status")}))


if __name__ == "__main__":
    main()
