#!/usr/bin/env python3
"""Build docs/results.json for the results page from the recorded runs and checks.

    .venv/bin/python tools/report.py

Inputs (whatever exists): examples/real-*-score.json, examples/gallery-score.json, examples/story-*.json,
examples/crosscheck.json, examples/mutation-result.txt, examples/tests.txt (pytest summary line).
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


def main():
    out = {"tiles": [], "engine": [], "receipts": []}
    tests = (ROOT / "examples" / "tests.txt").read_text().strip() if (ROOT / "examples" / "tests.txt").exists() else ""
    mut = (ROOT / "examples" / "mutation-result.txt").read_text() if (ROOT / "examples" / "mutation-result.txt").exists() else ""
    mline = next((ln for ln in mut.splitlines() if "mutants caught" in ln), "")
    cc = json.loads((ROOT / "examples" / "crosscheck.json").read_text()) if (ROOT / "examples" / "crosscheck.json").exists() else None

    # real notices
    rs = latest("real-*-score.json")
    if rs:
        sc = json.loads(rs.read_text())
        real = {n["id"]: n for n in json.loads((ROOT / "eval" / "real-notices.json").read_text())}
        rows = []
        for x in sc["rows"]:
            n = real[x["id"]]
            exp = "no change" if x["expect"] == "NONE" else ev_text([{"day": E.parse_iso(a[0]), "kind": a[1], "mask": E.scope_mask(a[2]), "close": E.parse_hhmm(a[3]) if a[3] else -1}
                                                                    for a in (n["expect"]["accept"][0] if isinstance(n["expect"]["accept"], list) else [])]) or n["expect"]["accept"]
            got = ev_text([{"day": E.parse_iso(d), "kind": k, "mask": E.scope_mask(s), "close": E.parse_hhmm(c) if c else -1} for d, k, s, c in x["events"]]) if x["events"] else f"refused ({x['code']})"
            rows.append({"id": x["id"], "name": NAMES.get(x["id"], x["id"]), "url": n["url"], "expected": exp, "got": got, "outcome": x["outcome"], "tx": x["tx"]})
        s = sc["summary"]
        out["real"] = {"rows": rows, "summary": f"{s['CORRECT']} as registered, {s['MISSED']} missed (refused although a closure was expected), {s['WRONG']} wrong."}
        out["tiles"].append({"num": f"{s['WRONG']} wrong", "label": f"on {len(rows)} real official notices read live ({s['CORRECT']} as registered)"})
        run = json.loads((ROOT / "examples" / rs.name.replace("-score", "")).read_text())
        for r in sorted(run["rows"], key=lambda r: r.get("id", "")):
            if r.get("step") == "read":
                out["receipts"].append({"run": f"real {r['id']}", "step": "read_notice", "result": r.get("code") or r["status"], "votes": votes(r.get("votes")), "tx": r.get("tx")})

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
                                   "unscheduled": e["unscheduled"], "seq": e["seq"]})
            if r.get("tx"):
                res = r.get("result")
                out["receipts"].append({"run": "story", "step": r.get("step"), "result": (res.get("code") if isinstance(res, dict) and res.get("code") else r["status"]),
                                        "votes": votes(r.get("votes")), "tx": r.get("tx")})
        story["status"] = "recorded"
    else:
        d = E.parse_iso("2026-12-08")
        t = E.parse_iso("2026-12-05") * 1440 + 14 * 60
        events.append({"day": d, "kind": "CLOSED", "mask": 2, "close": -1, "recorded_at": t, "nday": E.parse_iso("2026-12-05"), "unscheduled": 2, "seq": 0})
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
