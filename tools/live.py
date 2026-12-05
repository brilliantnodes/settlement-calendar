#!/usr/bin/env python3
"""Settlement Calendar on GenLayer Studio (studionet): the real-notice set, the notice gallery and the
composition story. Throwaway accounts funded from Studio's faucet; keys in LIVE_KEY_DIR, never printed.

    LIVE_KEY_DIR=/home/claude/ic-keys-settlement /home/claude/live-venv/bin/python tools/live.py real  <tag>
    ... tools/live.py gallery <arm: sc|b2> <tag> [--group 6] [--only n01,n02]
    ... tools/live.py story <tag>

Every transaction is written to examples/<kind>-<arm>-<tag>.json with its hash, status, decoded result and
validator votes, as it happens (a run cut short keeps what it did). tools/verify.py re-checks them on chain.
"""
import hashlib
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import studio as S  # noqa: E402
from studio import log, utc  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))
CODE = {"sc": ROOT / "contracts" / "settlement_calendar.py", "b2": ROOT / "contracts" / "eval" / "settlement_calendar_comparative.py"}
CONSUMER = ROOT / "contracts" / "examples" / "settlement_deadline.py"
PAGES = "https://brilliantnodes.github.io/settlement-calendar/"
WAIT = 900
LOCK = threading.Lock()


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def votes_of(v) -> dict:
    out = {"agree": 0, "disagree": 0, "timeout": 0, "idle": 0}
    for _addr, x in (v or {}).items():
        x = str(x).lower()
        k = "agree" if "agree" in x and "dis" not in x else ("disagree" if "disagree" in x else ("timeout" if "timeout" in x else "idle"))
        out[k] += 1
    return out


def send_wait(role, addr, fn, fargs, seconds=WAIT):
    c, a = S.ACCTS[role]
    fees = S._backoff(lambda: S._fees(c, a, addr, fn, fargs, 0), "fee estimate")
    tx = S._backoff(lambda: c.write_contract(address=addr, function_name=fn, args=fargs, value=0, fees=fees), fn)
    try:
        return tx, S.result(S.wait(c, tx, seconds=seconds))
    except RuntimeError:
        return tx, {"status": "STUDIO_STALL", "execution": None, "result": None, "votes": {}}


def deploy(role, code_path: Path, args):
    code = code_path.read_text()
    tx, addr, r = S._backoff(lambda: S.deploy(role, code, args), "deploy")
    if r.get("execution") != "SUCCESS" or not addr:
        raise RuntimeError(f"deploy {r.get('status')} {r.get('execution')} {str(r.get('result'))[:200]}")
    return tx, addr


class Record:
    def __init__(self, path: Path, head: dict):
        self.path, self.data = path, dict(head, rows=[], started=utc())
        self.flush()

    def add(self, row):
        with LOCK:
            self.data["rows"].append(row)
            self.flush()

    def flush(self):
        self.path.write_text(json.dumps(self.data, indent=1, default=str))


def row_of(kind, ident, step, addr, tx, res, extra=None):
    r = res.get("result")
    status = res.get("status")
    if status in ("ACCEPTED", "FINALIZED") and res.get("execution") != "SUCCESS":
        status = "CONTRACT_ERROR"
    row = {"kind": kind, "id": ident, "step": step, "contract": addr, "tx": tx, "status": status, "execution": res.get("execution"),
           "result": r if isinstance(r, (dict, list, str, bool, int)) else None, "votes": res.get("votes") or {}, "at": utc()}
    if isinstance(r, dict):
        row.update({"decision": r.get("decision"), "code": r.get("code"), "layer": r.get("layer"),
                    "events": [{"day": e["day"], "kind": e["kind"], "mask": e["mask"], "close": e["close"], "unscheduled": e.get("unscheduled", 0)}
                               for e in (r.get("events") or [])]})
    row.update(extra or {})
    return row


# ---------------------------------------------------------------- real notices (E3)

def real(tag):
    notices = json.loads((ROOT / "eval" / "real-notices.json").read_text())
    rec = Record(ROOT / "examples" / f"real-{tag}.json", {"kind": "real", "tag": tag, "code_sha256": sha_file(CODE["sc"]),
                                                          "notices_sha256": sha_file(ROOT / "eval" / "real-notices.json")})
    S.make_accounts(f"real-{tag}", [f"w{i}" for i in range(len(notices))], fund=50)

    def one(iw):
        i, n = iw
        role = f"w{i}"
        try:
            dtx, addr = deploy(role, CODE["sc"], [])
        except Exception as e:
            rec.add({"kind": "real", "id": n["id"], "step": "deploy", "status": "SEND_FAILED", "error": str(e)[:200]})
            return
        rec.add({"kind": "real", "id": n["id"], "step": "deploy", "contract": addr, "tx": dtx, "status": "ACCEPTED"})
        tx, res = send_wait(role, addr, "create_calendar", [n["cal"], json.dumps(n["config"])])
        rec.add(row_of("real", n["id"], "create", addr, tx, res))
        for attempt in range(1, 4):
            tx, res = send_wait(role, addr, "read_notice", [n["cal"], n["url"]])
            row = row_of("real", n["id"], "read", addr, tx, res, {"attempt": attempt})
            rec.add(row)
            log(f"[real {n['id']}] {row['status']} {row.get('code')} {row.get('events')} votes={votes_of(row['votes'])}")
            if row["status"] not in ("SEND_FAILED", "STUDIO_STALL", "UNDETERMINED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT", "CANCELED"):
                break

    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(one, enumerate(notices)))
    rec.data["finished"] = utc()
    rec.flush()


# ---------------------------------------------------------------- the gallery (E2)

def gallery(arm, tag, group=6, only=None):
    import score as SC
    labels = [lab for lab in SC.LABELS if not only or lab["id"] in only]
    rec = Record(ROOT / "examples" / f"gallery-{arm}-{tag}.json", {"kind": "gallery", "arm": arm, "tag": tag, "code_sha256": sha_file(CODE[arm]),
                                                                  "labels_sha256": sha_file(ROOT / "eval" / "labels.json"), "pages": PAGES + "notices/"})
    groups = [labels[i:i + group] for i in range(0, len(labels), group)]
    S.make_accounts(f"gallery-{arm}-{tag}", [f"g{i}" for i in range(len(groups))], fund=100)

    def run_group(ig):
        i, labs = ig
        role = f"g{i}"
        addr = None
        for lab in labs:
            if addr is None:
                try:
                    dtx, addr = deploy(role, CODE[arm], [])
                    rec.add({"kind": "gallery", "id": f"deploy-g{i}", "step": "deploy", "contract": addr, "tx": dtx, "status": "ACCEPTED"})
                except Exception as e:
                    rec.add({"kind": "gallery", "id": lab["id"], "step": "deploy", "status": "SEND_FAILED", "error": str(e)[:200]})
                    continue
            cal = "N" + lab["id"][1:].upper()
            tx, res = send_wait(role, addr, "create_calendar", [cal, json.dumps(SC.calendar_config(lab))])
            rec.add(row_of("gallery", lab["id"], "create", addr, tx, res))
            if res.get("status") == "STUDIO_STALL":
                addr = None
                continue
            url = PAGES + "notices/" + lab["id"] + ".html"
            tx, res = send_wait(role, addr, "read_notice", [cal, url])
            row = row_of("gallery", lab["id"], "read", addr, tx, res, {"arm": arm, "cal": cal, "url": url})
            rec.add(row)
            log(f"[{arm} {lab['id']} {lab['type']}] {row['status']} {row.get('code')} {row.get('events')} votes={votes_of(row['votes'])}")
            if row["status"] == "STUDIO_STALL":
                addr = None  # a stalled queue: the next notice gets a fresh contract

    with ThreadPoolExecutor(max_workers=min(6, len(groups))) as ex:
        list(ex.map(run_group, enumerate(groups)))
    rec.data["finished"] = utc()
    rec.flush()


# ---------------------------------------------------------------- the composition story (E4)

STORY_CFG = {"name": "Calder Bay market (fictional, story)", "market_names": ["Port Meridian Exchange", "PMX", "Lunaria Central Depository", "LCD",
                                                                             "Calder Bay Monetary Authority", "CBMA", "CalderPay"],
             "utc_offset_min": 480, "weekend": [5, 6], "base": [{"date": "2026-12-25"}, {"date": "2027-01-01"}],
             "sources": [{"prefix": PAGES + "story/", "fetch": "get"}], "window_past_days": 30, "window_future_days": 400}


def story(tag):
    rec = Record(ROOT / "examples" / f"story-{tag}.json", {"kind": "story", "tag": tag, "code_sha256": sha_file(CODE["sc"]),
                                                          "consumer_sha256": sha_file(CONSUMER)})
    S.make_accounts(f"story-{tag}", ["desk"], fund=100)
    dtx, cal = deploy("desk", CODE["sc"], [])
    rec.add({"kind": "story", "id": "calendar", "step": "deploy", "contract": cal, "tx": dtx, "status": "ACCEPTED"})
    tx, res = send_wait("desk", cal, "create_calendar", ["CALDERBAY", json.dumps(STORY_CFG)])
    rec.add(row_of("story", "calendar", "create", cal, tx, res))
    dtx2, desk = deploy("desk", CONSUMER, [cal, "CALDERBAY"])
    rec.add({"kind": "story", "id": "desk", "step": "deploy", "contract": desk, "tx": dtx2, "status": "ACCEPTED"})
    trade_date = json.loads((ROOT / "docs" / "story" / "story.json").read_text())["trade_date"]
    steps = [("book", desk, "book", [trade_date, 1, "Calder Bay 2029 notes, lot A"]),
             ("book", desk, "book", [trade_date, 2, "Calder Bay 2029 notes, lot B"]),
             ("notice", cal, "read_notice", ["CALDERBAY", PAGES + "story/lcd-closure.html"]),
             ("recheck", desk, "recheck", [0]), ("recheck", desk, "recheck", [1]),
             ("notice", cal, "read_notice", ["CALDERBAY", PAGES + "story/lcd-closure.html"]),
             ("notice", cal, "read_notice", ["CALDERBAY", PAGES + "story/nfx-closure.html"]),
             ("confirm", desk, "confirm", [0, None])]
    for name, addr, fn, args in steps:
        if fn == "confirm":
            t = S.view(desk, "get_trade", [0])
            args = [0, t["deadline"]]
        tx, res = send_wait("desk", addr, fn, args)
        row = row_of("story", name, fn, addr, tx, res, {"args": args})
        rec.add(row)
        log(f"[story {name}] {row['status']} {json.dumps(row.get('result'), default=str)[:200]}")
    views = {}
    for label, as_of in (("latest", 0),):
        views[label] = {"settlement_T+1": S.view(cal, "settlement_date", ["CALDERBAY", trade_date, 1, as_of]),
                        "settlement_T+2": S.view(cal, "settlement_date", ["CALDERBAY", trade_date, 2, as_of])}
    rec.data["views"] = views
    rec.data["finished"] = utc()
    rec.flush()


def main():
    cmd = sys.argv[1]
    if cmd == "real":
        real(sys.argv[2])
    elif cmd == "gallery":
        a = sys.argv
        only = a[a.index("--only") + 1].split(",") if "--only" in a else None
        group = int(a[a.index("--group") + 1]) if "--group" in a else 6
        gallery(a[2], a[3], group, only)
    elif cmd == "story":
        story(sys.argv[2])


if __name__ == "__main__":
    main()
