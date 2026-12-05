#!/usr/bin/env python3
"""The superseded/confirming demonstration (declared in eval/demo-supersede.json before the run) on the try contract.

    LIVE_KEY_DIR=... python tools/demo_supersede.py d1 phase1   # A then B on DEMOA, views; B then A on DEMOB
    LIVE_KEY_DIR=... python tools/demo_supersede.py d1 phase2   # >= 30 minutes later: A again on DEMOA
Writes examples/demo-<tag>.json (same row format as tools/live.py, so tools/verify.py checks it).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import live as L  # noqa: E402
import studio as S  # noqa: E402
from studio import log, utc  # noqa: E402

ROOT = L.ROOT
import os  # noqa: E402
DECLARED = os.environ.get("DEMO_DECLARED", "eval/demo-supersede-v2.json")
TRY = json.loads((ROOT / "examples" / "try-contract.json").read_text())["contract"]
A = L.PAGES + "demo/lcd-closure-9dec.html"
B = L.PAGES + "demo/lcd-cancel-9dec.html"
sys.path.insert(0, str(ROOT / "eval"))
from story_config import STORY_CFG  # noqa: E402
CFG = json.loads(json.dumps(STORY_CFG))
CFG["name"] = "Calder Bay market (fictional, demonstration)"
CFG["sources"] = [{"prefix": L.PAGES + "demo/", "fetch": "get"}]


def views(cal, label, rec, as_of=0):
    v = {"label": label, "as_of": as_of,
         "settlement_date_2026-12-08_T+1": S.view(TRY, "settlement_date", [cal, "2026-12-08", 1, as_of]),
         "is_business_day_2026-12-09_TRADING": S.view(TRY, "is_business_day", [cal, "2026-12-09", "TRADING", as_of]),
         "is_business_day_2026-12-09_SETTLEMENT": S.view(TRY, "is_business_day", [cal, "2026-12-09", "SETTLEMENT", as_of]),
         "classify_2026-12-09_SETTLEMENT": S.view(TRY, "classify", [cal, "2026-12-09", "SETTLEMENT", as_of])}
    rec.data.setdefault("views", {}).setdefault(cal, []).append(v)
    rec.flush()
    log(f"[views {cal} {label}] {json.dumps(v)}")


def step(rec, cal, name, url):
    tx, res = L.send_wait("demo", TRY, "read_notice", [cal, url])
    row = L.row_of("demo", cal, name, TRY, tx, res, {"cal": cal, "url": url})
    rec.add(row)
    log(f"[{cal} {name}] {row['status']} {row.get('code')} {row.get('events')} votes={L.votes_of(row['votes'])}")
    return row


def main():
    tag, phase = sys.argv[1], sys.argv[2]
    path = ROOT / "examples" / f"demo-{tag}.json"
    S.make_accounts(f"demo-{tag}", ["demo"], fund=60)
    if phase == "phase1":
        rec = L.Record(path, {"kind": "demo", "tag": tag, "code_sha256": L.sha_file(L.CODE["sc"]), "contract": TRY,
                              "declared": DECLARED, "declared_sha256": L.sha_file(ROOT / DECLARED)})
        for cal in ("DEMOA", "DEMOB"):
            tx, res = L.send_wait("demo", TRY, "create_calendar", [cal, json.dumps(CFG)])
            rec.add(L.row_of("demo", cal, "create", TRY, tx, res))
        views("DEMOA", "before any notice", rec)
        step(rec, "DEMOA", "read A", A)
        views("DEMOA", "after A", rec)
        rb = step(rec, "DEMOA", "read B", B)
        views("DEMOA", "after B", rec)
        evs = ((rb.get("result") or {}).get("events") or []) if isinstance(rb.get("result"), dict) else []
        if evs and evs[0].get("recorded_at"):
            views("DEMOA", "as of the minute before B was recorded", rec, as_of=int(evs[0]["recorded_at"]) - 1)
        step(rec, "DEMOB", "read B first", B)
        step(rec, "DEMOB", "read A (older)", A)
        views("DEMOB", "after B then A", rec)
    else:
        rec = L.Record.__new__(L.Record)
        rec.path, rec.data = path, json.loads(path.read_text())
        step(rec, "DEMOA", "read A again (30+ min later)", A)
        views("DEMOA", "after A again", rec)
    rec.data["finished_" + phase] = utc()
    rec.flush()


if __name__ == "__main__":
    main()
