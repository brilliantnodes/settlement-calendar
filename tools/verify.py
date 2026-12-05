#!/usr/bin/env python3
"""Re-check recorded Studio runs against the chain (adapted from Brilliant Nodes' FigureLock / MAC Desk tools/verify.py).

    /home/claude/live-venv/bin/python tools/verify.py examples/real-e1.json [examples/gallery-sc-g1.json ...]

For every recorded transaction: re-read it from Studio; its status and execution result must equal the
record and its decoded result must equal the recorded result. For every contract in the record: the
deployed code must be byte for byte the contract file named by the record's SHA-256 (the calendar, the B2
ablation or the consumer). For every accepted RECORD, the stored notice (get_notices) must carry the same
decision and code. Writes <record>-check.json next to each record. Rate-limit refusals are waited out.
"""
import base64
import hashlib
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from genlayer_py import create_account, create_client
from genlayer_py.abi import calldata
from genlayer_py.chains import studionet

ROOT = Path(__file__).resolve().parents[1]
C = create_client(chain=studionet, account=create_account())


def _limited(e):
    return "rate limit" in str(e).lower() or "-32029" in str(e) or "429" in str(e)


def rpc(m, p):
    for i in range(40):
        try:
            return C.provider.make_request(method=m, params=p)["result"]
        except Exception as e:
            if i == 39:
                raise
            time.sleep(90 if _limited(e) else 5)


def view(addr, fn, args):
    for i in range(40):
        try:
            return C.read_contract(address=addr, function_name=fn, args=args)
        except Exception as e:
            if i == 39:
                raise
            time.sleep(90 if _limited(e) else 5)


def plain(v):
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    return v


def decoded(t):
    lr = (t.get("consensus_data") or {}).get("leader_receipt")
    lr = lr[0] if isinstance(lr, list) and lr else (lr or {})
    res = lr.get("result")
    if isinstance(res, dict):
        res = res.get("payload")
    try:
        raw = base64.b64decode(res)
        out = calldata.decode(raw[1:]) if raw[:1] == b"\x00" else raw[1:].decode("utf-8", "replace")
    except Exception:
        out = res
    if isinstance(out, dict) and "readable" in out:
        try:
            out = json.loads(out["readable"])
        except Exception:
            pass
    return plain(out), lr.get("execution_result")


CODE_CACHE = {}


def code_sha(addr):
    if addr not in CODE_CACHE:
        CODE_CACHE[addr] = hashlib.sha256(base64.b64decode(rpc("gen_getContractCode", [addr]))).hexdigest()
    return CODE_CACHE[addr]


def check_row(row, want_sha):
    out = {k: row.get(k) for k in ("kind", "id", "step", "tx", "contract")}
    if not row.get("tx"):
        out["skipped"] = "no transaction"
        return out
    t = rpc("eth_getTransactionByHash", [row["tx"]])
    st = t.get("status_name") or t.get("status")
    out["status"] = st
    ok = st == row["status"] or (row["status"] == "ACCEPTED" and st == "FINALIZED") or (row["status"] == "CONTRACT_ERROR" and st in ("ACCEPTED", "FINALIZED"))
    if row.get("step") != "deploy":
        res, ex = decoded(t)
        out["execution"] = ex
        if row.get("execution") is not None:
            ok &= ex == row["execution"]
        if isinstance(row.get("result"), (dict, list)):
            out["result_matches"] = res == plain(row["result"])
            ok &= out["result_matches"]
    if row.get("contract") and want_sha:
        out["code_matches"] = code_sha(row["contract"]) == want_sha
        ok &= out["code_matches"]
    r = row.get("result")
    if row.get("step") == "read" and isinstance(r, dict) and r.get("decision") and row["status"] in ("ACCEPTED", "FINALIZED"):
        n = plain(view(row["contract"], "get_notices", [r["notice"], 1]))
        out["stored_matches"] = bool(n) and n[0]["decision"] == r["decision"] and n[0]["code"] == r["code"] and n[0]["events"] == [e["seq"] for e in r.get("events", [])]
        ok &= out["stored_matches"]
    out["match"] = bool(ok)
    return out


def main():
    files = [a for a in sys.argv[1:] if a.endswith(".json")]
    for path in map(Path, files):
        rec = json.loads(path.read_text())
        rows = rec.get("rows") or []
        consumer = {r["contract"] for r in rows if r.get("id") == "desk" and r.get("step") == "deploy"}

        def want(r):
            if not r.get("contract"):
                return None
            return rec.get("consumer_sha256") if r["contract"] in consumer else rec.get("code_sha256")

        with ThreadPoolExecutor(max_workers=4) as ex:
            res = list(ex.map(lambda r: check_row(r, want(r)), rows))
        checked = [r for r in res if "match" in r]
        contracts = sorted({r["contract"] for r in rows if r.get("contract")})
        out = {"record": path.name, "transactions_checked": len(checked), "contracts_checked": len(contracts),
               "all_match": all(r["match"] for r in checked), "mismatches": [r for r in checked if not r["match"]], "rows": res}
        path.with_name(path.stem + "-check.json").write_text(json.dumps(out, indent=1, default=str))
        print(path.name, "checked", len(checked), "tx,", len(contracts), "contracts:", "all match" if out["all_match"] else f"{len(out['mismatches'])} MISMATCHES")


if __name__ == "__main__":
    main()
