"""Studio plumbing for Settlement Calendar's live tools (reused from Brilliant Nodes' MAC Desk tools/studio.py,
itself from NAV Desk, DividendDeclared and CouponCover; genlayer-py 0.19).

Throwaway Studio accounts are funded from Studio's faucet; their keys are kept
in LIVE_KEY_DIR (default /home/claude/ic-keys-macdesk), never printed, never
committed. Only test GEN moves.

Since late November 2026 Studio's consensus contract refuses a transaction
with no fee distribution ("FeesDistributionMissing"), as Bradbury does: every
send carries genlayer-py's estimate; withdraw also carries an external-message
allocation for the transfer to the caller; a write that may post a finality
message (strike, confirm, close) uses Studio's simulated estimate, which
includes the allocation for the messages it posts. Unused budget is refunded.
"""
import base64
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from genlayer_py import create_account, create_client
from genlayer_py.abi import calldata
from genlayer_py.chains import studionet
from genlayer_py.transactions.fees import MessageType, encode_external_message_fee_params

G = 10**18
KEY_DIR = Path(os.environ.get("LIVE_KEY_DIR", "/home/claude/ic-keys-settlement"))
PAYOUT_GAS, PAYOUT_GAS_PRICE = 100000, 10**9
DONE = ("ACCEPTED", "FINALIZED", "UNDETERMINED", "CANCELED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")
POSTS_MESSAGES = ()  # FigureLock posts no messages; only CovenantGate.withdraw sends a transfer
ACCTS = {}


def utc(ts=None):
    return datetime.fromtimestamp(ts if ts is not None else time.time(), timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def minute(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M")


def log(msg):
    print(f"{utc()} {msg}", flush=True)


def until(ts):
    while time.time() < ts:
        time.sleep(min(5, max(0.5, ts - time.time())))


def _keep_key(file_stem, role, a):
    """Keep the throwaway key outside the repo so a run cut short can be
    finished by hand (withdrawals need the owner's key). Never printed."""
    KEY_DIR.mkdir(parents=True, exist_ok=True)
    f = KEY_DIR / f"studio-{file_stem}.json"
    keys = json.loads(f.read_text()) if f.exists() else {}
    keys[role] = a.key.hex() if hasattr(a.key, "hex") else str(a.key)
    f.write_text(json.dumps(keys))
    os.chmod(f, 0o600)


def load_account(file_stem, role):
    """An account kept by an earlier run (for deploy_try's manager)."""
    f = KEY_DIR / f"studio-{file_stem}.json"
    keys = json.loads(f.read_text())
    a = create_account(keys[role])
    ACCTS[role] = (create_client(chain=studionet, account=a), a)
    return a.address


def make_accounts(file_stem, roles, fund=100):
    out = {}
    for role in roles:
        a = create_account()
        c = create_client(chain=studionet, account=a)
        for _ in range(8):
            try:
                c.provider.make_request(method="sim_fundAccount", params=[a.address, fund * G])
                break
            except Exception:
                time.sleep(10)
        ACCTS[role] = (c, a)
        _keep_key(file_stem, role, a)
        out[role] = a.address
    return out


def _tx(c, tx):
    r = c.provider.make_request(method="eth_getTransactionByHash", params=[tx])
    return (r.get("result") if isinstance(r, dict) else r) or {}


def wait(c, tx, want=DONE, seconds=900):
    deadline, last = time.time() + seconds, None
    while time.time() < deadline:
        try:
            t = _tx(c, tx)
            if (t.get("status_name") or t.get("status")) in want:
                return t
        except Exception as e:  # Studio's gateway sometimes answers 502/520 for a few seconds
            last = e
        time.sleep(4)
    raise RuntimeError(f"no receipt for {tx}: {last}")


def _fees(c, a, addr=None, fn=None, fargs=None, value=0):
    if fn == "withdraw":
        alloc = [{"messageType": MessageType.External, "onAcceptance": False, "recipient": a.address, "budget": PAYOUT_GAS * PAYOUT_GAS_PRICE,
                  "feeParams": encode_external_message_fee_params({"gasLimit": PAYOUT_GAS, "maxGasPrice": PAYOUT_GAS_PRICE})}]
        e = c.estimate_transaction_fees({"messageAllocations": alloc})
    elif fn in POSTS_MESSAGES:
        e = None
        for i in range(4):  # Studio's simulation sometimes fails; without it a posted message has no allocation
            try:
                e = c.estimate_transaction_fees_for_write(address=addr, function_name=fn, account=a, args=fargs, value=value)
                break
            except Exception as ex:
                log(f"  simulated fee estimate failed ({str(ex)[:120]}), try {i + 1} of 4")
                time.sleep(8)
        if e is None:
            log("  plain estimate: a message this write posts may be refused (see remark)")
            e = c.estimate_transaction_fees()
    else:
        e = c.estimate_transaction_fees()
    f = {"distribution": e["distribution"], "feeValue": e["feeValue"]}
    if e.get("messageAllocations") is not None:
        f["messageAllocations"] = e["messageAllocations"]
    return f


def result(r):
    cd = r.get("consensus_data") or {}
    lr = cd.get("leader_receipt")
    lr = lr[0] if isinstance(lr, list) and lr else lr
    lr = lr if isinstance(lr, dict) else {}
    res = lr.get("result") or {}
    payload = res.get("payload") if isinstance(res, dict) else res
    if isinstance(payload, str):  # base64: a 0 byte then calldata (a return), or another byte then error text
        try:
            raw = base64.b64decode(payload)
            payload = calldata.decode(raw[1:]) if raw[:1] == b"\x00" else raw[1:].decode("utf-8", "replace")
        except Exception:
            pass
    if isinstance(payload, dict) and "readable" in payload:
        try:
            payload = json.loads(payload["readable"])
        except Exception:
            payload = payload["readable"]
    return {"status": r.get("status_name") or r.get("status"), "execution": lr.get("execution_result"), "result": payload, "votes": cd.get("votes") or {}}


def deploy(role, code: str, cargs):
    c, a = ACCTS[role]
    tx = c.deploy_contract(code=code, args=cargs, fees=_fees(c, a))
    r = wait(c, tx)
    return tx, (r.get("data") or {}).get("contract_address") or r.get("to_address") or r.get("recipient"), result(r)


def _limited(e) -> bool:
    m = str(e).lower()
    return "429" in m or "rate limit" in m or "too many requests" in m


def _backoff(call, what):
    """Retry only when Studio refused the request for its rate limit: a refused request was not taken."""
    for i in range(8):
        try:
            return call()
        except Exception as e:
            if not _limited(e) or i == 7:
                raise
            log(f"  rate limited on {what}; waiting {15 * (i + 1)} s")
            time.sleep(15 * (i + 1))


def send(role, addr, fn, fargs, value=0):
    """One send only: a retry after the node got it would be a second transaction (rate-limit refusals excepted)."""
    c, a = ACCTS[role]
    fees = _backoff(lambda: _fees(c, a, addr, fn, fargs, value), "fee estimate")
    tx = _backoff(lambda: c.write_contract(address=addr, function_name=fn, args=fargs, value=value, fees=fees), fn)
    return tx, result(wait(c, tx))


def view(addr, fn, fargs):
    c, _a = next(iter(ACCTS.values()))
    for i in range(8):  # a view has no side effect, so a retry after a gateway error is safe
        try:
            return c.read_contract(address=addr, function_name=fn, args=fargs)
        except Exception:
            if i == 7:
                raise
            time.sleep(10)


def wait_final(tx, seconds=1800):
    c, _a = next(iter(ACCTS.values()))
    t0 = time.time()
    wait(c, tx, want=("FINALIZED",), seconds=seconds)
    return round(time.time() - t0)


def balance(addr):
    c, _a = next(iter(ACCTS.values()))
    for i in range(8):
        try:
            return int(c.provider.make_request(method="eth_getBalance", params=[addr, "latest"])["result"], 16)
        except Exception:
            if i == 7:
                raise
            time.sleep(10)
