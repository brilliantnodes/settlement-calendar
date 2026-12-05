"""Composition: SettlementDeadline (contracts/examples/settlement_deadline.py) asks Settlement Calendar for a T+n
deadline across contracts with gl.get_contract_at(...).view().settlement_date(...).

Direct mode runs one contract per VM storage; the calendar and the consumer each get their own storage manager,
and a call hook routes the consumer's cross-contract view to the calendar instance (the reply is encoded as
GenVM's sub-VM result: a code byte, then calldata). Pattern reused from FigureLock's CovenantGate tests."""
import json

import pytest

from .common import CONSUMER, CONTRACT, DEPLOY, SITE, URL, TYPHOON, ans, cj, event, page, serve, ts, iso_ts

CAL_ADDR = "0x" + "ca" * 20


class Env:
    pass


class Hook:
    def __init__(self, cal):
        self.cal, self.calls = cal, []

    def __call__(self, vm, req):
        from genlayer.py import calldata
        if not isinstance(req, dict) or "CallContract" not in req:
            return None
        d = req["CallContract"]
        self.calls.append((d["address"].as_hex.lower(), d["calldata"]))
        if d["address"].as_hex.lower() != CAL_ADDR:
            return bytes([1]) + b"no contract at that address"
        cd = d["calldata"]
        try:
            out = getattr(self.cal, cd["method"])(*cd.get("args", []))
        except Exception as e:
            return bytes([1]) + str(e).encode()
        return bytes([0]) + calldata.encode(out)


@pytest.fixture
def w(direct_vm, direct_deploy):
    from gltest.direct.vm import InmemManager
    direct_vm.warp(DEPLOY)
    e = Env()
    e.vm, e.now = direct_vm, ts(DEPLOY)
    e.cal = direct_deploy(CONTRACT)
    e.cal.create_calendar("CB", cj(market_names=["Port Meridian Exchange", "PMX", "Lunaria Central Depository", "LCD"]))
    info = e.cal.get_calendar("CB")
    e.pins = json.dumps({"CB": {"creator": info["creator"], "config_sha256": info["config_sha256"]}})
    direct_vm._storage = InmemManager()
    import genlayer.gl.genvm_contracts as gc
    setattr(gc, "__known_contract__", None)
    e.desk = direct_deploy(CONSUMER, CAL_ADDR, "CB", e.pins)
    e.hook = Hook(e.cal)
    direct_vm._gl_call_hook = e.hook
    e.c = e.cal
    return e


def at(w, seconds):
    w.now += seconds
    w.vm.warp(iso_ts(w.now))


LCD_PAGE = page("<p>The Lunaria Central Depository (LCD) will not settle on Friday, 4 December 2026. Port Meridian Exchange trading "
                "continues.</p>", issuer="Lunaria Central Depository")
LCD_ANS = ans(market_quote="The Lunaria Central Depository (LCD) will not settle",
              events=[event(scope=["SETTLEMENT"], quote="The Lunaria Central Depository (LCD) will not settle on Friday, 4 December 2026.")])


def test_book_recheck_confirm(w):
    t = w.desk.book("2026-12-03", 1, "Calder Bay 2029 notes, lot 1")
    assert t["deadline"] == "2026-12-04" and t["deadline_at_booking"] == "2026-12-04"
    assert w.hook.calls[-1][0] == CAL_ADDR and w.hook.calls[-1][1]["method"] == "settlement_date"
    assert w.hook.calls[-1][1]["args"][:3] == ["CB", "2026-12-03", 1]
    at(w, 60)
    serve(w, LCD_PAGE, LCD_ANS)
    assert w.cal.read_notice("CB", URL)["decision"] == "RECORD"
    at(w, 60)
    t = w.desk.recheck(0)
    assert t["deadline"] == "2026-12-07" and t["moves"][0]["from"] == "2026-12-04"
    t = w.desk.confirm(0, "2026-12-07")
    assert t["on_time"] is True
    assert [x["event"] for x in w.desk.get_log()] == ["BOOKED", "MOVED", "CONFIRMED"]


def test_recheck_without_change_does_not_move(w):
    w.desk.book("2026-12-03", 2, "lot 2")
    at(w, 60)
    t = w.desk.recheck(0)
    assert t["deadline"] == "2026-12-07" and t["moves"] == []


def test_late_settlement(w):
    w.desk.book("2026-12-07", 1, "lot 3")
    t = w.desk.confirm(0, "2026-12-09")
    assert t["on_time"] is False and t["deadline"] == "2026-12-08"


def test_booking_after_the_notice_sees_it(w):
    serve(w, LCD_PAGE, LCD_ANS)
    w.cal.read_notice("CB", URL)
    at(w, 60)
    assert w.desk.book("2026-12-03", 1, "lot 4")["deadline"] == "2026-12-07"


@pytest.mark.parametrize("args,msg", [(("3 Dec", 1, "x"), "trade_date"), (("2026-12-03", 6, "x"), "cycle must be"), (("2026-12-03", 1, ""), "reference")])
def test_book_errors(w, args, msg):
    with pytest.raises(Exception) as ex:
        w.desk.book(*args)
    assert msg in str(ex.value)


def test_unknown_trade_and_double_confirm(w):
    with pytest.raises(Exception):
        w.desk.recheck(5)
    w.desk.book("2026-12-07", 1, "lot")
    w.desk.confirm(0, "2026-12-08")
    with pytest.raises(Exception):
        w.desk.confirm(0, "2026-12-08")


def test_calendar_error_propagates(w):
    w.vm._gl_call_hook = lambda vm, req: (bytes([1]) + b"no such calendar") if isinstance(req, dict) and "CallContract" in req else None
    with pytest.raises(Exception):
        w.desk.book("2026-12-03", 1, "lot")


def test_constructor_checks(direct_vm, direct_deploy):
    good = json.dumps({"CB": {"creator": "0x" + "ab" * 20, "config_sha256": "0" * 64}})
    for args in (("0x123", "CB", good), (CAL_ADDR, "", good), (CAL_ADDR, "CB", "{}"), (CAL_ADDR, "CB", "not json"),
                 (CAL_ADDR, "CB", json.dumps({"CB": {"creator": "x", "config_sha256": "0" * 64}}))):
        with pytest.raises(Exception):
            direct_deploy(CONSUMER, *args)


def test_only_the_desk_books_and_confirms(w, direct_bob):
    """Audit M6: confirm() and book() are the deploying desk's only."""
    w.desk.book("2026-12-07", 1, "lot")
    w.vm.sender = direct_bob
    for call in (lambda: w.desk.book("2026-12-07", 1, "lot"), lambda: w.desk.confirm(0, "2026-12-08")):
        with pytest.raises(Exception) as ex:
            call()
        assert "only the desk" in str(ex.value)
    assert w.desk.recheck(0)["deadline"] == "2026-12-08"  # anyone may refresh a deadline


def test_unpinned_calendar_refused(w):
    """A calendar whose creator or config differs from the pin is refused before its answer is used."""
    real = w.hook.cal.get_calendar

    class Fake:
        def __getattr__(self, name):
            if name == "get_calendar":
                return lambda cid: dict(real(cid), config_sha256="f" * 64)
            return getattr(w.cal, name)
    w.hook.cal = Fake()
    with pytest.raises(Exception) as ex:
        w.desk.book("2026-12-07", 1, "lot")
    assert "not the pinned one" in str(ex.value)
