# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""SettlementDeadline: an example consumer of Settlement Calendar (deterministic, no model calls).

A trade desk books trades with a T+n settlement deadline. book() asks Settlement Calendar across
contracts, with gl.get_contract_at(calendar).view().settlement_date(...), for the deadline as the
calendar stands at booking time (as_of = now), and stores it. recheck() asks again with as_of = 0 (the
latest calendar): if a closure notice was recorded in between, the deadline moves and the move is
logged. confirm() marks a trade settled and records whether it was on time against the deadline in
force. Only the desk that deployed it may book and confirm. Every call to the calendar first checks the
calendars' creator and config hash pinned at deployment (ids on a shared calendar are first come, first served).
Nothing is paid: the point is the call pattern any escrow, bond or DvP contract can copy. A real consumer would
also wait for a recorded closure to be final before acting on it.

Brilliant Nodes, December 2026. Test GEN only. All trades fictional.
"""
from genlayer import *

import json

MAX_TRADES = 2000


def _minute(stamp) -> int:
    s = str(stamp).strip().replace("Z", "+00:00")
    head = s.split(".")[0].split("+")[0]
    date, _t, clock = head.partition("T")
    y, mo, d = (int(x) for x in date.split("-"))
    parts = (clock or "00:00:00").split(":")
    y2 = y - (1 if mo <= 2 else 0)
    era = (y2 if y2 >= 0 else y2 - 399) // 400
    yoe = y2 - era * 400
    doy = (153 * (mo + (-3 if mo > 2 else 9)) + 2) // 5 + d - 1
    days = era * 146097 + yoe * 365 + yoe // 4 - yoe // 100 + doy - 719468
    return days * 1440 + int(parts[0]) * 60 + int(parts[1])


def _iso_ok(s) -> bool:
    return isinstance(s, str) and len(s) == 10 and s[4] == "-" and s[7] == "-" and (s[:4] + s[5:7] + s[8:]).isdigit()


def _addr_ok(v) -> bool:
    return isinstance(v, str) and len(v) == 42 and v.startswith("0x") and all(c in "0123456789abcdefABCDEF" for c in v[2:]) and v[2:].strip("0") != ""


class SettlementDeadline(gl.Contract):
    calendar: Address
    cal_ids: str
    pins: str
    owner: str
    count: u256
    trades: TreeMap[str, str]
    log: DynArray[str]

    def __init__(self, calendar: str, cal_ids: str, pins_json: str):
        if not _addr_ok(calendar):
            raise gl.vm.UserError("calendar must be a contract address")
        if not isinstance(cal_ids, str) or not 2 <= len(cal_ids) <= 100:
            raise gl.vm.UserError("cal_ids is the calendar list to settle against, e.g. 'PMX,LCD'")
        try:
            pins = json.loads(pins_json)
        except Exception:
            pins = None
        ids = [c.strip() for c in cal_ids.split(",") if c.strip()]
        if not isinstance(pins, dict) or sorted(pins) != sorted(ids) or not all(
                isinstance(v, dict) and _addr_ok(v.get("creator")) and isinstance(v.get("config_sha256"), str) and len(v["config_sha256"]) == 64
                for v in pins.values()):
            raise gl.vm.UserError("pins_json maps every calendar id to its {creator, config_sha256}")
        self.calendar = Address(calendar)
        self.cal_ids = cal_ids
        self.pins = json.dumps(pins, sort_keys=True)
        self.owner = gl.message.sender_address.as_hex.lower()
        self.count = u256(0)

    def _only_owner(self) -> None:
        if gl.message.sender_address.as_hex.lower() != self.owner:
            raise gl.vm.UserError("only the desk that deployed this contract may do that")

    def _check_pins(self) -> None:
        cal = gl.get_contract_at(self.calendar).view()
        for cid, pin in json.loads(self.pins).items():
            c = cal.get_calendar(cid)
            if not isinstance(c, dict) or str(c.get("creator", "")).lower() != pin["creator"].lower() or c.get("config_sha256") != pin["config_sha256"]:
                raise gl.vm.UserError(f"calendar {cid} is not the pinned one")

    def _now(self) -> int:
        return _minute(gl.message_raw["datetime"])

    def _deadline(self, trade_date: str, cycle: int, as_of: int) -> str:
        self._check_pins()
        d = gl.get_contract_at(self.calendar).view().settlement_date(self.cal_ids, trade_date, cycle, as_of)
        if not _iso_ok(d):
            raise gl.vm.UserError("the calendar returned no date")
        return d

    def _load(self, trade_id) -> dict:
        if isinstance(trade_id, bool) or not isinstance(trade_id, int) or str(trade_id) not in self.trades:
            raise gl.vm.UserError("no such trade")
        return json.loads(self.trades[str(trade_id)])

    def _save(self, t: dict) -> None:
        self.trades[str(t["id"])] = json.dumps(t, sort_keys=True, separators=(",", ":"))

    @gl.public.write
    def book(self, trade_date: str, cycle: int, reference: str) -> dict:
        self._only_owner()
        if not _iso_ok(trade_date):
            raise gl.vm.UserError("trade_date must be YYYY-MM-DD")
        if isinstance(cycle, bool) or not isinstance(cycle, int) or not 0 <= cycle <= 5:
            raise gl.vm.UserError("cycle must be 0 to 5")
        if not isinstance(reference, str) or not 1 <= len(reference) <= 60:
            raise gl.vm.UserError("reference is 1 to 60 characters")
        i = int(self.count)
        if i >= MAX_TRADES:
            raise gl.vm.UserError("full")
        now = self._now()
        d = self._deadline(trade_date, cycle, now)
        t = {"id": i, "reference": reference, "trade_date": trade_date, "cycle": cycle, "booked_at": now, "deadline_at_booking": d,
             "deadline": d, "moves": [], "settled_on": "", "on_time": None}
        self.count = u256(i + 1)
        self._save(t)
        self.log.append(json.dumps({"event": "BOOKED", "id": i, "deadline": d, "at": now}))
        return t

    @gl.public.write
    def recheck(self, trade_id: int) -> dict:
        t = self._load(trade_id)
        now = self._now()
        d = self._deadline(t["trade_date"], t["cycle"], 0)
        if d != t["deadline"]:
            t["moves"].append({"from": t["deadline"], "to": d, "at": now})
            self.log.append(json.dumps({"event": "MOVED", "id": t["id"], "from": t["deadline"], "to": d, "at": now}))
            t["deadline"] = d
        self._save(t)
        return t

    @gl.public.write
    def confirm(self, trade_id: int, settled_on: str) -> dict:
        self._only_owner()
        t = self._load(trade_id)
        if t["settled_on"]:
            raise gl.vm.UserError("already confirmed")
        if not _iso_ok(settled_on):
            raise gl.vm.UserError("settled_on must be YYYY-MM-DD")
        t["deadline"] = self._deadline(t["trade_date"], t["cycle"], 0)
        t["settled_on"] = settled_on
        t["on_time"] = settled_on <= t["deadline"]
        self._save(t)
        self.log.append(json.dumps({"event": "CONFIRMED", "id": t["id"], "on_time": t["on_time"], "deadline": t["deadline"]}))
        return t

    @gl.public.view
    def get_trade(self, trade_id: int) -> dict:
        return self._load(trade_id)

    @gl.public.view
    def get_log(self) -> list:
        return [json.loads(x) for x in self.log]
