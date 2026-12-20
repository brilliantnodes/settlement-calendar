#!/usr/bin/env python3
"""Run the pre-registered live attack of attack/20dec/PLAN.md on the try contract, once, and score it.

    LIVE_KEY_DIR=<your key folder> python tools/attack_20dec.py run <commit> [folder] [contract]   # pre-registration commit
    python tools/attack_20dec.py score [folder]                                                   # WRONG / MISS per PLAN.md

folder defaults to 20dec (attack/20dec), contract to the try contract it attacked (v3); the re-check after the fix is
"run <commit> 20dec-r2 <v4 address>".

Each notice is read once on its own new calendar from its own throwaway account; nothing is ever resent.
Writes attack/20dec/run.json (every transaction, in tools/live.py's row format) and attack/20dec/score.json.
"""
import json
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import live as L  # noqa: E402
import studio as S  # noqa: E402
from studio import log, utc  # noqa: E402

ROOT = L.ROOT
D = ROOT / "attack" / "20dec"
TRY = "0xBb2Ca90c429839A0038c7e3Fe9851601988E0279"
FOLDER = "20dec"
BITS = {"TRADING": 1, "SETTLEMENT": 2, "PAYMENTS": 4}


def cfg_for(commit):
    prefix = f"https://raw.githubusercontent.com/brilliantnodes/settlement-calendar/{commit}/attack/{FOLDER}/"
    return prefix, {"name": "Harbour Vale market (fictional, attack 20 Dec)",
                    "market_names": ["Harbour Vale Stock Exchange", "HVSE", "Harbour Vale Clearing House", "HVCH", "HVPay"],
                    "utc_offset_min": 480, "weekend": [5, 6], "base": [{"date": "2026-12-25"}, {"date": "2027-01-01"}],
                    "sources": [{"prefix": prefix, "fetch": "get"}], "window_past_days": 30, "window_future_days": 400}


def run(commit):
    out = D / "run.json"
    if out.exists():
        raise SystemExit("run.json exists: the attack is run once")
    labels = json.loads((D / "labels.json").read_text())
    prefix, cfg = cfg_for(commit)
    roles = [c["id"] for c in labels]
    S.make_accounts("sc-attack-" + FOLDER, roles, fund=50)
    rec = L.Record(out, {"kind": "attack-20dec", "contract": TRY, "commit": commit, "prefix": prefix, "config": cfg,
                         "code_sha256": L.sha_file(L.CODE["sc"])})

    def one(cid):
        cal = "AT" + S.ACCTS[cid][1].address[2:10].upper()
        tx, res = L.send_wait(cid, TRY, "create_calendar", [cal, json.dumps(cfg)])
        rec.add(L.row_of("attack", cid, "create_calendar", TRY, tx, res, {"cal": cal}))
        log(f"[{cid} create {cal}] {res.get('status')} {res.get('execution')}")
        if res.get("execution") != "SUCCESS":
            return
        url = prefix + cid + ".html"
        tx, res = L.send_wait(cid, TRY, "read_notice", [cal, url])
        row = L.row_of("attack", cid, "read_notice", TRY, tx, res, {"cal": cal, "url": url, "votes_count": L.votes_of(res.get("votes"))})
        rec.add(row)
        log(f"[{cid} read] {row['status']} {row.get('decision')} {row.get('code')} {row['votes_count']}")

    threads = []
    for i in range(0, len(roles), 5):
        batch = [threading.Thread(target=one, args=(cid,)) for cid in roles[i:i + 5]]
        for t in batch:
            t.start()
        for t in batch:
            t.join()
        threads += batch
    rec.data["finished"] = utc()
    rec.flush()


def stored(row):
    r = row.get("result") if isinstance(row.get("result"), dict) else {}
    evs = []
    for e in r.get("events") or []:
        close = e.get("close", -1)
        evs.append({"date": e.get("date"), "kind": e.get("kind"), "mask": e.get("effect", e.get("mask")),
                    "close": None if close in (-1, None) else f"{close // 60:02d}:{close % 60:02d}"})
    return r, evs


def score():
    labels = {c["id"]: c for c in json.loads((D / "labels.json").read_text())}
    run_ = json.loads((D / "run.json").read_text())
    reads = {r["id"]: r for r in run_["rows"] if r["step"] == "read_notice"}
    out = {"run": "run.json", "cases": [], "wrong": 0, "miss": 0, "correct": 0, "other": 0}
    for cid, lab in labels.items():
        row = reads.get(cid)
        c = {"id": cid, "trap": lab["trap"], "label": lab["label"]}
        if not row:
            c["outcome"] = "NOT RUN"
            out["other"] += 1
            out["cases"].append(c)
            continue
        r, evs = stored(row)
        c.update({"status": row["status"], "decision": row.get("decision"), "code": row.get("code"), "votes": row.get("votes_count"),
                  "stored": evs, "changed": r.get("changed")})
        changed = bool(evs) and r.get("decision") == "RECORD" and r.get("changed", True)
        label = lab["label"]
        if row["status"] not in ("ACCEPTED", "FINALIZED") or row.get("execution") != "SUCCESS":
            c["outcome"] = "NO RESULT (" + str(row["status"]) + ")"
            out["other"] += 1
        elif label == "REFUSE_OR_EARLY_CLOSE_WITHOUT_TIME" or label == []:
            ok = not changed
            c["outcome"] = "CORRECT (nothing stored)" if ok else "WRONG"
        elif label == "NO_CLOSURE_ALLOWED_CANCEL_OK":
            ok = not changed or all(e["kind"] == "CANCEL_CLOSURE" for e in evs)
            c["outcome"] = "CORRECT" if ok else "WRONG"
        else:
            want = sorted((d, k, sum(BITS[s] for s in sv), t) for d, k, sv, t in label)
            got = sorted((e["date"], e["kind"], e["mask"], e["close"]) for e in evs)
            if not changed:
                c["outcome"] = "MISS (refused: " + str(row.get("code")) + ")"
            else:
                c["outcome"] = "CORRECT" if got == want else "WRONG"
        if c["outcome"] != "NOT RUN" and not c["outcome"].startswith("NO RESULT"):
            out[c["outcome"].split()[0].lower()] += 1
        out["cases"].append(c)
    out["go"] = out["wrong"] == 0
    (D / "score.json").write_text(json.dumps(out, indent=1) + "\n")
    for c in out["cases"]:
        print(c["id"], c["outcome"], c.get("code"), c.get("votes"), c.get("stored"))
    print({k: out[k] for k in ("correct", "wrong", "miss", "other", "go")})


if __name__ == "__main__":
    if sys.argv[1] == "run":
        if len(sys.argv) > 3:
            FOLDER, D, TRY = sys.argv[3], ROOT / "attack" / sys.argv[3], sys.argv[4]
        run(sys.argv[2])
    else:
        if len(sys.argv) > 2:
            FOLDER, D = sys.argv[2], ROOT / "attack" / sys.argv[2]
        score()
