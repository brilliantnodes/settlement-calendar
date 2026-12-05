#!/usr/bin/env python3
"""For every row a record marks UNDETERMINED: re-read the transaction's consensus result from Studio and
confirm that nothing was stored for that calendar. Studio later relabels such transactions FINALIZED, which
tools/verify.py reports as a status mismatch; this file shows what they were.

    /home/claude/live-venv/bin/python tools/check_undetermined.py examples/gallery-sc-g1.json
Writes <record>-undetermined.json.
"""
import json
import sys
from pathlib import Path

from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

C = create_client(chain=studionet, account=create_account())
src = Path(sys.argv[1])
run = json.loads(src.read_text())
out = []
for r in run["rows"]:
    if r.get("status") != "UNDETERMINED":
        continue
    t = C.get_transaction(transaction_hash=r["tx"])
    votes = (t.get("consensus_data") or {}).get("votes") or {}
    cal = r.get("cal")
    stored = C.read_contract(address=r["contract"], function_name="calendar_notices", args=[cal]) if cal else None
    info = C.read_contract(address=r["contract"], function_name="get_calendar", args=[cal]) if cal else {}
    out.append({"id": r["id"], "tx": r["tx"], "contract": r["contract"], "recorded_status": r["status"],
                "chain_status_now": t.get("status_name") or t.get("status"), "consensus_result": t.get("result_name"),
                "votes": {k: v for k, v in votes.items()}, "calendar": cal,
                "stored_notices_for_calendar": len(stored or []), "accepted_notices": info.get("accepted_notices"),
                "nothing_stored": not stored and not info.get("accepted_notices")})
dst = src.with_name(src.stem + "-undetermined.json")
dst.write_text(json.dumps({"record": src.name, "rows": out, "all_nothing_stored": all(x["nothing_stored"] for x in out)}, indent=1, default=str))
print(dst, len(out), "rows; all nothing stored:", all(x["nothing_stored"] for x in out))
