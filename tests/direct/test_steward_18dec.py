"""Steward-standard review of 18 December 2026 (REVIEWS.md section 7): a clock time written on a 12-hour clock
("close early at 1:00 p.m.", "下午1時") used to confirm the other half of the day, because the bare 24-hour form
"1:00" was found inside "1:00 p.m.". Validators whose models all read 01:00 could then record an early close
at one in the morning, and an issue time of 06:40 for "6:40 p.m." would move the unscheduled test and the order of
statements. Now a quote that uses a 12-hour clock confirms an hour from 1 to 12 only in its 12-hour form."""
import pytest

from .common import *  # noqa: F401,F403
from .test_check import chk


@pytest.mark.parametrize("q,t,ok", [
    # the finding: a 12-hour time no longer confirms the other half of the day
    ("will close early at 1:00 p.m. on 24 December 2026", 60, False),
    ("will close early at 1:00 p.m. on 24 December 2026", 780, True),
    ("close at 1:00pm", 60, False), ("close at 1:00pm", 780, True),
    ("close at 1.00 pm", 60, False), ("close at 1.00 pm", 780, True),
    ("close at 1:00 P.M.", 60, False), ("close at 1:00 P. M.", 60, False),
    ("close at 9:30 a.m.", 570, True), ("close at 9:30 a.m.", 1290, False),
    # a range: the p.m. covers both times
    ("between 1:00 and 2:00 p.m.", 60, False), ("between 1:00 and 2:00 p.m.", 840, True),
    # noon and midnight
    ("from 12:30 a.m.", 750, False), ("from 12:30 a.m.", 30, True),
    ("at 12:00 p.m.", 720, True), ("at 12:00 a.m.", 720, False), ("at 12:00 a.m.", 0, True),
    # a 24-hour time above 12 (or 00:xx) is never ambiguous, even beside a 12-hour one
    ("trading runs 9:30 a.m. to 14:00", 840, True), ("trading runs 9:30 a.m. to 14:00", 570, True),
    ("trading runs from 00:30 to 9:00 a.m.", 30, True),
    # "am" inside a word is not a.m.
    ("closes at 14:00 Amsterdam time", 840, True), ("closes at 2:00 Amsterdam time", 120, True),
    # no 12-hour clock in the quote: a bare time counts as written, as before
    # (an unpadded one-digit hour such as "1:00" no longer counts for either half: tests/direct/test_attack_20dec.py)
    ("closes at 01:00", 60, True), ("closes at 12:30", 750, True),
    # Chinese and Japanese half-day words
    ("下午1時收市", 60, False), ("下午1時收市", 780, True), ("下午1點收盤", 780, True), ("下午1点收盘", 60, False),
    ("上午10時開市", 600, True), ("上午10時開市", 1320, False),
    ("午後1時に取引を終了", 780, True), ("午後1時に取引を終了", 60, False),
    ("收市時間為13時", 780, True), ("下午收市時間為13時", 780, True),
    ("上午1時開市", 780, False), ("上午1時開市", 60, True),
    # noon and midnight are not read from CJK half-day words (下午12時 is not a common way to write noon)
    ("下午12時收市", 720, False),
    # "am"/"pm" at the end of a word is not a.m./p.m.
    ("the program closes at 12:00", 720, True),
])
def test_time_in_respects_the_half_of_the_day(E, q, t, ok):
    assert E._time_in(q, t) is ok


@pytest.mark.parametrize("q,yes", [
    ("close at 1:00 p.m.", True), ("close at 1:00pm", True), ("close at 1 PM", True), ("close at 9 a. m.", True),
    ("下午收市", True), ("凌晨", True), ("close at 13:00", False), ("closes at 14:00 Amsterdam time", False),
    ("the pmx closes", False), ("1:00 amended", False), ("the program ends", False),
    # a stated limit, on the safe side: "PM" for a prime minister reads as p.m., so bare times of 1-12 o'clock stop counting
    ("the pm said trading ends at 12:00", True),
])
def test_writes_half_day(E, q, yes):
    assert E._writes_half_day(q.lower()) is yes


EARLY = TYPHOON.replace("will be closed on Friday, 4 December 2026", "will close early at 1:00 p.m. on Friday, 4 December 2026")
EARLY_Q = "the Port Meridian Exchange will close early at 1:00 p.m. on Friday, 4 December 2026"


def early(close_time: str) -> dict:
    return ans(market_quote="the Port Meridian Exchange will close early",
               events=[event(kind="EARLY_CLOSE", close_time=close_time, quote=EARLY_Q)])


def test_early_close_in_the_wrong_half_of_the_day_is_refused(E):
    assert chk(E, early("01:00"), EARLY)["code"] == "Q_TIME"
    r = chk(E, early("13:00"), EARLY)
    assert r["decision"] == "RECORD" and r["events"][0][1] == "EARLY_CLOSE" and r["events"][0][4] == 13 * 60


PM_ISSUED = TYPHOON.replace("Issued 3 December 2026, 18:40", "Issued 3 December 2026, 6:40 p.m.")


def test_issue_time_in_the_wrong_half_of_the_day_is_not_taken(E):
    q = "Issued 3 December 2026, 6:40 p.m."
    wrong = chk(E, ans(notice_date_quote=q, announced_time="06:40", announced_quote=q), PM_ISSUED)
    assert wrong["decision"] == "RECORD" and wrong["issue_minute"] == 1439  # not quoted as 06:40: the 23:59 rule
    right = chk(E, ans(notice_date_quote=q, announced_time="18:40", announced_quote=q), PM_ISSUED)
    assert right["decision"] == "RECORD" and right["issue_minute"] == 18 * 60 + 40


def test_validators_all_reading_one_in_the_morning_record_nothing(env):
    """End to end: leader and validator models agree on 01:00 for "1:00 p.m."; the code refuses, nothing is stored."""
    r = read(env, html=EARLY, model=early("01:00"))
    assert r["decision"] == "REFUSE" and r["code"] == "Q_TIME"
    assert env.c.totals()["events"] == 0
    assert env.c.day_status("PMX", "2026-12-04", 0)["services"]["TRADING"]["state"] == "OPEN"


def test_validators_reading_one_in_the_afternoon_record_it(env):
    r = read(env, html=EARLY, model=early("13:00"))
    assert r["decision"] == "RECORD" and r["events"][0]["kind"] == "EARLY_CLOSE"
    s = env.c.day_status("PMX", "2026-12-04", 0)["services"]["TRADING"]
    assert s["state"] == "EARLY" and s["close"] == "13:00"
