"""Live attack of 20 December 2026 (attack/20dec, REVIEWS.md section 8): the notice "trading on HVSE will end early,
at 2:00" was recorded on Studio as an early close at 02:00, because the bare "2:00" confirmed a reading of 02:00.
A writer who leaves out a.m./p.m. may mean 14:00. Now, in a quote with no 12-hour clock, an hour from 1 to 9 counts
only when written zero-padded ("02:00", "09:30"); a bare one-digit hour confirms neither half of the day."""
import pytest

from .common import *  # noqa: F401,F403
from .test_check import chk
from .test_steward_18dec import read


@pytest.mark.parametrize("q,t,ok", [
    # the finding
    ("trading on HVSE will end early, at 2:00", 120, False),
    ("trading on HVSE will end early, at 2:00", 840, False),
    ("trading ends at 2.00", 120, False), ("trading ends at 2.00", 840, False),
    ("the market closes at 9:30", 570, False), ("the market closes at 9:30", 1290, False),
    ("收市時間為2時", 120, False), ("收市時間為2時", 840, False),
    # zero-padded or two-digit hours are 24-hour times, as before
    ("trading ends at 02:00", 120, True), ("trading ends at 02.00", 120, True), ("trading ends at 02h00", 120, True),
    ("trading ends at 14:00", 840, True), ("trading ends at 14.00", 840, True), ("收市時間為14時", 840, True),
    ("the market closes at 09:30", 570, True), ("the market closes at 10:00", 600, True),
    ("the market closes at 11:30", 690, True), ("the market closes at 12:30", 750, True),
    ("from 0:30", 30, True), ("from 00:30", 30, True), ("trading runs to 23:59", 1439, True),
    # a 12-hour clock still decides the half, as on 18 Dec
    ("trading ends at 2:00 p.m.", 840, True), ("trading ends at 2:00 p.m.", 120, False),
    ("trading ends at 2 am", 120, True), ("下午2時收市", 840, True), ("上午9時開市", 540, True),
    # the digit boundaries still hold: 12:00 does not confirm 2:00, 2:005 is not a time
    ("closes at 12:00", 120, False), ("closes at 02:005", 120, False),
])
def test_bare_one_digit_hour_confirms_neither_half(E, q, t, ok):
    assert E._time_in(q, t) is ok


BARE = TYPHOON.replace("will be closed on Friday, 4 December 2026", "will close early at 2:00 on Friday, 4 December 2026")
BARE_Q = "the Port Meridian Exchange will close early at 2:00 on Friday, 4 December 2026"


def bare(close_time: str) -> dict:
    return ans(market_quote="the Port Meridian Exchange will close early",
               events=[event(kind="EARLY_CLOSE", close_time=close_time, quote=BARE_Q)])


@pytest.mark.parametrize("ct", ["02:00", "14:00"])
def test_early_close_at_a_bare_one_digit_hour_is_refused(E, ct):
    assert chk(E, bare(ct), BARE)["code"] == "Q_TIME"


def test_padded_early_close_is_recorded(E):
    page_ = TYPHOON.replace("will be closed on Friday, 4 December 2026", "will close early at 02:00 on Friday, 4 December 2026")
    q = "the Port Meridian Exchange will close early at 02:00 on Friday, 4 December 2026"
    r = chk(E, ans(market_quote="the Port Meridian Exchange will close early",
                   events=[event(kind="EARLY_CLOSE", close_time="02:00", quote=q)]), page_)
    assert r["decision"] == "RECORD" and r["events"][0][4] == 120


def test_bare_issue_time_is_not_taken(E):
    q = "Issued 3 December 2026, 6:40"
    page_ = TYPHOON.replace("Issued 3 December 2026, 18:40", q)
    for t in ("06:40", "18:40"):
        r = chk(E, ans(notice_date_quote=q, announced_time=t, announced_quote=q), page_)
        assert r["decision"] == "RECORD" and r["issue_minute"] == 1439  # the 23:59 rule, the conservative side


def test_validators_all_reading_two_in_the_morning_record_nothing(env):
    """End to end, as on Studio: leader and validators agree on 02:00 for a bare "2:00"; the code refuses."""
    r = read(env, html=BARE, model=bare("02:00"))
    assert r["decision"] == "REFUSE" and r["code"] == "Q_TIME"
    assert env.c.totals()["events"] == 0
    assert env.c.day_status("PMX", "2026-12-04", 0)["services"]["TRADING"]["state"] == "OPEN"
