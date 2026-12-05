"""Shared fixtures and builders for Settlement Calendar's direct-mode tests.

Everything here is fictional: the Republic of Calder Bay, the Port Meridian Exchange (PMX), the
Lunaria Central Depository (LCD), CalderPay and their notices. Only test GEN.

SC_CONTRACT points the tests at another copy of the contract (tools/mutate.py uses it). The engine
fixture `E` executes the contract's own copy of the engine block (no GenLayer imports), so engine
tests also run against a mutated contract.
"""
import json
import os
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = os.environ.get("SC_CONTRACT", str(ROOT / "contracts" / "settlement_calendar.py"))
CONSUMER = os.environ.get("SC_CONSUMER", str(ROOT / "contracts" / "examples" / "settlement_deadline.py"))
BEGIN = "# ==== calendar_engine: begin"
END = "# ==== calendar_engine: end ===="
PROMPT_RE = r"(?s).*You read one web page for an on-chain market calendar.*"
SITE = "https://notices.calderbay-markets.example.com/"
URL = SITE + "pmx/2026-12-03-typhoon.html"
URL_RE = r"^https://notices\.calderbay-markets\.example\.com/"
DEPLOY = "2026-12-03T12:00:00.000000Z"  # 20:00 in Port Meridian (UTC+08:00)


def ts(s: str) -> int:
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())


def iso_ts(t: int) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000000Z")


def engine_namespace(path: str = CONTRACT) -> types.SimpleNamespace:
    src = Path(path).read_text()
    block = src[src.index(BEGIN):src.index(END) + len(END)]
    ns = {"__name__": "calendar_engine_block"}
    exec(compile(block, path + ":engine", "exec"), ns)
    return types.SimpleNamespace(**ns)


@pytest.fixture(scope="session")
def E():
    return engine_namespace()


BASE_2026 = [{"date": "2026-12-25", "scope": ["TRADING", "SETTLEMENT", "PAYMENTS"], "name": "Christmas Day"},
             {"date": "2027-01-01", "name": "New Year's Day"},
             {"date": "2027-02-08"}, {"date": "2027-02-09"}, {"date": "2027-02-10"}]


def config(**kw) -> dict:
    c = {"name": "Port Meridian Exchange (fictional)", "market_names": ["Port Meridian Exchange", "PMX"], "utc_offset_min": 480,
         "weekend": [5, 6], "base": BASE_2026, "sources": [{"prefix": SITE, "fetch": "get"}]}
    c.update(kw)
    return c


def cj(**kw) -> str:
    return json.dumps(config(**kw))


def page(body: str, title="Market notice", issuer="Port Meridian Exchange", issued="Issued 3 December 2026, 18:40") -> str:
    return (f"<html><head><title>{title}</title><script>var x=1;</script></head><body><header>{issuer}</header>"
            f"<p>Fictional notice, for demonstration.</p><h1>{title}</h1><p>{issued}</p>{body}</body></html>")


TYPHOON = page("<p>Owing to Typhoon Kestrel, the Port Meridian Exchange will be closed on Friday, 4 December 2026. "
               "All trading sessions are cancelled.</p><p>Settlement by the Lunaria Central Depository will proceed as normal.</p>")
TYPHOON_ANS = {"verdict": "RECORD", "market_quote": "the Port Meridian Exchange will be closed", "notice_date": "2026-12-03",
               "notice_date_quote": "Issued 3 December 2026, 18:40", "announced_time": "18:40",
               "announced_quote": "Issued 3 December 2026, 18:40",
               "events": [{"date": "2026-12-04", "kind": "CLOSED", "scope": ["TRADING"], "close_time": None,
                           "quote": "the Port Meridian Exchange will be closed on Friday, 4 December 2026"}],
               "why": "PMX trading closed for the typhoon."}


def ans(**kw) -> dict:
    a = json.loads(json.dumps(TYPHOON_ANS))
    a.update(kw)
    return a


def event(date="2026-12-04", kind="CLOSED", scope=("TRADING",), close_time=None, quote=None) -> dict:
    return {"date": date, "kind": kind, "scope": list(scope), "close_time": close_time,
            "quote": quote or "the Port Meridian Exchange will be closed on Friday, 4 December 2026"}


class Env:
    pass


def make_env(direct_vm, direct_deploy):
    direct_vm.warp(DEPLOY)
    c = direct_deploy(CONTRACT)
    e = Env()
    e.vm, e.c, e.now = direct_vm, c, ts(DEPLOY)
    return e


@pytest.fixture
def env(direct_vm, direct_deploy):
    e = make_env(direct_vm, direct_deploy)
    e.c.create_calendar("PMX", cj())
    return e


@pytest.fixture
def mod(env):
    for m in list(sys.modules.values()):
        if getattr(m, "SettlementCalendar", None) is not None and hasattr(m, "consensus_read"):
            return m
    raise RuntimeError("contract module not found")


def serve(e, html=TYPHOON, model=TYPHOON_ANS, url_re=URL_RE, status=200):
    """Replace every mock: the page at url_re and the model's answer (dict, raw string, or None)."""
    e.vm.clear_mocks()
    e.vm.mock_web(url_re, {"status": status, "body": html})
    if model is not None:
        e.vm.mock_llm(PROMPT_RE, model if isinstance(model, str) else json.dumps(model))


def warp(e, seconds: int):
    e.now += seconds
    e.vm.warp(iso_ts(e.now))


def read(e, html=TYPHOON, model=TYPHOON_ANS, url=URL, cal="PMX"):
    serve(e, html, model)
    return e.c.read_notice(cal, url)


def minute(s: str) -> int:
    return ts(s) // 60


def leader(e) -> dict:
    """The leader's result captured from the last non-deterministic block."""
    return json.loads(json.dumps(e.vm._captured_validators[-1][0]))
