"""The date-mention rule (DESIGN.md section 6.1): which days a quote names, parsed by code."""
import pytest

from .common import E  # noqa: F401

ND = "2026-12-03"  # a Thursday


def days(E, q, nd=ND, need_year=False):
    n = E.parse_iso(nd) if nd else -1
    return sorted(E.iso(x) for x in E.mentioned_days(q, n, need_year))


@pytest.mark.parametrize("q,want", [
    ("closed on Friday, 4 December 2026", ["2026-12-04"]),
    ("closed on December 4, 2026", ["2026-12-04"]),
    ("closed Dec. 4", ["2026-12-04"]),
    ("closed Dec 4th", ["2026-12-04"]),
    ("on the 4th of December", ["2026-12-04"]),
    ("closed 4 Dec", ["2026-12-04"]),
    ("Fri 4 Dec 2026", ["2026-12-04"]),
    ("2026-12-04", ["2026-12-04"]),
    ("2026/12/04", ["2026-12-04"]),
    ("2026.12.04", ["2026-12-04"]),
    ("12月4日休市", ["2026-12-04"]),
    ("2026年12月4日休市", ["2026-12-04"]),
    ("115年12月4日停止交易", ["2026-12-04"]),
    ("12月4号休市", ["2026-12-04"]),
    ("closed on 4 and 7 December 2026", ["2026-12-04", "2026-12-07"]),
    ("closed 24-28 December", ["2026-12-24", "2026-12-25", "2026-12-26", "2026-12-27", "2026-12-28"]),
    ("closed December 24 to 28", ["2026-12-24", "2026-12-25", "2026-12-26", "2026-12-27", "2026-12-28"]),
    ("closed 4, 7 and 9 December", ["2026-12-04", "2026-12-07", "2026-12-09"]),
    ("closed December 4 and 7, 2026", ["2026-12-04", "2026-12-07"]),
    ("closed 1-31 December", ["2026-12-01", "2026-12-31"]),
    ("4 December and 7 December 2026", ["2026-12-04", "2026-12-07"]),
    ("from 24 December to 28 December", ["2026-12-24", "2026-12-28"]),
    ("room 12 on 4 December", ["2026-12-04"]),
    ("Sept 30", ["2027-09-30"]),  # forward: more than 60 days before the notice means next year (audit L1)
    ("January 4, 2027", ["2027-01-04"]),
    ("4 January", ["2027-01-04"]),
    ("31 December", ["2026-12-31"]),
    ("29 February 2028", ["2028-02-29"]),
])
def test_written_dates(E, q, want):
    assert days(E, q) == want


@pytest.mark.parametrize("q,want", [
    ("The Exchange will be closed tomorrow.", ["2026-12-04"]),
    ("Trading is suspended today.", ["2026-12-03"]),
    ("closed this Friday", ["2026-12-04"]),
    ("closed next Monday", ["2026-12-07"]),
    ("closed this Thursday", ["2026-12-03"]),
    ("closed next Thursday", ["2026-12-10"]),
    ("明日休市", ["2026-12-04"]),
    ("明天停止交易", ["2026-12-04"]),
    ("今日休市", ["2026-12-03"]),
    ("本週五休市", ["2026-12-04"]),
    ("下週一休市", ["2026-12-07"]),
    ("Today's afternoon session and tomorrow", ["2026-12-03", "2026-12-04"]),
    ("後天休市", ["2026-12-05"]),
])
def test_relative_dates_need_notice_date(E, q, want):
    assert days(E, q) == want
    assert days(E, q, nd=None) == []


@pytest.mark.parametrize("q", ["4/12", "12/4", "04/12/2026", "closed on Friday", "the closure", "", "December", "in 2026",
                               "20261204", "4 Decembers", "day 4"])
def test_no_date(E, q):
    assert days(E, q) == []


def test_not_a_string(E):
    assert E.mentioned_days(None, 1) == set() and E.mentioned_days(42, 1) == set()


@pytest.mark.parametrize("q,want", [("closed 4 December", []), ("closed 4 December 2026", ["2026-12-04"]), ("12月4日", []),
                                    ("2026年12月4日", ["2026-12-04"]), ("tomorrow", []), ("2026-12-04", ["2026-12-04"])])
def test_year_less_and_relative_need_a_notice_day_never_the_tx_date(E, q, want):
    """Review C4: without a verified notice day only dates that write their year count."""
    assert days(E, q, nd=None) == want
    assert days(E, q, need_year=True) == want


@pytest.mark.parametrize("q,want", [("Friday, 4 December", {4}), ("星期五", {4}), ("週一", {0}), ("Mon and Tue", {0, 1}), ("no day", set()),
                                    ("Sun 6 Dec", {6})])
def test_named_weekdays(E, q, want):
    assert E.named_weekdays(q) == want


@pytest.mark.parametrize("q", ["2026-02-30", "2026/13/01", "31 November 2026", "30 February", "2月30日"])
def test_impossible_dates_ignored(E, q):
    assert days(E, q) == []


def test_year_less_date_nearest_to_notice(E):
    assert days(E, "5 January", nd="2026-12-20") == ["2027-01-05"]
    assert days(E, "20 December", nd="2027-01-03") == ["2026-12-20"]
    assert days(E, "5 June", nd="2026-12-03") == ["2027-06-05"]
    assert days(E, "24 December", nd="2026-06-20") == ["2026-12-24"]  # audit L1
    assert days(E, "15 October", nd="2026-12-03") == ["2026-10-15"]  # a recap inside 60 days stays in the past


def test_digit_boundaries(E):
    assert days(E, "ref 12026-12-04") == []
    assert days(E, "2026-12-041") == []
    assert days(E, "ID 32026年12月4日") == []


def test_roc_year_bounds(E):
    assert days(E, "79年12月4日") == []
    assert days(E, "114年10月2日") == ["2025-10-02"]


@pytest.mark.parametrize("q,t,ok", [
    ("trading ends at 2:00 pm", 840, True), ("trading ends at 2:00 p.m. EST", 840, True), ("close at 2pm", 840, True),
    ("close at 14:00", 840, True), ("close at 14.00", 840, True), ("close at 12:00 noon", 720, True), ("close at noon", 720, True),
    ("close at 4:00 pm", 840, False), ("close at 114:00", 840, False), ("close at 2:00 am", 840, False), ("closes at 14時", 840, True),
    ("close at 12:30", 750, True), ("close at 12:30 pm", 750, True), ("closes at 12:00 midday", 720, True), ("close at 2:000", 840, False),
])
def test_time_in_quote(E, q, t, ok):
    assert E._time_in(q, t) is ok
