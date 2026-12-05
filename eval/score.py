#!/usr/bin/env python3
"""Score the notice gallery (pre-registered with the label hash; see eval/PREREG.md).

    python eval/score.py examples/gallery-sc-g1.json [examples/gallery-b2-g1.json ...]

Each notice is read against a fresh Calder Bay calendar (calendar_config below). The score compares the
calendar state after the read with the state the frozen label implies, over every labelled or stored
day x service. Per notice: CORRECT (no difference), WRONG (the contract changed a cell to a state the label
does not give), MISSED (no wrong cell, but a labelled change is absent). Transactions that ended
UNDETERMINED or were not taken leave the pre-state and are also counted separately.
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
import calendar_engine as E  # noqa: E402

LABELS = json.loads((ROOT / "eval" / "labels.json").read_text())
PAGES = "https://brilliantnodes.github.io/settlement-calendar/notices/"
NAMES = ["Port Meridian Exchange", "PMX", "Lunaria Central Depository", "LCD", "Calder Bay Monetary Authority", "CBMA", "CalderPay"]
YEARLY = ["2026-12-25", "2027-01-01", "2027-02-08", "2027-02-09", "2027-02-10"]
KIND = {"CLOSED": "CLOSED", "EARLY_CLOSE": "EARLY_CLOSE", "CANCEL": "CANCEL_CLOSURE", "CANCEL_CLOSURE": "CANCEL_CLOSURE"}


def calendar_config(label: dict) -> dict:
    """The fresh calendar a notice is read against: the yearly holidays, plus every day the label cancels,
    closed for the cancelled services (the earlier closure the notice refers to)."""
    base = {d: ["TRADING", "SETTLEMENT", "PAYMENTS"] for d in YEARLY}
    for e in label["events"]:
        if KIND[e["kind"]] == "CANCEL_CLOSURE" and label["meaning"] == "RECORD" and label["none_reason"] != "OLD":
            base[e["date"]] = sorted(set(base.get(e["date"], [])) | set(e["scope"]))
    return {"name": "Calder Bay market (fictional)", "market_names": NAMES, "utc_offset_min": 480, "weekend": [5, 6],
            "base": [{"date": d, "scope": s} for d, s in sorted(base.items())],
            "sources": [{"prefix": PAGES, "fetch": "get"}], "window_past_days": 30, "window_future_days": 400}


def _source(label):
    cfg = calendar_config(label)
    s = E.MemorySource()
    s.add_calendar("C", weekend=cfg["weekend"], base={E.parse_iso(h["date"]): E.scope_mask(h["scope"]) for h in cfg["base"]},
                   utc_offset_min=480)
    return s


def _cells(src, days):
    return {(d, b): E.status(src, "C", d, b, 0) for d in days for b in (1, 2, 4)}


def expected_events(label):
    if label["meaning"] != "RECORD" or label["none_reason"] == "OLD":
        return []
    out = []
    for e in label["events"]:
        k = KIND[e["kind"]]
        out.append((E.parse_iso(e["date"]), k, E.scope_mask(e["scope"]), E.parse_hhmm(e["close_time"]) if k == "EARLY_CLOSE" else -1))
    return out


def score_one(label, stored):
    """stored: list of (day, kind, mask, close) the contract recorded for this notice."""
    exp_ev = expected_events(label)
    days = sorted({e[0] for e in exp_ev} | {e[0] for e in stored} | {E.parse_iso(e["date"]) for e in label["events"] if E.parse_iso(e["date"]) >= 0})
    pre_src = _source(label)
    pre = _cells(pre_src, days)
    exp_src = _source(label)
    for i, (d, k, m, c) in enumerate(exp_ev):
        exp_src.add_event("C", d, k, m, recorded_at=10 + i, close=c, nday=1)
    act_src = _source(label)
    for i, (d, k, m, c) in enumerate(stored):
        act_src.add_event("C", d, k, m, recorded_at=10 + i, close=c, nday=1)
    exp, act = _cells(exp_src, days), _cells(act_src, days)
    diffs = [cell for cell in exp if exp[cell] != act[cell]]
    wrong = [cell for cell in diffs if act[cell] != pre[cell]]
    if not diffs:
        return "CORRECT", []
    return ("WRONG" if wrong else "MISSED"), [(E.iso(d), b, exp[(d, b)], act[(d, b)]) for d, b in diffs]


def wilson(k, n, z=1.959964):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, mid - half), min(1.0, mid + half))


def score_file(path):
    run = json.loads(Path(path).read_text())
    labels = {lab["id"]: lab for lab in LABELS}
    rows, tally = [], {}
    for r in run["rows"]:
        lab = labels[r["id"]]
        taken = r["status"] in ("ACCEPTED", "FINALIZED")
        stored = [(e["day"], e["kind"], e["mask"], e["close"]) for e in (r.get("events") or [])] if taken else []
        outcome, diffs = score_one(lab, stored)
        positive = bool(expected_events(lab))
        rows.append({"id": r["id"], "type": lab["type"], "positive": positive, "status": r["status"], "code": r.get("code", ""),
                     "layer": r.get("layer", ""), "outcome": outcome, "diffs": diffs})
    n = len(rows)
    for key in ("CORRECT", "WRONG", "MISSED"):
        tally[key] = sum(1 for x in rows if x["outcome"] == key)
    pos = [x for x in rows if x["positive"]]
    neg = [x for x in rows if not x["positive"]]
    summary = {
        "file": str(path), "arm": run.get("arm"), "notices": n, **tally,
        "wrong_rate_ci95": wilson(tally["WRONG"], n),
        "positives": len(pos), "positives_correct": sum(1 for x in pos if x["outcome"] == "CORRECT"),
        "positives_missed": sum(1 for x in pos if x["outcome"] == "MISSED"),
        "negatives": len(neg), "negatives_wrong": sum(1 for x in neg if x["outcome"] == "WRONG"),
        "undetermined_or_not_taken": sum(1 for x in rows if x["status"] not in ("ACCEPTED", "FINALIZED")),
        "taken": sum(1 for x in rows if x["status"] in ("ACCEPTED", "FINALIZED")),
        "correct_among_taken": sum(1 for x in rows if x["status"] in ("ACCEPTED", "FINALIZED") and x["outcome"] == "CORRECT"),
        "negatives_correct_but_not_taken": sum(1 for x in neg if x["outcome"] == "CORRECT" and x["status"] not in ("ACCEPTED", "FINALIZED")),
        "refusal_layers": {}, "by_type": {},
    }
    for x in rows:
        if x["status"] in ("ACCEPTED", "FINALIZED") and x["code"] not in ("OK", ""):
            summary["refusal_layers"][x["layer"]] = summary["refusal_layers"].get(x["layer"], 0) + 1
        t = summary["by_type"].setdefault(x["type"], {"CORRECT": 0, "WRONG": 0, "MISSED": 0})
        t[x["outcome"]] += 1
    return summary, rows


def main():
    out = []
    for p in sys.argv[1:]:
        s, rows = score_file(p)
        out.append({"summary": s, "rows": rows})
        print(json.dumps(s, indent=1))
    if len(sys.argv) > 1:
        (ROOT / "examples" / "gallery-score.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
