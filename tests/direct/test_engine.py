"""The deterministic engine (DESIGN.md sections 3-5), run from the contract's own copy of the block:
civil dates, scopes, the as-of fold, joint calendars, the five conventions, add/between, the
scheduled/unscheduled cutoff and classify."""
import random
from datetime import date, timedelta

import pytest

from .common import E  # noqa: F401

EPOCH = date(1970, 1, 1)


def dn(s):
    return (date.fromisoformat(s) - EPOCH).days


def src_with(E, base=None, weekend=(5, 6), off=480, bd=2, minute=540):
    s = E.MemorySource()
    s.add_calendar("A", weekend=weekend, base={dn(k): v for k, v in (base or {}).items()}, utc_offset_min=off, cutoff_bd=bd,
                   cutoff_minute_local=minute)
    return s


# ---------------------------------------------------------------- civil dates

@pytest.mark.parametrize("y", [2000, 2001, 2004, 2023, 2024, 2025, 2026, 2027, 2028, 2099, 2100])
def test_days_from_civil_matches_python_every_day_of_year(E, y):
    d = date(y, 1, 1)
    while d.year == y:
        z = (d - EPOCH).days
        assert E.days_from_civil(d.year, d.month, d.day) == z
        assert E.civil_from_days(z) == (d.year, d.month, d.day)
        assert E.weekday(z) == d.weekday()
        assert E.iso(z) == d.isoformat()
        assert E.parse_iso(d.isoformat()) == z
        d += timedelta(days=1)


def test_civil_random_round_trip(E):
    rnd = random.Random(7)
    for _ in range(3000):
        z = rnd.randint(E.MIN_DAY, E.MAX_DAY)
        assert E.days_from_civil(*E.civil_from_days(z)) == z
        assert (date(*E.civil_from_days(z)) - EPOCH).days == z


@pytest.mark.parametrize("y,m,n", [(2024, 2, 29), (2025, 2, 28), (2100, 2, 28), (2000, 2, 29), (2026, 4, 30), (2026, 12, 31), (2026, 6, 30), (2026, 9, 30), (2026, 11, 30), (2026, 1, 31)])
def test_month_length(E, y, m, n):
    assert E.month_length(y, m) == n


@pytest.mark.parametrize("s", ["2026-13-01", "2026-02-30", "2025-02-29", "1999-12-31", "2101-01-01", "2026-1-01", "2026/01/01",
                               "20260101", "", None, 20260101, "2026-01-0a", "２０２６-01-01", "2026-00-10", "2026-01-00", " 2026-01-01"])
def test_parse_iso_rejects(E, s):
    assert E.parse_iso(s) == -1


@pytest.mark.parametrize("s,v", [("00:00", 0), ("09:00", 540), ("14:30", 870), ("23:59", 1439), ("12:00", 720)])
def test_parse_hhmm(E, s, v):
    assert E.parse_hhmm(s) == v and E.hhmm(v) == s


@pytest.mark.parametrize("s", ["24:00", "9:00", "12:60", "12-00", "", None, "1200", "ab:cd", "１２:００"])
def test_parse_hhmm_rejects(E, s):
    assert E.parse_hhmm(s) == -1


@pytest.mark.parametrize("stamp,want", [("2026-12-03T12:00:00.000000Z", "2026-12-03T12:00Z"), ("2026-12-03T23:59:59Z", "2026-12-03T23:59Z"),
                                        ("2027-01-01T00:00:00+00:00", "2027-01-01T00:00Z")])
def test_tx_minute(E, stamp, want):
    assert E.iso_minute(E.tx_minute(stamp)) == want


# ---------------------------------------------------------------- scopes

@pytest.mark.parametrize("words,mask", [(["TRADING"], 1), (["SETTLEMENT"], 2), (["PAYMENTS"], 4), (["trading", "payments"], 5),
                                        (["TRADING", "SETTLEMENT", "PAYMENTS"], 7), ([" Settlement "], 2), (["TRADING", "TRADING"], 1)])
def test_scope_mask(E, words, mask):
    assert E.scope_mask(words) == mask


@pytest.mark.parametrize("words", [[], None, "TRADING", ["CLEARING"], ["TRADING", 1], ["A", "B", "C", "D"], [None]])
def test_scope_mask_rejects(E, words):
    assert E.scope_mask(words) == -1


def test_scope_words_order(E):
    assert E.scope_words(7) == ["TRADING", "SETTLEMENT", "PAYMENTS"] and E.scope_words(6) == ["SETTLEMENT", "PAYMENTS"] and E.scope_words(0) == []


# ---------------------------------------------------------------- status and the as-of fold

def test_weekday_numbering_monday_zero(E):
    """Review M3: weekday = (days + 3) % 7, Monday 0; Saturday 5 December 2026 is 5."""
    assert E.weekday(dn("2026-12-05")) == 5 and E.weekday(dn("2026-12-07")) == 0 and E.weekday(0) == 3


def test_snapshot_source_states(E):
    pre = {"weekend": [5, 6], "utc_offset_min": 0, "cutoff_bd": 2, "cutoff_minute_local": 540,
           "days": {str(dn("2026-12-04")): [["C", 5], ["O", -1], ["E720", 9]]}}
    s = E.SnapshotSource(pre)
    d = dn("2026-12-04")
    assert (s.state(d, 1), s.state(d, 2), s.state(d, 4)) == ("C", "O", "E720")
    assert s.base("x", d) == 1 and s.events("x", d) == [] and (s.key(d, 1), s.key(d, 2), s.key(dn("2026-12-07"), 1)) == (5, -1, -1)
    assert s.state(dn("2026-12-05"), 2) == "C" and s.state(dn("2026-12-07"), 2) == "O"
    assert E.target_state("CLOSED", -1) == "C" and E.target_state("EARLY_CLOSE", 720) == "E720" and E.target_state("CANCEL_CLOSURE", -1) == "O"


def test_weekend_closed_every_scope(E):
    s = src_with(E)
    for bit in (1, 2, 4):
        assert E.status(s, "A", dn("2026-12-05"), bit, 0)[0] == "CLOSED"
        assert E.status(s, "A", dn("2026-12-06"), bit, 0)[0] == "CLOSED"
        assert E.status(s, "A", dn("2026-12-07"), bit, 0)[0] == "OPEN"


def test_custom_weekend_friday_saturday(E):
    s = src_with(E, weekend=(4, 5))
    assert E.status(s, "A", dn("2026-12-04"), 1, 0)[0] == "CLOSED"
    assert E.status(s, "A", dn("2026-12-06"), 1, 0)[0] == "OPEN"


def test_base_holiday_scoped(E):
    s = src_with(E, base={"2026-12-25": 7, "2026-12-24": 1})
    assert E.status(s, "A", dn("2026-12-25"), 2, 0)[0] == "CLOSED"
    assert E.status(s, "A", dn("2026-12-24"), 1, 0)[0] == "CLOSED"
    assert E.status(s, "A", dn("2026-12-24"), 2, 0)[0] == "OPEN"


def test_event_respects_as_of(E):
    s = src_with(E)
    d = dn("2026-12-04")
    s.add_event("A", d, "CLOSED", 1, recorded_at=1000)
    assert E.status(s, "A", d, 1, 999)[0] == "OPEN"
    assert E.status(s, "A", d, 1, 1000)[0] == "CLOSED"
    assert E.status(s, "A", d, 1, 0)[0] == "CLOSED"
    assert E.status(s, "A", d, 2, 0)[0] == "OPEN"


def test_early_close_is_business_day_with_time(E):
    s = src_with(E)
    d = dn("2026-12-24")
    s.add_event("A", d, "EARLY_CLOSE", 1, recorded_at=5, close=720)
    assert E.status(s, "A", d, 1, 0) == ("EARLY", 720)
    assert E.is_business_day(s, ["A"], d, 1, 0) is True
    assert E.classify(s, "A", d, 1, 0) == "EARLY_CLOSE"


def test_early_close_replaces_a_closure(E):
    """Review C3: the latest statement wins for every kind; "will now open and close at 12:00" opens the day."""
    s = src_with(E, base={"2026-12-24": 1})
    d = dn("2026-12-24")
    s.add_event("A", d, "EARLY_CLOSE", 1, recorded_at=5, close=720)
    assert E.status(s, "A", d, 1, 0) == ("EARLY", 720)
    assert E.status(s, "A", d, 1, 4)[0] == "CLOSED"


def test_cancel_reopens_only_named_scope(E):
    s = src_with(E)
    d = dn("2026-12-04")
    s.add_event("A", d, "CLOSED", 7, recorded_at=10)
    s.add_event("A", d, "CANCEL_CLOSURE", 2, recorded_at=20)
    assert E.status(s, "A", d, 1, 0)[0] == "CLOSED"
    assert E.status(s, "A", d, 2, 0)[0] == "OPEN"
    assert E.status(s, "A", d, 4, 0)[0] == "CLOSED"
    assert E.status(s, "A", d, 2, 15)[0] == "CLOSED"


def test_cancel_clears_early_close(E):
    s = src_with(E)
    d = dn("2026-12-24")
    s.add_event("A", d, "EARLY_CLOSE", 1, recorded_at=10, close=720)
    s.add_event("A", d, "CANCEL_CLOSURE", 1, recorded_at=20)
    assert E.status(s, "A", d, 1, 0) == ("OPEN", -1)


def test_cancel_lifts_base_holiday(E):
    s = src_with(E, base={"2026-12-28": 7})
    d = dn("2026-12-28")
    s.add_event("A", d, "CANCEL_CLOSURE", 1, recorded_at=10)
    assert E.status(s, "A", d, 1, 0)[0] == "OPEN"
    assert E.status(s, "A", d, 2, 0)[0] == "CLOSED"


def test_cancel_cannot_open_weekend(E):
    s = src_with(E)
    d = dn("2026-12-05")
    s.add_event("A", d, "CANCEL_CLOSURE", 7, recorded_at=10)
    assert E.status(s, "A", d, 1, 0)[0] == "CLOSED"


def test_reclose_after_cancel(E):
    s = src_with(E)
    d = dn("2026-12-04")
    s.add_event("A", d, "CLOSED", 1, recorded_at=10)
    s.add_event("A", d, "CANCEL_CLOSURE", 1, recorded_at=20)
    s.add_event("A", d, "CLOSED", 1, recorded_at=30)
    assert [E.status(s, "A", d, 1, t)[0] for t in (9, 10, 25, 30)] == ["OPEN", "CLOSED", "OPEN", "CLOSED"]


def test_closed_then_early_becomes_early(E):
    s = src_with(E)
    d = dn("2026-12-04")
    s.add_event("A", d, "CLOSED", 1, recorded_at=10)
    s.add_event("A", d, "EARLY_CLOSE", 1, recorded_at=20, close=600)
    assert E.status(s, "A", d, 1, 0) == ("EARLY", 600)


def test_fold_by_announcement_not_recording_order(E):
    """Review C1: an old closure notice read after its cancellation does not close the day again."""
    s = src_with(E)
    d = dn("2026-12-04")
    s.add_event("A", d, "CLOSED", 1, recorded_at=10, nday=dn("2026-12-01"))
    s.add_event("A", d, "CANCEL_CLOSURE", 1, recorded_at=20, nday=dn("2026-12-02"))
    s.add_event("A", d, "CLOSED", 1, recorded_at=30, nday=dn("2026-12-01"))  # the old notice, read again
    assert E.status(s, "A", d, 1, 0)[0] == "OPEN"
    s.add_event("A", d, "CLOSED", 1, recorded_at=40, nday=dn("2026-12-03"))  # a real reinstatement
    assert E.status(s, "A", d, 1, 0)[0] == "CLOSED"
    assert [E.status(s, "A", d, 1, t)[0] for t in (10, 20, 30, 40)] == ["CLOSED", "OPEN", "OPEN", "CLOSED"]


def test_same_notice_day_falls_back_to_recording_order(E):
    s = src_with(E)
    d = dn("2026-12-04")
    s.add_event("A", d, "CLOSED", 1, recorded_at=10, nday=dn("2026-12-02"))
    s.add_event("A", d, "CANCEL_CLOSURE", 1, recorded_at=20, nday=dn("2026-12-02"))
    assert E.status(s, "A", d, 1, 0)[0] == "OPEN"


# ---------------------------------------------------------------- joint calendars

def test_joint_is_union_of_closures(E):
    s = E.MemorySource()
    s.add_calendar("A", base={dn("2026-12-07"): 7})
    s.add_calendar("B", base={dn("2026-12-08"): 7})
    for d, want in (("2026-12-07", False), ("2026-12-08", False), ("2026-12-09", True)):
        assert E.is_business_day(s, ["A", "B"], dn(d), 1, 0) is want
    assert E.add_business_days(s, ["A", "B"], dn("2026-12-04"), 1, 1, 0) == dn("2026-12-09")
    assert E.add_business_days(s, ["A"], dn("2026-12-04"), 1, 1, 0) == dn("2026-12-08")


def test_joint_mixed_weekends(E):
    s = E.MemorySource()
    s.add_calendar("A", weekend=(5, 6))
    s.add_calendar("B", weekend=(4, 5))
    assert E.is_business_day(s, ["A", "B"], dn("2026-12-04"), 1, 0) is False
    assert E.is_business_day(s, ["A", "B"], dn("2026-12-06"), 1, 0) is False
    assert E.adjust(s, ["A", "B"], dn("2026-12-04"), "FOLLOWING", 1, 0) == dn("2026-12-07")


# ---------------------------------------------------------------- conventions

CONV_CASES = [
    # (day, convention, want) with base holidays 2026-12-31 and 2027-01-01, weekend Sat/Sun
    ("2026-12-31", "UNADJUSTED", "2026-12-31"),
    ("2026-12-31", "FOLLOWING", "2027-01-04"),
    ("2026-12-31", "MODIFIED_FOLLOWING", "2026-12-30"),
    ("2026-12-31", "PRECEDING", "2026-12-30"),
    ("2026-12-31", "MODIFIED_PRECEDING", "2026-12-30"),
    ("2027-01-01", "PRECEDING", "2026-12-30"),
    ("2027-01-01", "MODIFIED_PRECEDING", "2027-01-04"),
    ("2027-01-01", "FOLLOWING", "2027-01-04"),
    ("2027-01-01", "MODIFIED_FOLLOWING", "2027-01-04"),
    ("2026-12-05", "FOLLOWING", "2026-12-07"),
    ("2026-12-05", "PRECEDING", "2026-12-04"),
    ("2026-12-07", "FOLLOWING", "2026-12-07"),
    ("2026-12-07", "PRECEDING", "2026-12-07"),
    ("2027-01-31", "MODIFIED_FOLLOWING", "2027-01-29"),
    ("2027-01-31", "FOLLOWING", "2027-02-01"),
    ("2026-11-01", "MODIFIED_PRECEDING", "2026-11-02"),
    ("2026-11-01", "PRECEDING", "2026-10-30"),
]


@pytest.mark.parametrize("day,conv,want", CONV_CASES)
def test_adjust_conventions(E, day, conv, want):
    s = src_with(E, base={"2026-12-31": 7, "2027-01-01": 7})
    assert E.iso(E.adjust(s, ["A"], dn(day), conv, 1, 0)) == want


def test_adjust_unknown_convention(E):
    with pytest.raises(ValueError):
        E.adjust(src_with(E), ["A"], dn("2026-12-04"), "NEAREST", 1, 0)


def test_adjust_gives_up_on_endless_closure(E):
    s = src_with(E, weekend=(0, 1, 2))
    base = {}
    d = dn("2026-12-01")
    for k in range(E.MAX_STEPS + 10):
        base[d + k] = 7
    s.bases["A"] = base
    with pytest.raises(ValueError):
        E.adjust(s, ["A"], d, "FOLLOWING", 1, 0)


# ---------------------------------------------------------------- add and between, against brute force

def brute_is_bd(day, closed, weekend=(5, 6)):
    return E_WEEKDAY(day) not in weekend and day not in closed


def E_WEEKDAY(day):
    return (day + 3) % 7


def brute_add(day, n, closed):
    if n == 0:
        d = day
        while not brute_is_bd(d, closed):
            d += 1
        return d
    step = 1 if n > 0 else -1
    d, left = day, abs(n)
    while left:
        d += step
        if brute_is_bd(d, closed):
            left -= 1
    return d


def brute_between(a, b, closed):
    if b < a:  # a reversed span counts (b, a], as QuantLib and numpy do (review M8)
        return -sum(1 for d in range(b + 1, a + 1) if brute_is_bd(d, closed))
    return sum(1 for d in range(a, b) if brute_is_bd(d, closed))


@pytest.mark.parametrize("seed", range(12))
def test_add_and_between_match_brute_force(E, seed):
    rnd = random.Random(seed)
    closed = {rnd.randint(dn("2026-01-01"), dn("2028-12-31")) for _ in range(60)}
    s = src_with(E, base={E.iso(d): 7 for d in closed})
    for _ in range(150):
        d = rnd.randint(dn("2026-02-01"), dn("2028-10-31"))
        n = rnd.randint(-40, 40)
        assert E.add_business_days(s, ["A"], d, n, 2, 0) == brute_add(d, n, closed)
        e = d + rnd.randint(-200, 200)
        assert E.business_days_between(s, ["A"], d, e, 2, 0) == brute_between(d, e, closed)


@pytest.mark.parametrize("seed", range(6))
def test_add_then_back_returns(E, seed):
    rnd = random.Random(100 + seed)
    closed = {rnd.randint(dn("2026-01-01"), dn("2027-12-31")) for _ in range(40)}
    s = src_with(E, base={E.iso(d): 7 for d in closed})
    for _ in range(100):
        d = rnd.randint(dn("2026-02-01"), dn("2027-10-31"))
        n = rnd.randint(1, 30)
        fwd = E.add_business_days(s, ["A"], d, n, 1, 0)
        back = E.add_business_days(s, ["A"], fwd, -n, 1, 0)
        bd = E.is_business_day(s, ["A"], d, 1, 0)
        assert back == (d if bd else E.adjust(s, ["A"], d, "PRECEDING", 1, 0))
        assert E.business_days_between(s, ["A"], d, fwd, 1, 0) == (n if bd else n - 1)


@pytest.mark.parametrize("seed", range(6))
def test_adjust_idempotent_and_modified_stays_in_month(E, seed):
    rnd = random.Random(200 + seed)
    closed = {rnd.randint(dn("2026-01-01"), dn("2027-12-31")) for _ in range(80)}
    s = src_with(E, base={E.iso(d): 7 for d in closed})
    for _ in range(120):
        d = rnd.randint(dn("2026-02-01"), dn("2027-10-31"))
        for conv in E.CONVENTIONS:
            a = E.adjust(s, ["A"], d, conv, 1, 0)
            assert E.adjust(s, ["A"], a, conv, 1, 0) == a
            if conv.startswith("MODIFIED"):
                assert E.civil_from_days(a)[1] == E.civil_from_days(d)[1]
            if conv != "UNADJUSTED":
                assert E.is_business_day(s, ["A"], a, 1, 0)


def test_between_conventions(E):
    s = src_with(E)
    assert E.business_days_between(s, ["A"], dn("2026-12-07"), dn("2026-12-07"), 1, 0) == 0
    assert E.business_days_between(s, ["A"], dn("2026-12-07"), dn("2026-12-14"), 1, 0) == 5
    assert E.business_days_between(s, ["A"], dn("2026-12-14"), dn("2026-12-07"), 1, 0) == -5
    assert E.business_days_between(s, ["A"], dn("2026-12-05"), dn("2026-12-07"), 1, 0) == 0
    # reversed spans count (end, start]: from Monday 7th back to Saturday 5th is -1 (the Monday), not 0
    assert E.business_days_between(s, ["A"], dn("2026-12-07"), dn("2026-12-05"), 1, 0) == -1
    assert E.business_days_between(s, ["A"], dn("2026-12-07"), dn("2026-12-04"), 1, 0) == -1


def test_add_zero_is_following(E):
    s = src_with(E)
    assert E.add_business_days(s, ["A"], dn("2026-12-05"), 0, 1, 0) == dn("2026-12-07")
    assert E.add_business_days(s, ["A"], dn("2026-12-04"), 0, 1, 0) == dn("2026-12-04")


# ---------------------------------------------------------------- as-of monotonicity (property)

@pytest.mark.parametrize("seed", range(8))
def test_as_of_monotonicity(E, seed):
    """An event never changes an answer for an as_of earlier than its recorded_at."""
    rnd = random.Random(300 + seed)
    s = src_with(E, base={"2026-12-25": 7})
    days = list(range(dn("2026-12-01"), dn("2027-01-31")))
    snapshots = []
    t = 1000
    for _ in range(25):
        before = {(d, b): E.status(s, "A", d, b, t) for d in days for b in (1, 2, 4)}
        snapshots.append((t, before))
        t += rnd.randint(1, 50)
        kind = rnd.choice(E.KINDS)
        s.add_event("A", rnd.choice(days), kind, rnd.randint(1, 7), recorded_at=t, close=720 if kind == "EARLY_CLOSE" else -1)
    for t0, before in snapshots:
        for (d, b), st in before.items():
            assert E.status(s, "A", d, b, t0) == st


# ---------------------------------------------------------------- scheduled or unscheduled

def test_cutoff_two_business_days_before_at_nine_local(E):
    s = src_with(E, off=480)
    # closure on Fri 4 Dec 2026: cutoff = Wed 2 Dec 09:00 local = 01:00 UTC
    want = dn("2026-12-02") * 1440 + 60
    assert E.cutoff_minute(s, "A", dn("2026-12-04"), 1, 0) == want
    assert E.is_unscheduled(s, "A", dn("2026-12-04"), 1, want) is False
    assert E.is_unscheduled(s, "A", dn("2026-12-04"), 1, want + 1) is True


def test_cutoff_skips_weekend_and_holidays(E):
    s = src_with(E, base={"2026-12-03": 7}, off=0)
    # closure on Mon 7 Dec: 1 bd before = Fri 4, 2 bd before = Wed 2 (Thu 3 is a holiday)
    assert E.cutoff_minute(s, "A", dn("2026-12-07"), 1, 0) == dn("2026-12-02") * 1440 + 540


def test_cutoff_uses_calendar_before_the_event(E):
    s = src_with(E, off=0)
    d = dn("2026-12-04")
    s.add_event("A", dn("2026-12-02"), "CLOSED", 1, recorded_at=50)
    assert E.cutoff_minute(s, "A", d, 1, 49) == dn("2026-12-02") * 1440 + 540
    assert E.cutoff_minute(s, "A", d, 1, 50) == dn("2026-12-01") * 1440 + 540


def test_custom_cutoff(E):
    s = src_with(E, off=-300, bd=1, minute=600)
    assert E.cutoff_minute(s, "A", dn("2026-12-04"), 1, 0) == dn("2026-12-03") * 1440 + 600 + 300


@pytest.mark.parametrize("flag,want", [(1, "UNSCHEDULED_HOLIDAY"), (0, "SCHEDULED_HOLIDAY"), (2, "SCHEDULED_HOLIDAY")])
def test_classify_uses_stored_flag_per_bit(E, flag, want):
    s = src_with(E)
    d = dn("2026-12-04")
    s.add_event("A", d, "CLOSED", 3, recorded_at=10, unscheduled=flag)
    assert E.classify(s, "A", d, 1, 0) == want


def test_classify_other_cases(E):
    s = src_with(E, base={"2026-12-25": 7})
    assert E.classify(s, "A", dn("2026-12-05"), 1, 0) == "WEEKEND"
    assert E.classify(s, "A", dn("2026-12-25"), 1, 0) == "SCHEDULED_HOLIDAY"
    assert E.classify(s, "A", dn("2026-12-07"), 1, 0) == "BUSINESS_DAY"
    s.add_event("A", dn("2026-12-25"), "CANCEL_CLOSURE", 1, recorded_at=10)
    assert E.classify(s, "A", dn("2026-12-25"), 1, 0) == "BUSINESS_DAY"
    assert E.classify(s, "A", dn("2026-12-25"), 1, 9) == "SCHEDULED_HOLIDAY"
