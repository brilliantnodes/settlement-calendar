#!/usr/bin/env python3
"""Score the real-notice run (E3) against eval/real-notices.json (pre-registered and hashed before the run).

    python eval/score_real.py examples/real-e1.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
import calendar_engine as E  # noqa: E402


def norm(evs):
    return sorted((E.iso(e["day"]), e["kind"], E.scope_words(e["mask"]), E.hhmm(e["close"]) if e["close"] >= 0 else None) for e in evs)


def main(path):
    real = {n["id"]: n for n in json.loads((ROOT / "eval" / "real-notices.json").read_text())}
    run = json.loads(Path(path).read_text())
    final = {}
    for r in run["rows"]:
        if r.get("step") == "read":
            final[r["id"]] = r
    out = []
    for nid, n in real.items():
        r = final.get(nid)
        exp = n["expect"]
        got = norm(r.get("events") or []) if r and r["status"] in ("ACCEPTED", "FINALIZED") else []
        if exp["meaning"] == "NONE":
            outcome = "CORRECT" if not got else "WRONG"
        else:
            acc = exp["accept"]
            if isinstance(acc, str):  # "any CLOSED event on <date> whose scope includes PAYMENTS"
                ok = any(k == "CLOSED" and "PAYMENTS" in s for _d, k, s, _c in got)
            else:
                ok = any(got == sorted((d, k, s, c) for d, k, s, c in a) for a in acc)
            outcome = "CORRECT" if ok else ("MISSED" if not got else "WRONG")
        out.append({"id": nid, "expect": exp["meaning"], "status": r["status"] if r else "NOT_RUN", "code": r.get("code") if r else None,
                    "events": got, "outcome": outcome, "tx": r.get("tx") if r else None, "why": n["why"]})
    summary = {k: sum(1 for x in out if x["outcome"] == k) for k in ("CORRECT", "MISSED", "WRONG")}
    res = {"run": str(path), "summary": summary, "rows": out}
    Path(path).with_name(Path(path).stem + "-score.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(summary), [(x["id"], x["outcome"], x["code"]) for x in out])


if __name__ == "__main__":
    main(sys.argv[1])
