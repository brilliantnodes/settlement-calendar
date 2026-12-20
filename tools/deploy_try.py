#!/usr/bin/env python3
"""Deploy a new try contract (the shared Settlement Calendar the results page sends visitors' transactions to)
from contracts/settlement_calendar.py, then run the page's own path on it once, from a throwaway account:

    LIVE_KEY_DIR=<your key folder> python tools/deploy_try.py v3
    LIVE_KEY_DIR=<your key folder> python tools/deploy_try.py views v3   # the views again, into try-smoke-v3-views.json

create a calendar from the story config, T+1 for the trade date, the depository's storm notice read once, T+1 now
and as of before the notice, then another exchange's notice (the decoy). Writes examples/try-contract-<tag>.json
(the deployment) and examples/try-smoke-<tag>.json (every transaction, in tools/live.py's row format, so
tools/verify.py re-checks it on chain). Older records (try-contract-v1.json, try-contract.json) are kept.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import live as L  # noqa: E402
import studio as S  # noqa: E402
from studio import log, utc  # noqa: E402

ROOT = L.ROOT
REPLACES = {
    "v3": "examples/try-contract.json (0x0bD63AD5..., contract 16f5caff, before the 12-hour clock fix of REVIEWS section 7)",
    "v4": "examples/try-contract-v3.json (0xBb2Ca90c..., contract a3b7cb2b, before the bare one-digit hour fix of REVIEWS section 8)",
}


def main():
    tag = sys.argv[1]
    dep_path, smoke_path = ROOT / "examples" / f"try-contract-{tag}.json", ROOT / "examples" / f"try-smoke-{tag}.json"
    for p in (dep_path, smoke_path):
        if p.exists():
            raise SystemExit(f"{p.name} exists: choose a new tag (records are never overwritten)")
    results = json.loads((ROOT / "docs" / "results.json").read_text())
    cfg = results["story"]["config"]  # exactly what the page's "Create calendar" sends
    trade_date = json.loads((ROOT / "docs" / "story" / "story.json").read_text())["trade_date"]
    code = L.CODE["sc"]

    S.make_accounts(f"sc-try-{tag}", ["visitor"], fund=100)
    tx, addr = L.deploy("visitor", code, [])
    dep = {"kind": "try", "contract": addr, "deploy_tx": tx, "status": "ACCEPTED", "execution": "SUCCESS",
           "code_sha256": L.sha_file(code), "at": utc(),
           "replaces": REPLACES.get(tag, "")}
    dep_path.write_text(json.dumps(dep, indent=1) + "\n")
    log(f"[deploy] {addr} {tx}")

    rec = L.Record(smoke_path, {"kind": "try-smoke", "tag": tag, "contract": addr, "code_sha256": dep["code_sha256"],
                                "trade_date": trade_date})
    cal = "T" + S.ACCTS["visitor"][1].address[2:10].upper()
    tx, res = L.send_wait("visitor", addr, "create_calendar", [cal, json.dumps(cfg)])
    rec.add(L.row_of("try", "calendar", "create_calendar", addr, tx, res, {"cal": cal}))
    log(f"[create {cal}] {res.get('status')} {res.get('execution')}")
    views = {"before": {"T+1": S.view(addr, "settlement_date", [cal, trade_date, 1, 0])}}
    read_at = int(time.time()) // 60  # as the page: "as of before the notice" is the minute before the click (readAt - 1)
    for ident, page in (("storm notice", "story/lcd-closure.html"), ("decoy", "story/nfx-closure.html")):
        tx, res = L.send_wait("visitor", addr, "read_notice", [cal, L.PAGES + page])
        row = L.row_of("try", ident, "read_notice", addr, tx, res, {"cal": cal, "url": L.PAGES + page, "votes_count": L.votes_of(res.get("votes"))})
        rec.add(row)
        log(f"[read {ident}] {row['status']} {row.get('decision')} {row.get('code')} {row['votes_count']}")
        if ident == "storm notice":
            views["after"] = {"T+1 now": S.view(addr, "settlement_date", [cal, trade_date, 1, 0]),
                              "T+1 as of before the notice": S.view(addr, "settlement_date", [cal, trade_date, 1, read_at - 1])}
    views["end"] = {"T+1 now": S.view(addr, "settlement_date", [cal, trade_date, 1, 0])}
    rec.data["views"], rec.data["finished"] = views, utc()
    rec.flush()
    log(f"[views] {json.dumps(views)}")


def views(tag):
    """Read the views again for a finished smoke run (no transaction): T+1 now, and as of the minute before the
    notice was recorded. The v3 run's first query used the minute of the click itself, the minute the notice was
    recorded in, so it already counted the notice; the page uses the minute before. Writes try-smoke-<tag>-views.json."""
    smoke = json.loads((ROOT / "examples" / f"try-smoke-{tag}.json").read_text())
    out = ROOT / "examples" / f"try-smoke-{tag}-views.json"
    if out.exists():
        raise SystemExit(f"{out.name} exists")
    S.load_account(f"sc-try-{tag}", "visitor")
    addr, trade_date = smoke["contract"], smoke["trade_date"]
    row = next(r for r in smoke["rows"] if r["id"] == "storm notice")
    cal, recorded_at = row["cal"], row["result"]["events"][0]["recorded_at"]
    v = {"contract": addr, "cal": cal, "notice_recorded_at_minute": recorded_at, "at": utc(),
         "T+1 now": S.view(addr, "settlement_date", [cal, trade_date, 1, 0]),
         "T+1 as of the minute before the notice was recorded": S.view(addr, "settlement_date", [cal, trade_date, 1, recorded_at - 1]),
         "T+1 as of the minute the notice was recorded": S.view(addr, "settlement_date", [cal, trade_date, 1, recorded_at])}
    out.write_text(json.dumps(v, indent=1) + "\n")
    log(f"[views] {json.dumps(v)}")


if __name__ == "__main__":
    if sys.argv[1] == "views":
        views(sys.argv[2])
    else:
        main()
