#!/usr/bin/env python3
"""Build docs/results.json for the results page from the recorded runs and checks.

    .venv/bin/python tools/report.py

Inputs (whatever exists): examples/real-*-score.json, examples/gallery-score.json, examples/story-*.json,
examples/crosscheck.json, examples/mutation-result-20dec.txt (else the 18dec file, else mutation-result.txt),
examples/tests-20dec.txt (else the 18dec file, else tests.txt; pytest summary line).
"""
import glob
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
sys.path.insert(0, str(ROOT / "tools"))
import calendar_engine as E  # noqa: E402


def wilson(k, n, z=1.96):
    import math
    p = k / n
    d = 1 + z * z / n
    m = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, m - h), min(1.0, m + h)

NAMES = {"r1": "ICE / NYSE: markets close 9 Jan 2025", "r2": "SIFMA: early close recommended 9 Jan 2025", "r3": "New York Fed: no planned change 9 Jan 2025",
         "r4": "Bank of England: CHAPS and RTGS closed 19 Sep 2022", "r5": "GOV.UK: bank holiday 19 Sep 2022", "r6": "Taiwan Clearing House: typhoon cheque relief (Chinese)",
         "r7": "TWSE: rules after major disasters", "r8": "TWSE: principles when the market is closed"}


def latest(pattern):
    files = sorted(glob.glob(str(ROOT / "examples" / pattern)))
    return Path(files[-1]) if files else None


def votes(v):
    vals = [str(x).lower() for x in (v or {}).values()]
    voted = [x for x in vals if x != "idle"]
    return f"{sum(1 for x in voted if x == 'agree')}/{len(voted)}" if voted else ""


def ev_text(evs):
    return "; ".join(f"{E.iso(e['day'])} {e['kind'].replace('_', ' ').lower()} {'+'.join(E.scope_words(e['mask'])).lower()}"
                     + (f" {E.hhmm(e['close'])}" if e.get("close", -1) >= 0 else "") for e in evs) or "no change"


def newest(*names) -> str:
    """The first of these examples/ files that exists (newest record first; older records are kept, not overwritten)."""
    for n in names:
        p = ROOT / "examples" / n
        if p.exists():
            return p.read_text()
    return ""


def main():
    out = {"tiles": [], "engine": [], "receipts": []}
    tests = newest("tests-20dec.txt", "tests-18dec.txt", "tests.txt").strip()
    mut = newest("mutation-result-20dec.txt", "mutation-result-18dec.txt", "mutation-result.txt")
    mline = next((ln for ln in mut.splitlines() if "mutants caught" in ln), "")
    cc = json.loads((ROOT / "examples" / "crosscheck.json").read_text()) if (ROOT / "examples" / "crosscheck.json").exists() else None

    # real notices: every run, the pre-registered first run first (audit H2)
    runs = sorted(glob.glob(str(ROOT / "examples" / "real-e*-score.json")))
    if runs:
        real = {n["id"]: n for n in json.loads((ROOT / "eval" / "real-notices.json").read_text())}
        notes = {"e1": "pre-registered run (contract before a one-line prompt fix)", "e2": "after the prompt fix, same 8 notices (not held out)",
                 "e3": "final contract (after the audit fixes), same 8 notices"}
        cols, table = [], {}
        for path in runs:
            tag = Path(path).name.split("-")[1]
            sc = json.loads(Path(path).read_text())
            run = json.loads((ROOT / "examples" / Path(path).name.replace("-score", "")).read_text())
            votes_by = {r["id"]: votes(r.get("votes")) for r in run["rows"] if r.get("step") == "read"}
            s_ = sc["summary"]
            cols.append({"run": tag, "note": notes.get(tag, ""), "summary": f"{s_['CORRECT']} as registered, {s_['MISSED']} missed, {s_['WRONG']} wrong"})
            for x in sc["rows"]:
                got = ev_text([{"day": E.parse_iso(d), "kind": k, "mask": E.scope_mask(sc_), "close": E.parse_hhmm(c) if c else -1}
                               for d, k, sc_, c in x["events"]]) if x["events"] else f"refused ({x['code']})"
                table.setdefault(x["id"], {})[tag] = {"outcome": x["outcome"], "got": got, "votes": votes_by.get(x["id"], ""), "tx": x["tx"]}
            for r in sorted(run["rows"], key=lambda r: r.get("id", "")):
                if r.get("step") == "read":
                    out["receipts"].append({"run": f"real {tag} {r['id']}", "step": "read_notice", "result": r.get("code") or r["status"],
                                            "votes": votes(r.get("votes")), "tx": r.get("tx")})
        rows = []
        for nid in sorted(real):
            n = real[nid]
            acc = n["expect"].get("accept")
            exp = "no change" if n["expect"]["meaning"] == "NONE" else (acc if isinstance(acc, str) else ev_text(
                [{"day": E.parse_iso(a[0]), "kind": a[1], "mask": E.scope_mask(a[2]), "close": E.parse_hhmm(a[3]) if a[3] else -1} for a in acc[0]]))
            rows.append({"id": nid, "name": NAMES.get(nid, nid), "url": n["url"], "expected": exp, "runs": table.get(nid, {})})
        out["real"] = {"columns": cols, "rows": rows}
        first = json.loads(Path(runs[0]).read_text())["summary"]
        out["tiles"].append({"num": f"{first['WRONG']} wrong", "label": f"on 8 real official notices, pre-registered run ({first['CORRECT']} as registered: 2 of 4 real closures recorded, 4 of 4 non-closures refused)"})

    # gallery
    gs = ROOT / "examples" / "gallery-score.json"
    if gs.exists():
        data = json.loads(gs.read_text())
        arms = []
        layers = None
        for block in data:
            s = block["summary"]
            label = {"sc": "Settlement Calendar", "b2": "B2: comparative principle"}.get(s.get("arm"), s.get("arm"))
            arms.append({"label": label, "n": s["notices"], "correct": s["CORRECT"], "missed": s["MISSED"], "wrong": s["WRONG"],
                         "note": f"wrong ≤ {100 * s['wrong_rate_ci95'][1]:.1f}% (95%)"})
            if s.get("arm") == "sc":
                layers = s["refusal_layers"]
                neg_by, miss_by = {}, {}
                for r in block["rows"]:
                    taken = r["status"] in ("ACCEPTED", "FINALIZED")
                    if not r["positive"] and taken and r["code"] not in ("OK", ""):
                        neg_by[r["layer"]] = neg_by.get(r["layer"], 0) + 1
                    if r["outcome"] == "MISSED":
                        k = "no majority" if not taken else {"schema": "too many events in the leader's reading"}.get(r["layer"], r["layer"])
                        miss_by[k] = miss_by.get(k, 0) + 1
                out["gallery_lines"] = [
                    "Negatives refused, for Settlement Calendar, by: " + ", ".join(f"{k} {v}" for k, v in sorted(neg_by.items(), key=lambda x: -x[1])) + ".",
                    "Closures missed, by: " + ", ".join(f"{k} {v}" for k, v in sorted(miss_by.items(), key=lambda x: -x[1])) + ".",
                    "With 0 against 0 wrong the run cannot tell the two consensus modes apart; B2's 56 includes one negative (n17) correct only because its transaction was not taken (55 each among taken transactions)."]
                pc, pn = s["positives_correct"], s["positives"]
                lo, hi = wilson(pc, pn)
                out["tiles"].insert(1, {"num": f"{pc} of {pn}", "label": f"announced changes recorded ({100 * pc / pn:.0f}%, 95% CI {100 * lo:.0f}-{100 * hi:.0f}%): the cost of refusing what it cannot check"})
            neg = s["negatives"]
            if s.get("arm") == "sc":
                out["tiles"].insert(0, {"num": f"{s['WRONG']} of {s['notices']}", "label": "blind trap notices led to a wrong calendar change"})
        if data:
            n = data[0]["summary"]
            arms.append({"label": "Static yearly calendar", "n": n["notices"], "correct": n["negatives"], "missed": n["positives"], "wrong": 0, "note": "cannot learn a closure"})
        out["gallery"] = {"status": "scored", "arms": arms, "layers": layers,
                          "note": "Correct = the calendar after the read equals what the frozen label implies; missed = a labelled change absent; wrong = a change the label does not give."}
        for block in data:
            for r in block["rows"]:
                pass

    # gallery receipts (SC reads) and the superseded/confirming demonstration
    gsc = ROOT / "examples" / "gallery-sc-g1.json"
    if gsc.exists():
        for r in json.loads(gsc.read_text())["rows"]:
            if r.get("step") == "read" and r.get("tx"):
                out["receipts"].append({"run": "gallery SC", "step": r["id"], "result": r.get("code") or r["status"], "votes": votes(r.get("votes")), "tx": r["tx"]})
    dm = ROOT / "examples" / "demo-d2.json"
    if dm.exists():
        drec = json.loads(dm.read_text())
        out["demo"] = {"steps": [{"cal": r["id"], "step": r["step"], "result": r.get("code") or r["status"], "votes": votes(r.get("votes")), "tx": r.get("tx")}
                                 for r in drec["rows"] if r.get("step") not in ("create",)], "views": drec.get("views", {})}
        for x in out["demo"]["steps"]:
            out["receipts"].append({"run": "demo d2", "step": f'{x["cal"]}: {x["step"]}', "result": x["result"], "votes": x["votes"], "tx": x["tx"]})

    # story
    st = latest("story-*.json")
    sys.path.insert(0, str(ROOT / "eval"))
    from story_config import STORY_CFG
    cfg = json.loads(json.dumps(STORY_CFG))
    plan = json.loads((ROOT / "docs" / "story" / "story.json").read_text())
    story = {"config": cfg, "weekend": cfg["weekend"], "base": {str(E.parse_iso(h["date"])): 7 for h in cfg["base"]}, "trade_date": plan["trade_date"], "cycle": 1,
             "months": [[2026, 12], [2027, 1]]}
    events = []
    if st:
        rec = json.loads(st.read_text())
        seq = 0
        for r in rec["rows"]:
            if r.get("step") == "read_notice" and isinstance(r.get("result"), dict):
                for e in r["result"].get("events") or []:
                    events.append({"day": e["day"], "kind": e["kind"], "mask": e["mask"], "close": e["close"], "recorded_at": e["recorded_at"], "nday": e["nday"],
                                   "key": e["key"], "unscheduled": e["unscheduled"], "seq": e["seq"]})
            if r.get("tx"):
                res = r.get("result")
                out["receipts"].append({"run": "story", "step": r.get("step"), "result": (res.get("code") if isinstance(res, dict) and res.get("code") else r["status"]),
                                        "votes": votes(r.get("votes")), "tx": r.get("tx")})
        story["status"] = "recorded"
    else:
        d = E.parse_iso("2026-12-08")
        t = E.parse_iso("2026-12-05") * 1440 + 14 * 60
        events.append({"day": d, "kind": "CLOSED", "mask": 2, "close": -1, "recorded_at": t, "nday": E.parse_iso("2026-12-05"),
                       "key": E.parse_iso("2026-12-05") * 1440 + 21 * 60 + 30, "unscheduled": 2, "seq": 0})
        story["status"] = "planned"
    story["events"] = events
    if events:
        t0 = min(e["recorded_at"] for e in events)
        story["moments"] = [{"label": "before the notice", "minute": t0 - 1}, {"label": "when it was recorded", "minute": t0}, {"label": "latest", "minute": 0}]
    else:
        story["moments"] = [{"label": "latest", "minute": 0}]
    out["story"] = story

    if cc:
        out["engine"].append(f"{cc['cases']:,} random cases, {cc['checks']:,} checks against QuantLib {cc['quantlib']} and numpy {cc['numpy']}: {cc['mismatches']} mismatches.")
        out["engine"].append("Calendars: three random holiday sets and the real NYSE, TARGET, UK and Taiwan calendars; joint calendars; all four rolling conventions, T+n and business days between. The claim covers date arithmetic on fixed holiday sets.")
        out["tiles"].append({"num": f"{cc['mismatches']} / {cc['checks']:,}", "label": "date-engine mismatches against QuantLib and numpy"})
    if tests:
        out["engine"].append(f"Direct-mode tests: {tests}.")
        m = re.search(r"(\d+) passed", tests)
        if m:
            out["tiles"].append({"num": m.group(1), "label": "direct-mode tests (lying leaders, injected pages, every refusal)"})
    if mline:
        out["engine"].append(f"Mutation testing: {mline}.")
        m = re.match(r"(\d+) of (\d+)", mline)
        if m:
            out["tiles"].append({"num": f"{m.group(1)}/{m.group(2)}", "label": "deliberate bugs caught by the tests"})
    (ROOT / "docs" / "results.json").write_text(json.dumps(out, indent=1))
    print("docs/results.json:", ", ".join(k for k in out if out[k]))


if __name__ == "__main__":
    main()
