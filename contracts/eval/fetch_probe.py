# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Settlement Calendar fetch probe: can Studio's validators read a closure notice page?

A measurement tool, not part of the primitive. probe(url, mode) asks the leader to fetch the
page (mode "get" = gl.nondet.web.get, "render" = gl.nondet.web.render as text) and returns its
length, a SHA-256 and the first characters. Validators accept any well-formed result: this
contract decides nothing and holds nothing. Test GEN only.
"""
from genlayer import *

import hashlib
import json


def _read(url: str, mode: str, needle: str) -> dict:
    try:
        if mode == "render":
            text = gl.nondet.web.render(url, mode="text", wait_after_loaded="2000ms")
            status = 200
        else:
            resp = gl.nondet.web.get(url)
            status = int(resp.status)
            body = resp.body or b""
            text = body.decode("utf-8", "replace") if isinstance(body, (bytes, bytearray)) else str(body)
    except Exception as e:
        return {"ok": False, "status": 0, "error": str(e)[:300], "length": 0, "sha256": "", "head": ""}
    t = " ".join(str(text).split())
    i = t.lower().find(needle.lower()) if needle else -1
    return {"ok": status == 200 and len(t) > 0, "status": status, "error": "", "length": len(t),
            "sha256": hashlib.sha256(t.encode("utf-8")).hexdigest(), "head": t[:300],
            "needle_at": i, "around": t[max(0, i - 300):i + 500] if i >= 0 else ""}


class FetchProbe(gl.Contract):
    log: DynArray[str]

    def __init__(self):
        pass

    @gl.public.write
    def probe(self, url: str, mode: str, needle: str) -> dict:
        def leader_fn() -> dict:
            return _read(url, mode, needle)

        def validator_fn(res) -> bool:
            return isinstance(res, gl.vm.Return) and isinstance(res.calldata, dict)

        r = gl.vm.run_nondet_unsafe(leader_fn, validator_fn)
        self.log.append(json.dumps({"url": url, "mode": mode, "ok": r["ok"], "status": r["status"], "length": r["length"]}))
        return r

    @gl.public.view
    def count(self) -> int:
        return len(self.log)
