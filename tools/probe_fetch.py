#!/usr/bin/env python3
"""Can Studio's validators read real official closure notices? One probe contract per URL,
both fetch modes (get, render). Writes examples/fetch-probe-<tag>.json.

    LIVE_KEY_DIR=/home/claude/ic-keys-settlement /home/claude/live-venv/bin/python tools/probe_fetch.py <tag> <urls.txt>
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import studio as S  # noqa: E402
from studio import log, utc  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def main():
    tag, listfile = sys.argv[1], sys.argv[2]
    urls = [tuple(u.strip().split(" ", 1)) if " " in u.strip() else (u.strip(), "") for u in Path(listfile).read_text().splitlines() if u.strip() and not u.startswith("#")]
    modes = sys.argv[3].split(",") if len(sys.argv) > 3 else ["get", "render"]
    S.make_accounts(f"probe-{tag}", [f"p{i}" for i in range(len(urls))], fund=30)
    code = (ROOT / "contracts" / "eval" / "fetch_probe.py").read_text()
    out = {"tag": tag, "started": utc(), "runs": []}

    def one(iu):
        i, (u, needle) = iu
        role = f"p{i}"
        rows = []
        tx_d, addr, res = S.deploy(role, code, [])
        for m in modes:
            try:
                tx, r = S.send(role, addr, "probe", [u, m, needle])
            except Exception as e:  # noqa: BLE001
                tx, r = None, {"status": "SEND_FAILED", "result": str(e)[:200], "votes": {}}
            res_ = r.get("result")
            log(f"{m:6} {r['status']:12} {u[:90]} -> {json.dumps(res_)[:160] if isinstance(res_, dict) else str(res_)[:160]}")
            rows.append({"url": u, "needle": needle, "mode": m, "contract": addr, "deploy_tx": tx_d, "tx": tx, "status": r["status"], "result": res_})
        return rows

    with ThreadPoolExecutor(max_workers=4) as ex:
        for rows in ex.map(one, enumerate(urls)):
            out["runs"].extend(rows)
    out["finished"] = utc()
    (ROOT / "examples" / f"fetch-probe-{tag}.json").write_text(json.dumps(out, indent=1))
    log("written")


if __name__ == "__main__":
    main()
